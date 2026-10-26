"""Analyzer regressions: each sanitized fixture must reproduce its recorded diagnosis (design Phase 19)."""

import json
import unittest
from pathlib import Path

from tools.diag.analyze import analyze, load_evidence, write_outputs
from tools.diag.sanitize import find_unsanitized

FIXTURES = Path(__file__).parent / "fixtures" / "diagnostics"
SUMMARY_KEYS = ("overallStatus", "outcome", "failureCode", "rootCauseClassification",
                "lastKnownGoodCheckpoint", "firstKnownBadCheckpoint", "failureBoundary")


def incidents():
    return sorted(p for p in FIXTURES.iterdir() if (p / "evidence.json").exists())


class IncidentFixtureTests(unittest.TestCase):
    def test_seed_incidents_present(self):
        names = {p.name for p in incidents()}
        self.assertTrue({"pdf-corruption-20261020", "facelift-v112-partial-apply",
                         "facelift-v117-ownership-safe-stop", "flow1-source-link"} <= names)

    def test_each_incident_reproduces_recorded_diagnosis(self):
        for path in incidents():
            with self.subTest(incident=path.name):
                evidence, complete = load_evidence(path)
                expected = json.loads((path / "expected.json").read_text())
                result = analyze(evidence, complete, repo_versions={})
                summary = result["summary"]
                for key in SUMMARY_KEYS:
                    if key in expected:
                        self.assertEqual(summary[key], expected[key], key)
                run = max(result["runs"], key=lambda r: ["PASS", "SAFE_STOP", "UNKNOWN", "DEFECT",
                                                         "PARTIAL_APPLY"].index(r["outcome"]))
                if "contentCodes" in expected:
                    self.assertEqual(sorted(f["code"] for f in run["contentFindings"]), sorted(expected["contentCodes"]))
                if "candidateCodes" in expected:
                    self.assertEqual([c["code"] for c in run["candidateStopCodes"]][:len(expected["candidateCodes"])],
                                     expected["candidateCodes"])
                for field, kind in expected.get("lineage", {}).items():
                    entry = next(l for l in run["lineage"] if l["field"] == field)
                    self.assertEqual(entry["mutation"]["type"], kind)
                for target in expected.get("searchTargets", []):
                    self.assertIn(target, summary["repositorySearchTargets"])

    def test_fixtures_are_reconstructed_complete_and_sanitized(self):
        for path in incidents():
            with self.subTest(incident=path.name):
                evidence, complete = load_evidence(path)
                self.assertEqual(evidence["provenance"], "RECONSTRUCTED")
                self.assertTrue(evidence.get("reconstructionSources"))
                self.assertEqual(complete, {"status": "COMPLETE"})
                self.assertEqual(find_unsanitized(evidence), [])

    def test_safe_stop_is_warn_not_defect(self):
        evidence, complete = load_evidence(FIXTURES / "facelift-v117-ownership-safe-stop")
        summary = analyze(evidence, complete, repo_versions={})["summary"]
        self.assertEqual((summary["overallStatus"], summary["outcome"]), ("WARN", "SAFE_STOP"))
        self.assertFalse(any("partial" in a.lower() for a in summary["recommendedNextActions"]))

    def test_outputs_written(self):
        import tempfile
        evidence, complete = load_evidence(FIXTURES / "flow1-source-link")
        result = analyze(evidence, complete, repo_versions={})
        with tempfile.TemporaryDirectory() as tmp:
            out = write_outputs(result, tmp)
            names = {p.name for p in Path(out).iterdir()}
            self.assertTrue({"summary.json", "ai-analysis.md", "human-summary.txt", "timeline.json",
                             "field-lineage.json", "repository-map.json"} <= names)
            text = (Path(out) / "ai-analysis.md").read_text()
            self.assertIn("RECONSTRUCTED", text)
            self.assertIn("SOURCE_FILE_GUID_NOT_RESOLVED", text)


if __name__ == "__main__":
    unittest.main()
