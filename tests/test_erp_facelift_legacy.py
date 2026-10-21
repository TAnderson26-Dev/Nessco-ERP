"""Recognize the complete original ERP canvas without modifying descriptions."""

import copy
import json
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


class LegacyOwnershipTests(unittest.TestCase):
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
