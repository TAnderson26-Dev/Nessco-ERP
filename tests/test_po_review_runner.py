"""Manual ERP staging bridge and generated PowerShell launcher checks."""

import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import review_po_pdfs as pilot

spec = importlib.util.spec_from_file_location("po_runner_builder",
                                             ROOT / "tools/build_po_review_runner.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def setup_staging(tmp):
    staging = Path(tmp) / "Houston Operations ERP - ERP Staging"
    (staging / "Processing").mkdir(parents=True)
    return staging


def pdf(path):
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((50, 60), "PURCHASE ORDER 405002999 " + "Example text " * 8)
        page.insert_text((50, 100), "SI PROJECT NO: 526008")
        document.save(path)


class StagingRunnerTests(unittest.TestCase):
    def test_generated_launcher_is_current_self_contained_and_parseable(self):
        generated = ROOT / "powershell" / "ERP PO Review.ps1"
        self.assertEqual(generated.read_text(encoding="utf-8-sig"), builder.build())
        self.assertNotIn("__READER__", builder.build())
        if shutil.which("pwsh"):
            command = ("$tokens=$null; $errors=$null; "
                       "[System.Management.Automation.Language.Parser]::ParseFile("
                       f"'{generated}',[ref]$tokens,[ref]$errors) > $null; "
                       "if ($errors.Count) { $errors | Format-List; exit 1 }")
            subprocess.run(["pwsh", "-NoProfile", "-Command", command],
                           check=True, capture_output=True, text=True)

    def test_staging_outputs_are_private_complete_and_non_destructive(self):
        with tempfile.TemporaryDirectory() as tmp:
            staging = setup_staging(tmp)
            source = staging / "Processing/PO405002999.pdf"
            quote = staging / "Processing/Graybar_Quotation_2003177318_RFQ-526008-002 <example>.pdf"
            pdf(source)
            quote.write_bytes(b"quotation content is not parsed as a PO")
            workbook = staging / "existing.xlsx"
            workbook.write_bytes(b"leave unchanged")
            before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in (source, quote, workbook)}
            with contextlib.redirect_stdout(io.StringIO()), patch.object(
                    pilot, "review_pdf", wraps=pilot.review_pdf) as review:
                self.assertEqual(pilot.review_staging(staging, "526008"), 1)
                self.assertEqual(review.call_count, 1)
            reports = list((staging / "PO Review Results").glob("*/review.json"))
            self.assertEqual(len(reports), 1)
            report = json.loads(reports[0].read_text())
            documents = report["documents"]
            self.assertEqual(len(documents), 2)
            self.assertTrue(all(not d["publishable"] for d in documents))
            supporting = next(d for d in documents if d["route"] == "SUPPORTING_DOCUMENT_REVIEW")
            self.assertEqual(supporting["lines"], [])
            self.assertEqual(supporting["issues"][0]["code"], "QUOTATION_FILENAME_HINT")
            summary = reports[0].with_name("summary.html").read_text()
            self.assertIn("<h1>PO review - manual bridge pilot</h1>", summary)
            self.assertIn("&lt;example&gt;", summary)
            self.assertNotIn("<example>", summary)
            self.assertEqual(list(staging.rglob("*.pending")), [])
            for path, digest in before.items():
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
            with contextlib.redirect_stdout(io.StringIO()):
                pilot.review_staging(staging, "526008")
            self.assertEqual(len(list((staging / "PO Review Results").glob("*/review.json"))), 2)
            self.assertEqual(reports[0].read_text(), json.dumps(report, indent=2) + "\n")

    def test_rejects_wrong_root_empty_and_oversized_batches(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "confirmed"):
                pilot.review_staging(tmp, "526008")
            staging = setup_staging(tmp)
            with self.assertRaisesRegex(ValueError, "No PDF"):
                pilot.review_staging(staging, "526008")
            for n in range(4):
                (staging / "Processing" / f"{n}.pdf").write_bytes(b"stub")
            with self.assertRaisesRegex(ValueError, "at most 3"):
                pilot.review_staging(staging, "526008")
            self.assertFalse((staging / "PO Review Results").exists())

    def test_linked_input_and_output_paths_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            staging = setup_staging(tmp)
            outside = Path(tmp) / "outside.pdf"
            pdf(outside)
            linked = staging / "Processing/linked.pdf"
            linked.symlink_to(outside)
            with self.assertRaisesRegex(ValueError, "non-linked"):
                pilot.review_staging(staging, "526008")
            linked.unlink()
            (staging / "Processing/Graybar Quotation.pdf").write_bytes(b"stub")
            (staging / "PO Review Results").symlink_to(Path(tmp), target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "linked directory"):
                pilot.review_staging(staging, "526008")

    def test_cli_staging_mode_rejects_mixed_arguments(self):
        for args in (["--output", "samples/report.json"], ["--ocr"], ["x.pdf"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                pilot.main(["--project", "526008", "--staging", "staging"] + args)

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell needed for launcher test")
    def test_launcher_round_trip_against_private_po_copy(self):
        paths = list((ROOT / "samples/procurement/Procurement/Open").glob("*/PO405002280*.pdf"))
        if not paths:
            self.skipTest("Private sample is not available.")
        with tempfile.TemporaryDirectory() as tmp:
            staging = setup_staging(tmp)
            source = staging / "Processing" / paths[0].name
            shutil.copyfile(paths[0], source)
            (staging / "Processing/Graybar Quotation.pdf").write_bytes(b"supporting document")
            command = ("$env:LOCALAPPDATA='" + tmp + "'; & '" +
                       str(ROOT / "powershell" / "ERP PO Review.ps1") + "' -StagingPath '" +
                       str(staging) + "' -ProjectNumber '625003' -PythonPath '" +
                       sys.executable + "'")
            run = subprocess.run(["pwsh", "-NoProfile", "-Command", command],
                                 capture_output=True, text=True, timeout=120)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            report = json.loads(next((staging / "PO Review Results").glob("*/review.json")).read_text())
            self.assertEqual(sum(len(d["lines"]) for d in report["documents"]), 2)
            self.assertIn("Verify OneDrive upload separately", run.stdout)
            self.assertTrue(source.exists())


if __name__ == "__main__":
    unittest.main()
