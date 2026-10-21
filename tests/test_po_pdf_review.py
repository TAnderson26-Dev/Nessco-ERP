"""Read-only PO extraction pilot: synthetic rules and optional private samples."""

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("po_pdf_review", ROOT / "review_po_pdfs.py")
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)

HEADERS = ["ITEM NO.", "SYSTEM", "MANUFACTURER", "MODEL NUMBER", "VENDOR PART\nNUMBER",
           "ITEM DESCRIPTION", "UoM", "QTY", "UNIT PRICE", "TOTAL", "DELIVERY DATE"]


def item(number="1", qty="2", unit="$ 5.00", total="$ 10.00"):
    return [number, "System", "Maker", "Model", "Part", "Example item", "EA", qty,
            unit, total, "ASAP"]


def result():
    return {"sha256": "synthetic", "lines": [], "printedTotals": [], "tableNotes": [],
            "issues": []}


def codes(report):
    return {i["code"] for i in report["issues"]}


class PoPdfRuleTests(unittest.TestCase):
    def test_numbers_are_decimal_and_ambiguous_formats_not_repaired(self):
        self.assertEqual(pilot.number("$ 1,392.00"), pilot.Decimal("1392.00"))
        self.assertEqual(pilot.number("USD 0.10"), pilot.Decimal("0.10"))
        for value in ("$ 1 ,392.00", "1.392,00", "1,23", "$1,06,648.00",
                      "NA", "", "Infinity", "$ -"):
            with self.subTest(value=value):
                self.assertIsNone(pilot.number(value))

    def test_project_id_comes_from_label_not_amounts_or_addresses(self):
        for project in ("625003", "525004A", "524000X", "NES-AMS0001"):
            text = (f"SI Project No. / Name: {project} Example\nTOTAL 245828.00\n"
                    "Street 876362\nPROJECT NO: 405002111")
            self.assertEqual(pilot.project_candidates(text), [project])
        self.assertEqual(pilot.project_candidates("SI PROJECT NO: 625003"), ["625003"])

    def test_extra_columns_preserve_mapping_and_raw_evidence(self):
        report = result()
        self.assertTrue(pilot.parse_table(report, [HEADERS, item()], 2, 1))
        line = report["lines"][0]
        self.assertEqual(line["manufacturer"], "Maker")
        self.assertEqual(line["modelNumber"], "Model")
        self.assertEqual(line["vendorPartNumber"], "Part")
        self.assertEqual(line["qty"], "2")
        self.assertEqual(line["lineTotal"], "10.00")
        self.assertEqual(line["evidenceKey"], "synthetic|p=2|t=1|r=2")
        self.assertEqual(line["deliveryDateRaw"], "ASAP")
        self.assertEqual(report["issues"], [])

    def test_duplicate_printed_items_are_never_collapsed(self):
        report = result()
        pilot.parse_table(report, [HEADERS, item(), item()], 1, 1)
        pilot.parse_totals(report, [["TOTAL NET GOODS", "20.00"]], 1)
        pilot.validate(report)
        self.assertEqual(len(report["lines"]), 2)
        self.assertNotEqual(*(line["evidenceKey"] for line in report["lines"]))
        self.assertIn("DUPLICATE_PRINTED_ITEM", codes(report))

    def test_rounding_and_exact_tolerance(self):
        for total, mismatch in [("$ 0.11", False), ("$ 0.12", False), ("$ 0.13", True)]:
            report = result()
            pilot.parse_table(report, [HEADERS, item(qty="3", unit="$ 0.035", total=total)], 1, 1)
            self.assertEqual("LINE_TOTAL_MISMATCH" in codes(report), mismatch)

    def test_invalid_negative_and_missing_lines_are_explicit(self):
        for cells, expected in [
            (item(qty="unknown"), "INVALID_LINE_NUMBER"),
            (item(qty="-1"), "NEGATIVE_LINE_VALUE"),
            (item(number="A"), "UNRECOGNIZED_ITEM_ROW"),
        ]:
            report = result()
            pilot.parse_table(report, [HEADERS, cells], 1, 1)
            self.assertIn(expected, codes(report))
        report = result()
        pilot.validate(report)
        self.assertIn("NO_LINES_EXTRACTED", codes(report))

    def test_section_labels_and_footer_not_imported_as_items(self):
        report = result()
        section = [""] * len(HEADERS)
        section[5] = "Section heading"
        footer = ["PO NOTE :\ntext"] + [None] * (len(HEADERS) - 1)
        pilot.parse_table(report, [HEADERS, section, item(), footer, item("2")], 1, 1)
        self.assertEqual(len(report["lines"]), 1)
        self.assertEqual(len(report["tableNotes"]), 1)

    def test_unknown_or_ambiguous_tables(self):
        report = result()
        self.assertFalse(pilot.parse_table(report, [["Supplier", "Price"]], 1, 1))
        self.assertTrue(pilot.parse_table(report, [HEADERS + ["QTY"]], 1, 1))
        self.assertIn("DUPLICATE_TABLE_HEADERS", codes(report))
        pilot.parse_table(report, [HEADERS, ["too short"]], 1, 1)
        self.assertIn("TABLE_ROW_WIDTH", codes(report))

    def test_total_reconciliation_and_missing_values(self):
        report = result()
        pilot.parse_table(report, [HEADERS, item()], 1, 1)
        pilot.parse_totals(report, [["TOTAL NET GOODS (USD)", "10.00"],
                                   ["TOTAL TAX", "1.00"], ["PO SUB-TOTAL", "11.00"]], 1)
        pilot.validate(report)
        self.assertEqual(report["lineSum"], "10.00")
        self.assertEqual(report["issues"], [])
        report["printedTotals"][-1]["value"] = "12.00"
        pilot.validate(report)
        self.assertIn("DOCUMENT_TOTAL_MISMATCH", codes(report))
        report["printedTotals"][0]["value"] = "9.00"
        pilot.validate(report)
        self.assertIn("NET_TOTAL_MISMATCH", codes(report))

    def test_unreadable_missing_and_repeated_totals_not_accepted(self):
        for totals in ([], [["TOTAL NET GOODS", "$ 1 0.00"]],
                       [["TOTAL NET GOODS", "10"], ["TOTAL NET GOODS", "10"]]):
            report = result()
            pilot.parse_table(report, [HEADERS, item()], 1, 1)
            pilot.parse_totals(report, totals, 1)
            pilot.validate(report)
            self.assertIn("NET_TOTAL_UNVERIFIED", codes(report))
        report = result()
        pilot.parse_table(report, [HEADERS, item()], 1, 1)
        pilot.parse_totals(report, [["TOTAL NET GOODS", "10"]], 1)
        pilot.validate(report)
        self.assertIn("DOCUMENT_TOTAL_UNVERIFIED", codes(report))

    def test_tiber_total_labels_preserve_blank_adjustments(self):
        report = result()
        pilot.parse_table(report, [HEADERS, item()], 1, 1)
        pilot.parse_totals(report, [["TOTAL NET GOODS", "10.00"],
                                   ["LUMPSUM DISCOUNT", ""], ["TAX", ""],
                                   ["TOTAL (USD)", "10.00"]], 1)
        pilot.validate(report)
        self.assertEqual(len(report["printedTotals"]), 4)
        self.assertEqual([t["value"] for t in report["printedTotals"]],
                         ["10.00", None, None, "10.00"])
        self.assertIn("DOCUMENT_TOTAL_UNVERIFIED", codes(report))
        self.assertNotIn("TOTAL_UNPARSED", codes(report))

    def test_tiber_explicit_tax_and_total_are_checked_without_guessing(self):
        for total, mismatch in [("11.00", False), ("12.00", True)]:
            with self.subTest(total=total):
                report = result()
                pilot.parse_table(report, [HEADERS, item()], 1, 1)
                pilot.parse_totals(report, [["TOTAL NET GOODS", "10.00"],
                                           ["TAX", "1.00"], ["TOTAL (USD)", total]], 1)
                pilot.validate(report)
                self.assertEqual("DOCUMENT_TOTAL_MISMATCH" in codes(report), mismatch)
                self.assertNotIn("DOCUMENT_TOTAL_UNVERIFIED", codes(report))

    def test_total_recovery_requires_independent_intact_pdf_word_evidence(self):
        report = result()
        pilot.parse_totals(report, [["TOTAL NET GOODS", "$ 6 6,562.37"]], 1,
                           {0: "$ 66,562.37"})
        total = report["printedTotals"][0]
        self.assertEqual(total["value"], "66562.37")
        self.assertEqual(total["raw"], "$ 6 6,562.37")
        self.assertEqual(total["pdfWordText"], "$ 66,562.37")
        self.assertIn("TOTAL_RECOVERED_FROM_PDF_WORDS", codes(report))
        report = result()
        pilot.parse_totals(report, [["TOTAL NET GOODS", "$ 6 6,562.37"]], 1,
                           {0: "$ 6 6,562.37"})
        self.assertIsNone(report["printedTotals"][0]["value"])
        self.assertIn("TOTAL_UNPARSED", codes(report))

    def test_blank_page_routes_to_ocr_without_source_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scan.pdf"
            with pymupdf.open() as document:
                document.new_page()
                document.save(path)
            before = path.read_bytes()
            report = pilot.review_pdf(path, "525004A")
            self.assertEqual(report["route"], "OCR_REQUIRED")
            self.assertFalse(report["publishable"])
            self.assertIn("PAGE_NEEDS_OCR", codes(report))
            self.assertEqual(report["sha256"], hashlib.sha256(before).hexdigest())
            self.assertEqual(path.read_bytes(), before)

    def test_non_po_document_cannot_be_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "not-po.pdf"
            with pymupdf.open() as document:
                page = document.new_page()
                page.insert_text((50, 50), "INVOICE " + "Sample invoice text. " * 5)
                document.save(path)
            report = pilot.review_pdf(path, "625003")
            self.assertIn("NOT_CONFIRMED_PO", codes(report))
            self.assertIn("NO_LINES_EXTRACTED", codes(report))
            self.assertFalse(report["publishable"])

    def test_limits_and_corrupt_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.pdf"
            path.write_bytes(b"not a PDF")
            self.assertIn("PDF_OPEN_FAILED", codes(pilot.review_pdf(path, "625003")))
            with patch.object(pilot, "MAX_BYTES", 2):
                self.assertIn("FILE_SIZE_LIMIT", codes(pilot.review_pdf(path, "625003")))
            path.unlink()
            with pymupdf.open() as document:
                document.new_page()
                document.save(path)
            with patch.object(pilot, "MAX_PAGES", 0):
                self.assertIn("PAGE_LIMIT", codes(pilot.review_pdf(path, "625003")))
            self.assertIn("NOT_PDF", codes(pilot.review_pdf(Path(tmp) / "x.xlsx", "625003")))

    def test_cli_refuses_unbounded_batches_invalid_ids_and_public_output(self):
        for argv in [
            ["--project", "625003", "--output", "samples/report.json"] + ["x.pdf"] * 4,
            ["--project", "bad", "--output", "samples/report.json", "x.pdf"],
            ["--project", "625003", "--output", "report.json", "x.pdf"],
        ]:
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    pilot.main(argv)

    def test_cli_saves_private_report_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "samples") as tmp:
            source = Path(tmp) / "scan.pdf"
            output = Path(tmp) / "report.json"
            with pymupdf.open() as document:
                document.new_page()
                document.save(source)
            argv = ["--project", "625003", "--output", str(output), str(source)]
            with contextlib.redirect_stdout(io.StringIO()) as console:
                self.assertEqual(pilot.main(argv), 1)
            self.assertEqual(json.loads(console.getvalue())["routes"], {"OCR_REQUIRED": 1})
            report = json.loads(output.read_text())
            self.assertFalse(report["documents"][0]["publishable"])
            before = output.read_bytes()
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                pilot.main(argv)
            self.assertEqual(before, output.read_bytes())


def make_scan(path, *, mixed=False):
    with pymupdf.open() as source:
        page = source.new_page()
        page.insert_text((55, 75), "PURCHASE ORDER 405002999", fontsize=20)
        page.insert_text((55, 110), "SI PROJECT NO: 526008", fontsize=18)
        page.insert_text((55, 145), "USD 250.00 - Example scanned purchase order", fontsize=16)
        png = page.get_pixmap(dpi=160).tobytes("png")
    with pymupdf.open() as document:
        if mixed:
            page = document.new_page()
            page.insert_text((55, 75), "PURCHASE ORDER 405002999 " + "Embedded text " * 8)
            page.insert_text((55, 110), "SI PROJECT NO: 526008")
        page = document.new_page()
        page.insert_image(page.rect, stream=png)
        document.save(path)


class PoOcrTests(unittest.TestCase):
    def test_windows_per_user_engine_discovery_and_explicit_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            executable = Path(tmp) / "Programs/Tesseract-OCR/tesseract.exe"
            executable.parent.mkdir(parents=True)
            executable.touch()
            with patch.object(pilot.shutil, "which", return_value=None), patch.dict(
                    os.environ, {"LOCALAPPDATA": tmp}, clear=True):
                self.assertEqual(pilot.find_tesseract(), str(executable))
                self.assertEqual(pilot.find_tesseract(executable), str(executable.resolve()))
                with self.assertRaises(FileNotFoundError):
                    pilot.find_tesseract(Path(tmp) / "missing.exe")
                executable.unlink()
                with self.assertRaises(FileNotFoundError):
                    pilot.find_tesseract()

    def test_embedded_text_does_not_invoke_ocr(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "text.pdf"
            with pymupdf.open() as document:
                page = document.new_page()
                page.insert_text((40, 60), "PURCHASE ORDER 405002999 " + "Example text " * 10)
                document.save(path)
            with patch.object(pilot, "ocr_page") as engine:
                report = pilot.review_pdf(path, "526008", ocr=True)
                engine.assert_not_called()
            self.assertEqual(report["ocrPages"], [])

    def test_ocr_failures_and_timeout_are_explicit_and_temporary_files_removed(self):
        for mode, expected in [("timeout", "OCR_TIMEOUT"), ("failure", "OCR_ENGINE_FAILED"),
                               ("missing", "OCR_OUTPUT_MISSING"), ("invalid", "OCR_PROCESSING_FAILED"),
                               ("large", "OCR_OUTPUT_LIMIT"), ("empty", "OCR_NO_TEXT")]:
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "scan.pdf"
                make_scan(path)
                workdirs = []

                def run(command, **kwargs):
                    workdirs.append(Path(command[1]).parent)
                    self.assertEqual(kwargs["timeout"], pilot.OCR_TIMEOUT)
                    self.assertFalse(kwargs.get("shell", False))
                    self.assertEqual(kwargs["env"]["OMP_THREAD_LIMIT"], "1")
                    self.assertEqual(command[-5:], ["-l", "eng", "--psm", "3", "tsv"])
                    if mode == "timeout":
                        raise subprocess.TimeoutExpired(command, pilot.OCR_TIMEOUT)
                    if mode == "failure":
                        return subprocess.CompletedProcess(command, 1)
                    if mode != "missing":
                        out = Path(command[2]).with_suffix(".tsv")
                        content = ("level\tpage_num\tblock_num\tpar_num\tline_num\tleft\ttop"
                                   "\twidth\theight\tconf\ttext\n")
                        if mode == "invalid":
                            content += "5\t1\t1\t1\t1\t0\t0\t20\t20\tnan\tExample\n"
                        elif mode == "large":
                            content = "x" * (pilot.MAX_OCR_OUTPUT_BYTES + 1)
                        out.write_text(content)
                    return subprocess.CompletedProcess(command, 0)

                with patch.object(pilot, "find_tesseract", return_value="test-engine"), patch.object(
                        pilot.subprocess, "run", side_effect=run):
                    report = pilot.review_pdf(path, "526008", ocr=True)
                self.assertIn(expected, codes(report))
                self.assertEqual(report["route"], "OCR_REQUIRED")
                self.assertFalse(report["publishable"])
                self.assertTrue(workdirs)
                self.assertTrue(all(not directory.exists() for directory in workdirs))

    def test_missing_engine_and_pixel_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scan.pdf"
            make_scan(path)
            with patch.object(pilot, "find_tesseract", side_effect=FileNotFoundError("missing")):
                report = pilot.review_pdf(path, "526008", ocr=True)
            self.assertIn("OCR_ENGINE_OR_FILE_MISSING", codes(report))
            with patch.object(pilot, "MAX_OCR_PIXELS", 1), patch.object(pilot.subprocess, "run") as run:
                report = pilot.review_pdf(path, "526008", ocr=True)
                run.assert_not_called()
            self.assertIn("OCR_PIXEL_LIMIT", codes(report))

    def test_raw_ocr_evidence_and_low_confidence_never_become_approved_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scan.pdf"
            make_scan(path)
            def run(command, **kwargs):
                Path(command[2]).with_suffix(".tsv").write_text("stub")
                return subprocess.CompletedProcess(command, 0)

            with patch.object(pilot, "find_tesseract", return_value="test-engine"), patch.object(
                    pilot.subprocess, "run", side_effect=run), patch.object(
                    pilot, "parse_ocr_tsv", return_value=("PURCHASE ORDER 405002999", [
                        {"text": "PURCHASE", "confidence": 40, "bboxPixels": [1, 2, 3, 4]}])):
                report = pilot.review_pdf(path, "526008", ocr=True)
            self.assertEqual(report["route"], "OCR_EXTRACTED_FOR_REVIEW")
            self.assertIn("OCR_LOW_CONFIDENCE", codes(report))
            self.assertIn("OCR_TABLE_REVIEW_REQUIRED", codes(report))
            self.assertIn("NO_LINES_EXTRACTED", codes(report))
            self.assertEqual(report["lines"], [])
            self.assertEqual(report["ocrPages"][0]["words"][0]["bboxPixels"], [1, 2, 3, 4])
            self.assertFalse(report["publishable"])

    def test_large_image_with_text_header_still_triggers_ocr(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scan.pdf"
            make_scan(path)
            modified = Path(tmp) / "mixed-layer.pdf"
            with pymupdf.open(path) as document:
                document[0].insert_text((50, 30), "Document archive copy " * 4)
                document.save(modified)
            with patch.object(pilot, "ocr_page", return_value=None) as engine:
                report = pilot.review_pdf(modified, "526008", ocr=True)
                engine.assert_called_once()
            self.assertEqual(report["route"], "OCR_REQUIRED")

    def test_tsv_malformed_headers_and_confidence_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.tsv"
            for text in ("bad\theader\n", "level\tpage_num\tblock_num\tpar_num\tline_num"
                         "\tleft\ttop\twidth\theight\tconf\ttext\n"
                         "5\t1\t1\t1\t1\t0\t0\t10\t10\t101\tExample\n"):
                path.write_text(text)
                with self.assertRaises(ValueError):
                    pilot.parse_ocr_tsv(path)

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract is needed for integration test")
    def test_real_ocr_on_scanned_and_mixed_pdfs(self):
        for mixed in (False, True):
            with self.subTest(mixed=mixed), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "PO405002999.pdf"
                make_scan(path, mixed=mixed)
                before = hashlib.sha256(path.read_bytes()).hexdigest()
                report = pilot.review_pdf(path, "526008", ocr=True)
                self.assertEqual(report["route"], "OCR_EXTRACTED_FOR_REVIEW")
                self.assertEqual(report["poCandidates"], ["405002999"])
                self.assertEqual(report["projectCandidates"], ["526008"])
                self.assertEqual(report["currencyCandidates"], ["USD"])
                evidence = report["ocrPages"]
                self.assertEqual(len(evidence), 1)
                self.assertEqual(evidence[0]["page"], 2 if mixed else 1)
                self.assertIn("PURCHASE ORDER", evidence[0]["text"])
                self.assertGreater(len(evidence[0]["words"]), 5)
                self.assertEqual(evidence[0]["dpi"], 300)
                self.assertFalse(report["publishable"])
                self.assertEqual(report["reviewState"], "NEEDS_REVIEW")
                self.assertEqual(report["lines"], [])
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)
                json.dumps(report)


class PrivatePoSampleTests(unittest.TestCase):
    def test_tiber_net_totals_reconcile_without_relaxing_line_checks(self):
        for po, expected, count in [("405002318", "66562.37", 29),
                                    ("405002326", "100709.15", 14)]:
            paths = list((ROOT / "samples").glob(f"PO{po}*.pdf"))
            if not paths:
                self.skipTest("Private Tiber PDFs are not present.")
            with self.subTest(po=po):
                report = pilot.review_pdf(paths[0], "526008")
                self.assertEqual(len(report["lines"]), count)
                self.assertEqual(report["lineSum"], expected)
                self.assertEqual(report["printedTotals"][0]["value"], expected)
                self.assertEqual([t["label"] for t in report["printedTotals"]],
                                 ["TOTAL NET GOODS", "LUMPSUM DISCOUNT", "TAX", "TOTAL (USD)"])
                self.assertEqual(report["printedTotals"][-1]["value"], expected)
                self.assertIsNone(report["printedTotals"][1]["value"])
                self.assertIsNone(report["printedTotals"][2]["value"])
                self.assertIn("DOCUMENT_TOTAL_UNVERIFIED", codes(report))
                self.assertNotIn("NET_TOTAL_UNVERIFIED", codes(report))
                self.assertNotIn("NET_TOTAL_MISMATCH", codes(report))
                self.assertFalse(report["publishable"])
                if po == "405002318":
                    self.assertIn("LINE_TOTAL_MISMATCH", codes(report))
                    self.assertIn("DUPLICATE_PRINTED_ITEM", codes(report))

    def test_three_verified_layout_samples_are_read_only(self):
        root = ROOT / "samples/procurement/Procurement/Open"
        for po, lines in [("405002280", 2), ("405002111", 2), ("405002062", 22)]:
            paths = list(root.glob(f"*/PO{po}*.pdf"))
            if not paths:
                self.skipTest("Private PO samples are not present.")
            with self.subTest(po=po):
                path = paths[0]
                before = hashlib.sha256(path.read_bytes()).hexdigest()
                with patch.object(pilot, "ocr_page") as engine:
                    report = pilot.review_pdf(path, "625003", ocr=True)
                    engine.assert_not_called()
                self.assertEqual(report["route"], "EXTRACTED_FOR_REVIEW")
                self.assertEqual(len(report["lines"]), lines)
                self.assertEqual(report["poCandidates"], [po])
                self.assertEqual(report["projectCandidates"], ["625003"])
                self.assertEqual(report["reviewState"], "NEEDS_REVIEW")
                self.assertFalse(report["publishable"])
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)
                json.dumps(report)


if __name__ == "__main__":
    unittest.main()
