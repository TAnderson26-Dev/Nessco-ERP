param(
    [string]$StagingPath = "C:\Users\TreyAnderson\Nessco Group\Houston Operations ERP - ERP Staging",
    [string]$ProjectNumber = "526008",
    [string]$PythonPath = (Join-Path $env:LOCALAPPDATA "NesscoERP\pdf-reader\Scripts\python.exe")
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
    throw "ERP Python environment not found: $PythonPath"
}
if (-not (Test-Path -LiteralPath $StagingPath -PathType Container)) {
    throw "ERP Staging folder not found: $StagingPath"
}

$reader = @'
"""Read-only, small-batch PO extraction pilot. Never publishes ERP records."""

import argparse
from collections import Counter
from contextlib import redirect_stdout
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import html
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

import pymupdf

SCHEMA_VERSION = "PO-PDF-REVIEW-2"
MAX_FILES = 3
MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 10
OCR_DPI = 300
OCR_TIMEOUT = 60
MAX_OCR_PIXELS = 20_000_000
MAX_OCR_OUTPUT_BYTES = 4 * 1024 * 1024
PROJECT_ID = r"(?:\d{6}[A-Z]?|NES-AMS\d{4})"
REQUIRED_COLUMNS = {"ITEM NO.", "ITEM DESCRIPTION", "UOM", "QTY", "UNIT PRICE", "TOTAL"}
TOLERANCE = Decimal("0.01")


def clean(value):
    return " ".join((value or "").split())


def number(value):
    """Accept the observed US number format, but never repair spaced digits."""
    text = clean(value)
    text = re.sub(r"^(?:USD\s*|\$\s*)", "", text)
    if not re.fullmatch(r"-?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?", text):
        return None
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation:
        return None


def money(value):
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def project_candidates(text):
    candidates = set()
    for line in text.splitlines():
        label = re.search(r"(?:SI\s+)?PROJECT\s+NO(?:\.\s*/\s*NAME)?[.:]?\s*(.*)",
                          line, re.I)
        if label:
            candidates.update(re.findall(
                rf"(?<![A-Z0-9-]){PROJECT_ID}(?![A-Z0-9-])", label[1].upper()))
    return sorted(candidates)


def issue(result, code, message, page=None, row=None):
    entry = {"code": code, "message": message}
    if page is not None:
        entry["page"] = page
    if row is not None:
        entry["tableRow"] = row
    result["issues"].append(entry)


def parse_table(result, rows, page, table_index):
    if not rows:
        return False
    headers = [clean(v).upper() for v in rows[0]]
    if not REQUIRED_COLUMNS.issubset(headers):
        return False
    if len(headers) != len(set(headers)):
        issue(result, "DUPLICATE_TABLE_HEADERS", "Table columns are ambiguous.", page)
        return True
    cols = {name: index for index, name in enumerate(headers)}
    footer = False
    for row_index, row in enumerate(rows[1:], 2):
        if len(row) != len(headers):
            issue(result, "TABLE_ROW_WIDTH", "Row does not match its header.", page, row_index)
            continue
        raw = {name: clean(row[index]) for name, index in cols.items()}
        if not any(raw.values()):
            continue
        if raw["ITEM NO."].startswith("PO NOTE"):
            footer = True
        if footer:
            continue
        item = raw["ITEM NO."]
        if not item and not any(raw[k] for k in ("QTY", "UNIT PRICE", "TOTAL")):
            result["tableNotes"].append({
                "page": page, "table": table_index, "tableRow": row_index, "cells": raw,
            })
            continue
        if not re.fullmatch(r"\d+", item):
            issue(result, "UNRECOGNIZED_ITEM_ROW",
                  "Financial or item row lacks a numeric item number.", page, row_index)
            continue
        values = {name: number(raw[name]) for name in ("QTY", "UNIT PRICE", "TOTAL")}
        line = {
            "evidenceKey": f"{result['sha256']}|p={page}|t={table_index}|r={row_index}",
            "page": page,
            "table": table_index,
            "tableRow": row_index,
            "printedItemNumber": item,
            "description": raw["ITEM DESCRIPTION"],
            "manufacturer": raw.get("MANUFACTURER", ""),
            "modelNumber": raw.get("MODEL NUMBER", ""),
            "vendorPartNumber": raw.get("VENDOR PART NUMBER", ""),
            "uom": raw["UOM"],
            "qty": str(values["QTY"]) if values["QTY"] is not None else None,
            "unitPrice": str(values["UNIT PRICE"]) if values["UNIT PRICE"] is not None else None,
            "lineTotal": str(values["TOTAL"]) if values["TOTAL"] is not None else None,
            "deliveryDateRaw": raw.get("DELIVERY DATE", ""),
            "rawCells": raw,
        }
        result["lines"].append(line)
        if not line["description"]:
            issue(result, "DESCRIPTION_MISSING", "Item description is blank.", page, row_index)
        if any(v is None for v in values.values()):
            issue(result, "INVALID_LINE_NUMBER",
                  "Quantity or price is missing or has an unsupported format.", page, row_index)
        elif any(v < 0 for v in values.values()):
            issue(result, "NEGATIVE_LINE_VALUE",
                  "Negative values need credit/adjustment handling.", page, row_index)
        elif abs((values["QTY"] * values["UNIT PRICE"]).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP) - values["TOTAL"]) > TOLERANCE:
            issue(result, "LINE_TOTAL_MISMATCH",
                  "Quantity multiplied by unit price differs from the printed total.", page, row_index)
    return True


def parse_totals(result, rows, page, amount_evidence=None):
    for row_index, row in enumerate(rows):
        if len(row) != 2:
            continue
        label, raw = map(clean, row)
        upper = label.upper()
        if not re.fullmatch(
                r"(?:(?:TOTAL NET GOODS|TOTAL TAX|TAX|PO SUB-TOTAL|LUMPSUM DISCOUNT)"
                r"(?: \([A-Z]{3}\))?|TOTAL \([A-Z]{3}\))",
                upper):
            continue
        value = number(raw)
        evidence = (amount_evidence or {}).get(row_index)
        recovered = evidence is not None and value is None and number(evidence) is not None
        if recovered:
            value = number(evidence)
            issue(result, "TOTAL_RECOVERED_FROM_PDF_WORDS",
                  f"Printed total '{label}' recovered from the same cell's PDF words; raw retained.", page)
        total = {
            "page": page, "label": label, "raw": raw,
            "value": str(value) if value is not None else None,
        }
        if recovered:
            total.update(pdfWordText=evidence, extractionMethod="PDF_WORDS_SAME_CELL")
        result["printedTotals"].append(total)
        if value is None and raw.upper() not in ("", "NA", "N/A"):
            issue(result, "TOTAL_UNPARSED",
                  f"Printed total '{label}' has an unsupported number format.", page)


def validate(result):
    counts = Counter(line["printedItemNumber"] for line in result["lines"])
    for item, count in counts.items():
        if count > 1:
            issue(result, "DUPLICATE_PRINTED_ITEM",
                  f"Printed item {item} occurs {count} times; retain separate evidence rows.")
    if not result["lines"]:
        issue(result, "NO_LINES_EXTRACTED", "No supported PO line items were extracted.")
        return
    totals = [x for x in result["printedTotals"] if x["label"].upper().startswith("TOTAL NET GOODS")]
    if len(totals) != 1 or totals[0]["value"] is None:
        issue(result, "NET_TOTAL_UNVERIFIED", "A single readable net-goods total is required.")
        return
    if any(line["lineTotal"] is None for line in result["lines"]):
        issue(result, "INCOMPLETE_LINE_SUM", "Cannot reconcile incomplete line totals.")
        return
    net = Decimal(totals[0]["value"])
    line_sum = sum((Decimal(x["lineTotal"]) for x in result["lines"]), Decimal(0))
    result["lineSum"] = money(line_sum)
    if abs(line_sum - net) > TOLERANCE:
        issue(result, "NET_TOTAL_MISMATCH", "Extracted line sum differs from printed net goods.")
    taxes = [x for x in result["printedTotals"]
             if re.fullmatch(r"(?:TOTAL TAX|TAX)(?: \([A-Z]{3}\))?", x["label"].upper())]
    discounts = [x for x in result["printedTotals"] if x["label"].upper() == "LUMPSUM DISCOUNT"]
    subtotals = [x for x in result["printedTotals"]
                if (x["label"].upper().startswith("PO SUB-TOTAL") or
                    re.fullmatch(r"TOTAL \([A-Z]{3}\)", x["label"].upper()))]
    # Blank tax/discount fields are not evidence of zero.
    if (len(taxes) == 1 and taxes[0]["value"] is not None and
            len(subtotals) == 1 and subtotals[0]["value"] is not None and not discounts):
        if abs(net + Decimal(taxes[0]["value"]) - Decimal(subtotals[0]["value"])) > TOLERANCE:
            issue(result, "DOCUMENT_TOTAL_MISMATCH", "Net goods plus tax differs from PO subtotal.")
    else:
        issue(result, "DOCUMENT_TOTAL_UNVERIFIED",
              "Tax, discount or subtotal needs review; blank values are not assumed to be zero.")


def find_tesseract(explicit=None):
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"Tesseract executable not found: {path}")
        return str(path.resolve())
    found = shutil.which("tesseract")
    if found:
        return found
    for variable, suffix in (("LOCALAPPDATA", "Programs/Tesseract-OCR/tesseract.exe"),
                             ("ProgramFiles", "Tesseract-OCR/tesseract.exe")):
        root = os.environ.get(variable)
        if root:
            path = Path(root) / suffix
            if path.is_file():
                return str(path)
    raise FileNotFoundError("Tesseract not found on PATH or in standard Windows install locations.")


def parse_ocr_tsv(path):
    words = []
    groups = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        required = {"level", "page_num", "block_num", "par_num", "line_num", "left", "top",
                    "width", "height", "conf", "text"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("OCR TSV is missing required columns.")
        for row in reader:
            if None in row or any(row.get(key) is None for key in required):
                raise ValueError("OCR TSV contains an incomplete or oversized row.")
            if row["level"] != "5":
                continue
            text = (row["text"] or "").strip()
            if not text:
                continue
            confidence = float(row["conf"])
            bbox = [int(row[key]) for key in ("left", "top", "width", "height")]
            if not math.isfinite(confidence) or not 0 <= confidence <= 100 or min(bbox) < 0:
                raise ValueError("OCR TSV contains invalid word geometry or confidence.")
            group = tuple(int(row[key]) for key in ("page_num", "block_num", "par_num", "line_num"))
            words.append({"text": text, "confidence": confidence, "bboxPixels": bbox})
            groups.setdefault(group, []).append(text)
    return "\n".join(" ".join(line) for line in groups.values()), words


def ocr_page(page, result, executable):
    evidence = {"page": page.number + 1, "method": "TESSERACT", "language": "eng",
                "dpi": OCR_DPI, "status": "FAILED", "text": "", "words": []}
    result["ocrPages"].append(evidence)
    width = math.ceil(page.rect.width * OCR_DPI / 72)
    height = math.ceil(page.rect.height * OCR_DPI / 72)
    if width <= 0 or height <= 0 or width * height > MAX_OCR_PIXELS:
        issue(result, "OCR_PIXEL_LIMIT", "Page exceeds the OCR render-pixel budget.", page.number + 1)
        return None
    try:
        engine = find_tesseract(executable)
        with tempfile.TemporaryDirectory(prefix="nessco-po-ocr-") as tmp:
            image = Path(tmp) / "page.png"
            output = Path(tmp) / "recognized"
            log = Path(tmp) / "engine.log"
            pixmap = page.get_pixmap(dpi=OCR_DPI, colorspace=pymupdf.csGRAY, alpha=False)
            evidence["imageSizePixels"] = [pixmap.width, pixmap.height]
            pixmap.save(image)
            del pixmap
            env = dict(os.environ, OMP_THREAD_LIMIT="1")
            with log.open("wb") as diagnostics:
                process = subprocess.run(
                    [engine, str(image), str(output), "-l", "eng", "--psm", "3", "tsv"],
                    stdout=diagnostics, stderr=diagnostics, timeout=OCR_TIMEOUT,
                    check=False, env=env,
                )
            if process.returncode:
                with log.open("rb") as diagnostics:
                    detail = diagnostics.read(1500).decode("utf-8", errors="replace").strip()
                issue(result, "OCR_ENGINE_FAILED",
                      f"Tesseract exited {process.returncode}: {detail}", page.number + 1)
                return None
            tsv = output.with_suffix(".tsv")
            if not tsv.is_file():
                issue(result, "OCR_OUTPUT_MISSING", "Tesseract produced no TSV evidence.", page.number + 1)
                return None
            if tsv.stat().st_size > MAX_OCR_OUTPUT_BYTES:
                issue(result, "OCR_OUTPUT_LIMIT", "OCR evidence exceeds the output limit.", page.number + 1)
                return None
            text, words = parse_ocr_tsv(tsv)
    except subprocess.TimeoutExpired:
        issue(result, "OCR_TIMEOUT", f"OCR exceeded {OCR_TIMEOUT} seconds.", page.number + 1)
        return None
    except FileNotFoundError as error:
        issue(result, "OCR_ENGINE_OR_FILE_MISSING", str(error), page.number + 1)
        return None
    except (OSError, RuntimeError, ValueError, csv.Error) as error:
        issue(result, "OCR_PROCESSING_FAILED", str(error), page.number + 1)
        return None
    evidence.update(text=text, words=words)
    if not words:
        evidence["status"] = "EMPTY"
        issue(result, "OCR_NO_TEXT", "OCR found no readable words; page requires review.", page.number + 1)
        return None
    evidence["status"] = "EXTRACTED_FOR_REVIEW"
    evidence["meanWordConfidence"] = round(sum(w["confidence"] for w in words) / len(words), 2)
    if any(w["confidence"] < 80 for w in words):
        issue(result, "OCR_LOW_CONFIDENCE", "One or more OCR words score below 80/100.", page.number + 1)
    issue(result, "OCR_TABLE_REVIEW_REQUIRED",
          "OCR text is evidence only; scanned line-item tables are not reconstructed or approved.",
          page.number + 1)
    return text


def has_large_image(page):
    area = page.rect.get_area()
    return area > 0 and any(pymupdf.Rect(image["bbox"]).get_area() / area >= 0.5
                            for image in page.get_image_info())


def review_pdf(path, expected_project, *, ocr=False, tesseract=None):
    path = Path(path)
    result = {
        "schemaVersion": SCHEMA_VERSION,
        "sourcePath": str(path.resolve()),
        "sha256": None,
        "expectedProject": expected_project,
        "projectCandidates": [],
        "poCandidates": [],
        "currencyCandidates": [],
        "headerEvidence": [],
        "ocrPages": [],
        "reviewState": "NEEDS_REVIEW",
        "route": "MANUAL_REVIEW",
        "publishable": False,
        "lines": [],
        "tableNotes": [],
        "printedTotals": [],
        "issues": [],
    }
    if path.suffix.lower() != ".pdf":
        issue(result, "NOT_PDF", "Input must be a PDF file.")
        return result
    if path.stat().st_size > MAX_BYTES:
        issue(result, "FILE_SIZE_LIMIT", f"File exceeds {MAX_BYTES} bytes; split before review.")
        return result
    with path.open("rb") as handle:
        content = handle.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        issue(result, "FILE_SIZE_LIMIT", "File grew past the size limit during reading.")
        return result
    result["sha256"] = hashlib.sha256(content).hexdigest()
    try:
        document = pymupdf.open(stream=content, filetype="pdf")
    except (pymupdf.FileDataError, RuntimeError) as error:
        issue(result, "PDF_OPEN_FAILED", str(error))
        return result
    with document:
        result["pageCount"] = len(document)
        if document.needs_pass:
            issue(result, "PDF_ENCRYPTED", "Password-protected PDF needs an approved unlock process.")
            return result
        if len(document) > MAX_PAGES:
            issue(result, "PAGE_LIMIT", f"Document exceeds {MAX_PAGES} pages; not partially parsed.")
            return result
        texts = []
        ocr_needed = False
        ocr_incomplete = False
        for page in document:
            text = page.get_text(sort=True)
            low_text = len(re.sub(r"\s", "", text)) < 40
            tables = []
            if not low_text:
                with redirect_stdout(sys.stderr):
                    tables = page.find_tables().tables
            for table_index, table in enumerate(tables, 1):
                rows = table.extract()
                if not parse_table(result, rows, page.number + 1, table_index):
                    amount_evidence = {}
                    if table.col_count == 2:
                        for index, table_row in enumerate(table.rows):
                            cell = table_row.cells[1]
                            if cell is not None:
                                words = sorted(page.get_text("words", clip=cell),
                                               key=lambda word: (word[1], word[0]))
                                # Only intact numeric words qualify; do not join split digits.
                                if len(words) == 2 and words[0][4] == "$":
                                    amount_evidence[index] = "$ " + words[1][4]
                                elif len(words) == 1:
                                    amount_evidence[index] = words[0][4]
                    parse_totals(result, rows, page.number + 1, amount_evidence)
            # A full-page scan may have a watermark/header but no body text layer.
            if low_text or has_large_image(page):
                ocr_needed = True
                if ocr:
                    recognized = ocr_page(page, result, tesseract)
                    if recognized is None:
                        ocr_incomplete = True
                    else:
                        text = recognized if low_text else text + "\n" + recognized
                else:
                    ocr_incomplete = True
                    issue(result, "PAGE_NEEDS_OCR",
                          "Page lacks sufficient text or contains a large image; OCR is disabled.",
                          page.number + 1)
            texts.append(text)
        text = "\n".join(texts)
        for page_number, page_text in enumerate(texts, 1):
            for line in page_text.splitlines():
                if re.search(r"(?:^|\s)(?:TO:|P\.O\. DATE|SI PROJECT NO|PROJECT NO:|"
                             r"SI Project No\. / Name:|PAYMENT TERMS)", line, re.I):
                    result["headerEvidence"].append({"page": page_number, "text": clean(line)})
        issue(result, "HEADER_REVIEW_REQUIRED",
              "Supplier, dates, terms and revisions remain raw evidence, not verified master data.")
        if not re.search(r"\bPURCHASE\s+ORDER\b", text, re.I):
            issue(result, "NOT_CONFIRMED_PO", "Document does not contain a purchase-order heading.")
        result["poCandidates"] = sorted(set(re.findall(r"\b\d{9}\b", text)))
        if len(result["poCandidates"]) != 1:
            issue(result, "PO_ID_AMBIGUOUS", "A single nine-digit PO candidate could not be confirmed.")
        filename_ids = set(re.findall(r"(?i)\bPO[- ]?(\d{9})\b", path.stem))
        if filename_ids and filename_ids != set(result["poCandidates"]):
            issue(result, "FILENAME_PO_CONFLICT", "Filename and document PO candidates disagree.")
        result["projectCandidates"] = project_candidates(text)
        if result["projectCandidates"] != [expected_project]:
            issue(result, "PROJECT_UNVERIFIED",
                  "Document project candidates do not uniquely match the supplied project.")
        result["currencyCandidates"] = sorted(set(re.findall(r"\b(?:USD|GBP|EUR)\b", text)))
        if len(result["currencyCandidates"]) != 1:
            issue(result, "CURRENCY_UNVERIFIED", "Currency code is absent or ambiguous; '$' is insufficient.")
        validate(result)
        if ocr_needed:
            result["route"] = "OCR_REQUIRED" if ocr_incomplete else "OCR_EXTRACTED_FOR_REVIEW"
        elif result["lines"]:
            result["route"] = "EXTRACTED_FOR_REVIEW"
    return result


def review_staging(staging, project):
    """One manual batch of ERP-owned copies; no cloud APIs or production writes."""
    staging = Path(staging).resolve(strict=True)
    if staging.name != "Houston Operations ERP - ERP Staging":
        raise ValueError("Select the confirmed Houston Operations ERP - ERP Staging library root.")
    processing = staging / "Processing"
    if processing.is_symlink() or processing.resolve(strict=True).parent != staging:
        raise ValueError("Processing must be a direct, non-linked folder inside ERP Staging.")
    files = sorted((p for p in processing.iterdir() if p.suffix.lower() == ".pdf"),
                   key=lambda p: p.name.lower())
    if not files:
        raise ValueError("No PDF files found directly inside ERP Staging/Processing.")
    if len(files) > MAX_FILES:
        raise ValueError(f"Found {len(files)} PDFs; this pilot accepts at most {MAX_FILES} per run.")
    if any(p.is_symlink() or not p.is_file() or p.resolve().parent != processing.resolve()
           for p in files):
        raise ValueError("Processing inputs must be regular, non-linked PDF files.")
    results = []
    for source in files:
        before = source.stat()
        if before.st_size > MAX_BYTES:
            raise ValueError(f"{source.name}: exceeds the {MAX_BYTES}-byte input limit.")
        with source.open("rb") as handle:
            content = handle.read(MAX_BYTES + 1)
        if len(content) > MAX_BYTES:
            raise ValueError(f"{source.name}: grew past the input limit.")
        after = source.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError(f"{source.name}: changed during reading; wait for sync and retry.")
        if re.search(r"\b(?:quotation|quote|rfq)\b", source.stem.replace("_", " "), re.I):
            result = {
                "schemaVersion": SCHEMA_VERSION, "sourcePath": str(source),
                "sha256": hashlib.sha256(content).hexdigest(), "expectedProject": project,
                "reviewState": "NEEDS_REVIEW", "publishable": False,
                "route": "SUPPORTING_DOCUMENT_REVIEW", "lines": [], "issues": [{
                    "code": "QUOTATION_FILENAME_HINT",
                    "message": "Filename suggests quotation/RFQ; not processed as an issued PO.",
                }],
            }
        else:
            with tempfile.TemporaryDirectory(prefix="nessco-po-snapshot-") as tmp:
                snapshot = Path(tmp) / source.name
                snapshot.write_bytes(content)
                result = review_pdf(snapshot, project, ocr=True)
                result["sourcePath"] = str(source)
        results.append(result)

    output_root = staging / "PO Review Results"
    if output_root.is_symlink():
        raise ValueError("PO Review Results must not be a linked directory.")
    output_root.mkdir(exist_ok=True)
    if output_root.resolve().parent != staging:
        raise ValueError("Output directory must remain inside ERP Staging.")
    batch_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:12]
    destination = output_root / batch_id
    destination.mkdir()
    report = {
        "schemaVersion": SCHEMA_VERSION, "batchId": batch_id,
        "createdUtc": datetime.now(timezone.utc).isoformat(),
        "purpose": "Manual bridge pilot. Not an ERP import or financial approval.",
        "documents": results,
    }
    rows = []
    for result in results:
        values = (Path(result["sourcePath"]).name, result["route"], str(len(result["lines"])),
                  "; ".join(i["code"] for i in result["issues"]))
        rows.append("<tr>" + "".join(f"<td>{html.escape(v)}</td>" for v in values) + "</tr>")
    summary = (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        "<title>ERP PO Review - manual pilot</title>"
        "<body><h1>PO review - manual bridge pilot</h1>"
        "<p>All documents need review. Nothing is approved or imported into ERP lists.</p>"
        "<p>Scanned text is evidence only; scanned table reconstruction is not implemented.</p>"
        "<table border=\"1\"><tr><th>File</th><th>Route</th><th>Native line candidates</th>"
        "<th>Findings</th></tr>" + "".join(rows) +
        "</table><p>Detailed evidence is in review.json in this folder.</p></body></html>"
    )
    # Publish each complete file under its final extension only after copying.
    with tempfile.TemporaryDirectory(prefix="nessco-po-report-") as tmp:
        for name, text in (("review.json", json.dumps(report, indent=2) + "\n"),
                           ("summary.html", summary)):
            local = Path(tmp) / name
            local.write_text(text, encoding="utf-8")
            pending = destination / (name + ".pending")
            shutil.copyfile(local, pending)
            pending.rename(destination / name)
    print(f"Review output: {destination}")
    print(f"Documents: {len(results)}; native line candidates: "
          f"{sum(len(r['lines']) for r in results)}. All NEEDS_REVIEW.")
    print("Local reports saved. Verify OneDrive upload separately; no ERP list records were created.")
    return 0 if all(r["route"] in ("EXTRACTED_FOR_REVIEW", "OCR_EXTRACTED_FOR_REVIEW",
                                 "SUPPORTING_DOCUMENT_REVIEW") for r in results) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, help="Expected project ID, independently verified.")
    parser.add_argument("--output", type=Path, help="New JSON report; never overwritten.")
    parser.add_argument("--staging", type=Path, help="Run one manual batch in the verified ERP staging library.")
    parser.add_argument("--ocr", action="store_true", help="Enable local English Tesseract fallback.")
    parser.add_argument("--tesseract", type=Path, help="Explicit path to the Tesseract executable.")
    parser.add_argument("pdfs", nargs="*", type=Path)
    args = parser.parse_args(argv)
    if args.tesseract and not args.ocr:
        parser.error("--tesseract requires --ocr.")
    if not re.fullmatch(PROJECT_ID, args.project):
        parser.error("Unsupported project ID format.")
    if args.staging:
        if args.pdfs or args.output or args.ocr or args.tesseract:
            parser.error("--staging cannot be combined with individual-file/OCR arguments.")
        try:
            return review_staging(args.staging, args.project)
        except (OSError, ValueError) as error:
            parser.exit(2, f"Staging review failed: {error}\n")
    if not args.output or not args.pdfs:
        parser.error("Supply --output and at least one PDF, or use --staging.")
    if len(args.pdfs) > MAX_FILES:
        parser.error(f"Review at most {MAX_FILES} PDFs per batch.")
    if len({p.resolve() for p in args.pdfs}) != len(args.pdfs):
        parser.error("Duplicate input paths are not allowed.")
    samples = Path(__file__).resolve().parent / "samples"
    output = args.output.resolve()
    if samples not in output.parents or output.suffix.lower() != ".json":
        parser.error("Store the private JSON report inside the gitignored samples directory.")
    if output.exists():
        parser.error("Output exists; choose a new report path.")
    try:
        results = [review_pdf(p, args.project, ocr=args.ocr, tesseract=args.tesseract)
                   for p in args.pdfs]
        report = {"schemaVersion": SCHEMA_VERSION, "documents": results}
        with output.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
            handle.write("\n")
    except OSError as error:
        parser.exit(2, f"PO review failed: {error}\n")
    summary = {
        "documents": len(results),
        "lines": sum(len(r["lines"]) for r in results),
        "routes": dict(Counter(r["route"] for r in results)),
        "issues": dict(Counter(i["code"] for r in results for i in r["issues"])),
    }
    print(json.dumps(summary))
    return 0 if all(r["route"] in ("EXTRACTED_FOR_REVIEW", "OCR_EXTRACTED_FOR_REVIEW")
                    for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
'@

$tempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("Nessco-PO-Review-" + [guid]::NewGuid().ToString("N"))
$null = New-Item -ItemType Directory -Path $tempDir
$readerPath = Join-Path $tempDir "review_po_pdfs.py"

try {
    [System.IO.File]::WriteAllText($readerPath, $reader, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "ERP PO Review - manual bridge pilot" -ForegroundColor Cyan
    Write-Host "Reads at most 3 PDFs from Processing. Writes reports only; no ERP list updates."
    Write-Host "Keep OneDrive running. Online-only PDFs may need time to download."
    & $PythonPath $readerPath --staging $StagingPath --project $ProjectNumber
    if ($LASTEXITCODE -ne 0) {
        throw "Review incomplete (exit $LASTEXITCODE). See findings above and any reports created."
    }
    Write-Host "Reports saved locally. Check PO Review Results in SharePoint to confirm upload." -ForegroundColor Green
}
finally {
    if (Test-Path -LiteralPath $readerPath) {
        Remove-Item -LiteralPath $readerPath -ErrorAction Stop
    }
    Remove-Item -LiteralPath $tempDir -ErrorAction Stop
}
