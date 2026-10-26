"""Recognize the complete original ERP canvas without modifying descriptions."""

import copy
import html
import json
import re
import unittest

from test_erp_facelift_flow import environment, flow, portal, run


def legacy_environment():
    data = environment()
    for row in data["lists"]["Site Pages"][1:]:
        row["Description"] = None
        row["PageLayoutType"] = "Home"
        row["CanvasContent1"] = row["CanvasContent1"].replace(
            'style="color:#f26d32"', 'style="color:#f26d32;"').replace(
            'style="color:#10335e"', 'style="color:#10335e;"').replace(":", "&#58;").replace(
            "{", "&#123;").replace("}", "&#125;")
    return data


def editor_resave(canvas):
    """Mimic the SharePoint page editor saving an untouched Portal page (seen on ERP-Overview)."""
    def attribute(match):
        data = json.loads(html.unescape(match.group(2)))
        if "position" in data:
            data = {"position": dict(data["position"], zoneId="694e7d4c-9558-494b-b9ec-875febd2ad8c"),
                    **{k: v for k, v in data.items() if k != "position"},
                    "isFromSectionTemplate": False, "addedFromPersistedData": False}
        text = json.dumps(data, separators=(",", ":")).replace('"', "&quot;")
        return f'{match.group(1)}="' + text.replace(":", "&#58;").replace("{", "&#123;").replace("}", "&#125;") + '"'
    canvas = re.sub(r'(data-sp-(?:controldata|webpartdata))="([^"]*)"', attribute, canvas)
    canvas = canvas.replace('style="color:#f26d32"', 'style="color&#58;#f26d32;"').replace(
        'style="color:#10335e"', 'style="color&#58;#10335e;"')
    canvas = re.sub(r'style="([^"]*)"', lambda m: 'style="' + m.group(1).replace(":", "&#58;") + '"', canvas)
    settings = ('<div data-sp-canvascontrol="" data-sp-canvasdataversion="1.0" data-sp-controldata="'
                '&#123;&quot;controlType&quot;&#58;0,&quot;pageSettingsSlice&quot;&#58;&#123;'
                '&quot;isDefaultDescription&quot;&#58;false&#125;,&quot;htmlAttributes&quot;&#58;['
                '&quot;modifiedDescription&quot;]&#125;" data-sp-meta-modifiedDescription=""></div>')
    return canvas[:-len("</div>")] + settings + "</div>"


def resaved_environment():
    data = legacy_environment()
    for row in data["lists"]["Site Pages"]:
        row["Description"] = "NESSCO | HOUSTON OPERATIONS ERP automatic page summary"
        row["PageLayoutType"] = "Home"
        row["CanvasContent1"] = editor_resave(re.sub(r'(color:#[0-9a-f]{6});"', r'\1"', row["CanvasContent1"].replace(
            "&#58;", ":").replace("&#123;", "{").replace("&#125;", "}")))
    return data


class LegacyOwnershipTests(unittest.TestCase):
    def test_editor_resaved_pages_without_marker_deploy_and_restore(self):
        data = resaved_environment()
        before = copy.deepcopy(data["lists"]["Site Pages"])
        self.assertNotEqual(before[0]["CanvasContent1"], environment()["lists"]["Site Pages"][0]["CanvasContent1"])
        sim = run(data, payload={"boolean": True})
        self.assertFalse(sim.failed, sim.failed[:12])
        self.assertFalse(any(c[0] == "POST" for c in data["calls"]))
        self.assertTrue(all(p["ownership"] == "editor-resaved-legacy-canvas" for p in sim.variables["PageBackups"]))
        sim = run(data, "facelift2")
        self.assertFalse(sim.failed, sim.failed[:12])
        restored = run(data, "restore2", {"text": flow.BACKUP_ROOT + "/ERP-Facelift-facelift2",
                                        "boolean": True}, restoring=True)
        self.assertFalse(restored.failed, restored.failed[:12])
        for actual, expected in zip(data["lists"]["Site Pages"], before):
            self.assertEqual(actual["CanvasContent1"], expected["CanvasContent1"])
            self.assertEqual(actual["Title"], expected["Title"])

    def test_editor_resaved_pages_with_human_changes_are_rejected_without_writes(self):
        for mode in ("text", "link", "extra", "list", "view", "title", "layout"):
            with self.subTest(mode=mode):
                data = resaved_environment()
                spec = flow.page_specs()[0]
                row = next(r for r in data["lists"]["Site Pages"] if r["FileLeafRef"] == spec["name"])
                original = copy.deepcopy(row)
                if mode == "text":
                    row["CanvasContent1"] = row["CanvasContent1"].replace("HOUSTON OPERATIONS ERP", "HOUSTON OPS", 1)
                elif mode == "link":
                    row["CanvasContent1"] = row["CanvasContent1"].replace("ERP-Projects.aspx", "Mine.aspx", 1)
                elif mode == "extra":
                    row["CanvasContent1"] = row["CanvasContent1"][:-6] + (
                        '<div data-sp-canvascontrol="" data-sp-canvasdataversion="1.0" data-sp-controldata="x">'
                        '<div data-sp-rte=""><p>Owner note</p></div></div></div>')
                elif mode in ("list", "view"):
                    identity = (data["meta"][spec["list"]]["Id"] if mode == "list" else
                                next(v["Id"] for v in data["views"][spec["list"]] if v["Title"] == spec["view"]))
                    self.assertIn(identity, row["CanvasContent1"])
                    row["CanvasContent1"] = row["CanvasContent1"].replace(identity, portal.gid("different"))
                elif mode == "title":
                    row["Title"] = "My own page"
                else:
                    row["LayoutWebpartsContent"] = "<div>custom</div>"
                self.assertNotEqual(row, original, mode)
                sim = run(data, payload={"boolean": True})
                self.assertTrue(sim.failed, mode)
                self.assertFalse(any(c[0] == "POST" for c in data["calls"]))
                details = sim.results["Workspace_Ownership_Details"]["outputs"]
                self.assertEqual(details["page"], spec["name"])

    def test_all_26_null_descriptions_pass_read_only_without_metadata_edits(self):
        data = legacy_environment()
        before = copy.deepcopy(data["lists"]["Site Pages"])
        sim = run(data, payload={"boolean": True})
        self.assertFalse(sim.failed, sim.failed[:12])
        self.assertEqual(data["lists"]["Site Pages"], before)
        self.assertFalse(any(c[0] == "POST" for c in data["calls"]))
        self.assertEqual(len(sim.variables["PageBackups"]), 26)
        self.assertTrue(all(p["ownership"] == "exact-legacy-canvas" for p in sim.variables["PageBackups"]))

    def test_automatic_summary_and_manually_repaired_description_coexist(self):
        data = legacy_environment()
        data["lists"]["Site Pages"][1]["Description"] = portal.OWNER_MARKER + " | 1.0.2"
        data["lists"]["Site Pages"][2]["Description"] = "Auto-generated summary from the page."
        sim = run(data, payload={"boolean": True})
        self.assertFalse(sim.failed, sim.failed[:12])
        self.assertEqual(sim.variables["PageBackups"][0]["ownership"], "description-marker")
        self.assertEqual(sim.variables["PageBackups"][1]["ownership"], "exact-legacy-canvas")

    def test_unmarked_edited_or_wrongly_bound_pages_are_rejected_without_writes(self):
        for mode in ("text", "title", "list", "view", "layout", "extra", "draft", "checkout"):
            with self.subTest(mode=mode):
                data = legacy_environment()
                row = data["lists"]["Site Pages"][2]
                if mode == "text":
                    row["CanvasContent1"] = row["CanvasContent1"].replace("Registered projects", "Human authored")
                elif mode == "title":
                    row["Title"] = "My own project page"
                elif mode in ("list", "view"):
                    spec = flow.page_specs()[1]
                    identity = (data["meta"][spec["list"]]["Id"] if mode == "list" else
                                next(v["Id"] for v in data["views"][spec["list"]]
                                     if v["Title"] == spec["view"]))
                    row["CanvasContent1"] = row["CanvasContent1"].replace(identity, portal.gid("different"))
                elif mode == "layout":
                    row["LayoutWebpartsContent"] = "<div>custom layout</div>"
                elif mode == "extra":
                    row["CanvasContent1"] += "<p>New owner content</p>"
                elif mode == "draft":
                    row["File"]["Level"] = 2
                else:
                    row["File"]["CheckOutType"] = 0
                sim = run(data, payload={"boolean": True})
                self.assertTrue(sim.failed, mode)
                self.assertFalse(any(c[0] == "POST" for c in data["calls"]))
                key = "Workspace_State_Details" if mode in ("draft", "checkout") else "Workspace_Ownership_Details"
                self.assertEqual(sim.results[key]["outputs"]["page"], "ERP-Projects.aspx")

    def test_deploy_and_restore_preserve_null_description_and_original_canvas(self):
        data = legacy_environment()
        before = copy.deepcopy(data["lists"]["Site Pages"])
        sim = run(data)
        self.assertFalse(sim.failed, sim.failed[:12])
        backup = json.loads(next(v for k, v in data["backup_files"].items()
                                 if k.endswith("presentation-before.json")))
        self.assertTrue(all(p["page"]["Description"] is None for p in backup["pages"]))
        restored = run(data, "restore1", {"text": flow.BACKUP_ROOT + "/ERP-Facelift-facelift1",
                                        "boolean": True}, restoring=True)
        self.assertFalse(restored.failed, restored.failed[:12])
        for actual, expected in zip(data["lists"]["Site Pages"], before):
            for key in flow.PAGE_FIELDS:
                self.assertEqual(actual.get(key), expected.get(key))


if __name__ == "__main__":
    unittest.main()
