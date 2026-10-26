"""Conservative, local-only PR XLSX and native-text invoice PDF extraction.

``extract(bytes, source_name, project, family)`` returns JSON-compatible data.
READY means every substantive PR row, or every required invoice total/date,
passed validation. Review results retain raw PR cells and field-level invoice
evidence, never complete PDF text (which can contain payment instructions).
Only the two sample-verified PR tables and issued Nessco/QPS layouts are
supported. No OCR, formula evaluation, shifted-column repair, or cloud access.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import PurePosixPath
import posixpath
import re
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

MAX_BYTES = 20 * 1024 * 1024
MAX_EXPANDED = 64 * 1024 * 1024
MAX_MEMBER = 8 * 1024 * 1024
MAX_MEMBERS = 512
MAX_CELLS = 100_000
MAX_ROWS = 10_000
MAX_COLUMNS = 64
MAX_SHEETS = 16
MAX_TEXT = 16_384
MAX_PAGES = 20
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NOTES = "PLEASE INCLUDE ADDITIONAL NOTES / DELIVERY TIME REQUIREMENTS"
LAYOUT8 = ("ITEM", "QTY", "UOM", "SYSTEM", "SUB-CODE", "PART NUMBER",
           "ITEM DESCRIPTION", NOTES)
LAYOUT9 = ("ITEM", "QUANTITY", "UOM", "SYSTEM", "MANUFACTURER",
           "MODEL NUMBER", "VENDOR PART NUMBER", "ITEM DESCRIPTION", NOTES)
LINE_FIELDS = ("qty", "uom", "system", "manufacturer", "model",
               "vendorPartNumber", "description", "notes")
PROJECT = r"\d{6}(?:[A-Za-z]+)?"


def _norm(value):
    return " ".join(value.upper().split()).rstrip(":").strip()


def _result(outcome, message, header=None, lines=None, evidence=None):
    return {"outcome": outcome, "message": message, "header": header or {},
            "lines": lines or [], "evidence": evidence or {}}


def _decimal(value):
    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)", value.strip()):
        raise ValueError("Not a plain numeric value")
    number = Decimal(value)
    if not number.is_finite() or abs(number) > Decimal("1e15"):
        raise ValueError("Number exceeds bounds")
    return number


def _iso_date(value):
    value = re.sub(r"\bSept\b", "Sep", value.strip(), flags=re.I)
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%B-%Y", "%d %b %Y",
                "%d %B %Y", "%B %d, %Y", "%b %d, %Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def _xml(data):
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("DTD/entity XML is not supported")
    return ET.fromstring(data)


def _column(ref):
    match = re.fullmatch(r"([A-Z]{1,3})([1-9]\d*)", ref)
    if not match:
        raise ValueError("Invalid cell reference")
    col = 0
    for char in match[1]:
        col = col * 26 + ord(char) - 64
    row = int(match[2])
    if col > MAX_COLUMNS or row > MAX_ROWS:
        raise ValueError("Cell bounds exceeded")
    return row, col


def _workbook(content):
    """Read bounded OOXML; never extract files or follow external links."""
    with ZipFile(BytesIO(content)) as archive:
        members = archive.infolist()
        names = [m.filename for m in members]
        if (len(members) > MAX_MEMBERS or len(names) != len(set(names)) or
                sum(m.file_size for m in members) > MAX_EXPANDED or
                any(m.file_size > MAX_MEMBER or m.flag_bits & 1 for m in members)):
            raise ValueError("ZIP duplicate, encrypted member, or expanded size bound")
        if any(n.startswith("/") or "\\" in n or ".." in n.split("/") for n in names):
            raise ValueError("Unsafe ZIP member path")

        def read(name):
            with archive.open(name) as handle:
                data = handle.read(MAX_MEMBER + 1)
            if len(data) > MAX_MEMBER:
                raise ValueError("Expanded member size bound")
            return _xml(data)

        book = read("xl/workbook.xml")
        epoch1904 = book.find("s:workbookPr", NS)
        epoch1904 = (epoch1904 is not None and
                     epoch1904.get("date1904") in ("1", "true"))
        rels = {}
        for rel in read("xl/_rels/workbook.xml.rels"):
            if not rel.get("Type", "").endswith("/worksheet"):
                continue
            if rel.get("Id") in rels:
                raise ValueError("Duplicate workbook relationship")
            target = rel.get("Target", "")
            if rel.get("TargetMode") == "External":
                continue
            path = posixpath.normpath(posixpath.join("xl", target))
            if target.startswith("/xl/"):
                path = target.lstrip("/")
            if not path.startswith("xl/") or ".." in target.split("/"):
                raise ValueError("Unsafe worksheet relationship")
            rels[rel.get("Id")] = path
        strings = []
        if "xl/sharedStrings.xml" in names:
            for si in read("xl/sharedStrings.xml"):
                text = "".join(t.text or "" for t in si.findall(".//s:t", NS))
                if len(strings) >= MAX_CELLS or len(text) > MAX_TEXT:
                    raise ValueError("Shared string bounds exceeded")
                strings.append(text)
        sheets = book.findall("s:sheets/s:sheet", NS)
        if len(sheets) > MAX_SHEETS:
            raise ValueError("Sheet bounds exceeded")
        output, count, seen_paths = [], 0, set()
        for sheet in sheets:
            path = rels.get(sheet.get(f"{{{REL_NS}}}id"))
            if not path or not path.startswith("xl/worksheets/") or path in seen_paths:
                raise ValueError("Missing, duplicate or unsupported worksheet relationship")
            seen_paths.add(path)
            root = read(path)
            rows, formulas, seen_rows = {}, set(), set()
            for row in root.findall("s:sheetData/s:row", NS):
                number = int(row.get("r", "0"))
                if not 1 <= number <= MAX_ROWS or number in seen_rows:
                    raise ValueError("Duplicate or out-of-bounds row")
                seen_rows.add(number)
                cells = {}
                for cell in row.findall("s:c", NS):
                    count += 1
                    r, col = _column(cell.get("r", ""))
                    if count > MAX_CELLS or r != number or col in cells:
                        raise ValueError("Duplicate cell or cell bounds exceeded")
                    value = cell.find("s:v", NS)
                    text = value.text or "" if value is not None else ""
                    kind = cell.get("t")
                    if kind == "s":
                        if not text.isdigit() or int(text) >= len(strings):
                            raise ValueError("Invalid shared string index")
                        text = strings[int(text)]
                    elif kind == "inlineStr":
                        text = "".join(t.text or "" for t in cell.findall("s:is//s:t", NS))
                    elif kind in ("e", "b"):
                        formulas.add((r, col))
                    elif kind not in (None, "n", "str", "d"):
                        raise ValueError("Unsupported cell type")
                    if len(text) > MAX_TEXT:
                        raise ValueError("Cell text bounds exceeded")
                    if cell.find("s:f", NS) is not None:
                        formulas.add((r, col))
                    cells[col] = text
                rows[number] = cells
            output.append((sheet.get("name", ""), rows, formulas))
        return output, epoch1904


def _pr(content, source_name, project):
    sheets, epoch1904 = _workbook(content)
    issues, candidates = [], []
    for name, rows, formulas in sheets:
        for row_number, cells in rows.items():
            if _norm(cells.get(1, "")) == "ITEM" and any(
                    _norm(v) in ("QTY", "QUANTITY") for v in cells.values()):
                candidates.append((name, rows, formulas, row_number, cells))
    if len(candidates) != 1:
        return _result("NEEDS_REVIEW", "Expected one unambiguous PR table",
                       evidence={"tableCount": len(candidates)})
    name, rows, formulas, start, labels = candidates[0]
    last_label = max((c for c, v in labels.items() if v.strip()), default=0)
    normalized = tuple(_norm(labels.get(i, "")) for i in range(1, last_label + 1))
    # NOTES is also accepted as the explicit short label, not a positional guess.
    normalized = tuple(NOTES if v == "NOTES" else v for v in normalized)
    if normalized not in (LAYOUT8, LAYOUT9):
        return _result("UNSUPPORTED", "Unverified PR column labels",
                       evidence={"sheet": name, "labels": list(normalized)})
    width = len(normalized)
    header = {}
    matches = re.findall(r"(?<![A-Za-z0-9])PR[\s_-]*(" + PROJECT +
                         r"\s*-\s*\d+)(?!\d)", source_name, re.I)
    if len(matches) == 1:
        header["requisitionNumber"] = re.sub(r"\s+", "", matches[0])
        tail = source_name[re.search(r"(?<![A-Za-z0-9])PR[\s_-]*" + re.escape(matches[0]),
                                    source_name, re.I).end():]
        if re.match(r"\s*(?:&|and|/|\+)\s*(?:PR\s*)?\d+", tail, re.I):
            issues.append("Ambiguous multi-PR filename")
    else:
        issues.append("Missing or ambiguous requisition number in filename")
    fields = {
        "SI PROJECT NO. AND NAME": "project",
        "PR DESCRIPTION": "description",
        "RECOMMENDED SUPPLIER 1": "supplier1",
        "RECOMMENDED SUPPLIER 2": "supplier2",
        "PURCHASE REQUESTER": "requester",
        "PROJECT BUDGET APPROVER": "approver",
        "REQUIRED DELIVERY DATE": "requestedDeliveryDate",
    }
    raw_header = {}
    for r, cells in sorted(rows.items()):
        if r >= start:
            break
        for col, label in sorted(cells.items()):
            key = fields.get(_norm(label))
            if not key:
                continue
            # The next nonempty cell must be a value, not the adjacent header.
            right = [(c, v) for c, v in sorted(cells.items()) if c > col and v.strip()]
            c, value = right[0] if right else (col, "")
            if _norm(value) in fields:
                value = ""
            if key in raw_header:
                issues.append(f"Duplicate header label: {key}")
            raw_header[key] = value
            if (r, c) in formulas:
                issues.append(f"Formula/error header: {key}")
            if key == "project":
                continue
            if key == "requestedDeliveryDate":
                parsed = _iso_date(value)
                if not parsed and re.fullmatch(r"\d+(?:\.0+)?", value):
                    serial = int(Decimal(value))
                    if 1 <= serial <= 100000 and (epoch1904 or serial != 60):
                        base = date(1904, 1, 1) if epoch1904 else date(1899, 12, 31)
                        parsed = (base + timedelta(days=serial - (
                            1 if not epoch1904 and serial > 60 else 0))).isoformat()
                if parsed:
                    header[key] = parsed
                elif value.strip():
                    issues.append("Invalid requested delivery date")
            else:
                header[key] = value
    project_values = re.findall(r"(?<![A-Za-z0-9])" + PROJECT +
                                r"(?![A-Za-z0-9])", raw_header.get("project", ""))
    if (not re.fullmatch(PROJECT, project, re.I) or len(project_values) != 1 or
            project_values[0].upper() != project.upper()):
        issues.append("Workbook project missing, ambiguous or mismatched (suffix significant)")
    if matches and matches[0].split("-")[0].strip().upper() != project.upper():
        issues.append("Filename project does not match expected project")
    lines, seen_items, stopped = [], set(), False
    mapping = ({2: "qty", 3: "uom", 4: "system", 6: "vendorPartNumber",
                7: "description", 8: "notes"} if width == 8 else
               dict(zip(range(2, 10), LINE_FIELDS)))
    for r, cells in sorted(rows.items()):
        if r <= start:
            continue
        values = [v for v in cells.values() if v.strip()]
        marker = [v for v in values if re.fullmatch(
            r"\**\s*(?:INSERT ADDITIONAL ROWS ABOVE THIS LINE|ADDITIONAL (?:ROWS|ITEMS))\s*\**",
            _norm(v))]
        if marker:
            stopped = True
            if len(values) != 1:
                issues.append(f"Substantive cells beside stop marker at row {r}")
            break
        if not values and not any(rr == r for rr, _ in formulas):
            continue
        line = {"itemNumber": cells.get(1, ""), "sourceRow": r,
                **{key: "" for key in LINE_FIELDS},
                "rawFields": {str(c): v for c, v in sorted(cells.items()) if v}}
        for col, key in mapping.items():
            line[key] = cells.get(col, "")
        # Sub-Code is not a manufacturer or a model; preserve it without guessing.
        if width == 8:
            line["subCode"] = cells.get(5, "")
        row_issues = []
        try:
            qty = _decimal(line["qty"])
            if qty <= 0:
                raise ValueError("Quantity must be positive")
            numeric = int(qty) if qty == qty.to_integral_value() else float(qty)
            if numeric <= 0:
                raise ValueError("Quantity cannot be represented as a positive JSON number")
            line["qty"] = numeric
        except (ValueError, InvalidOperation):
            row_issues.append("invalid positive quantity")
        item = line["itemNumber"].strip()
        if not re.fullmatch(r"\d+", item) or int(item) < 1 or int(item) in seen_items:
            row_issues.append("invalid or duplicate item number")
        else:
            seen_items.add(int(item))
            if item != str(int(item)):
                row_issues.append("noncanonical item number requires identity review")
            line["itemNumber"] = item
        if not line["description"].strip() or not line["uom"].strip():
            row_issues.append("missing description or UoM; no column shifting attempted")
        if any(len(str(line[key])) > 255 for key in
               ("itemNumber", "uom", "system", "manufacturer", "model", "vendorPartNumber")):
            row_issues.append("destination text field exceeds 255 characters")
        if any(c > width and v.strip() for c, v in cells.items()):
            row_issues.append("unexpected cells beyond verified columns")
        if any(rr == r for rr, _ in formulas):
            row_issues.append("formula or error cell")
        if row_issues:
            line["issues"] = row_issues
            issues.append(f"Ambiguous/invalid substantive row {r}")
        lines.append(line)
    if not stopped:
        issues.append("Missing explicit insert/additional stop marker")
    if not lines:
        issues.append("No substantive PR lines")
    if len(lines) > 200:
        issues.append("Document exceeds the 200-line import limit")
    if any(len(value) > 255 for key, value in header.items() if key != "requestedDeliveryDate"):
        issues.append("Destination header field exceeds 255 characters")
    return _result("NEEDS_REVIEW" if issues else "READY",
                   "; ".join(issues) if issues else "Verified PR table and all substantive rows",
                   header, lines, {"sheet": name, "rawHeader": raw_header})


def _pdf_rows(page):
    words = page.get_text("words")
    if len(words) > 50_000:
        raise ValueError("PDF word bounds exceeded")
    rows = []
    for word in sorted(words, key=lambda w: (w[1], w[0])):
        if not rows or abs(rows[-1][0] - word[1]) > 3:
            rows.append((word[1], [word]))
        else:
            rows[-1][1].append(word)
    return [(y, sorted(words, key=lambda w: w[0])) for y, words in rows]


def _anchors(rows, label, below=False):
    """Values spatially tied to exact labels, never global amount/currency scans."""
    tokens = label.upper().split()
    found = []
    for index, (y, words) in enumerate(rows):
        texts = [w[4].upper() for w in words]
        for offset in range(len(texts) - len(tokens) + 1):
            if texts[offset:offset + len(tokens)] != tokens:
                continue
            last = offset + len(tokens)
            if label == "Date" and offset and texts[offset - 1] == "DUE":
                continue
            if label == "Invoice Number" and last < len(words) and texts[last] == "ON":
                continue
            if below == "either" and last < len(words):
                value = " ".join(w[4] for w in words[last:])
            elif below:
                left = words[offset][0] - 30
                right = words[last][0] - 4 if last < len(words) else words[-1][2] + 115
                if index + 1 < len(rows) and rows[index + 1][0] - y < 35:
                    value = " ".join(w[4] for w in rows[index + 1][1]
                                     if left <= w[0] < right)
                else:
                    value = ""
            else:
                right = float("inf")
                if label == "PO NO." and index:
                    # PO data sits under OTHER INFO, before PAYMENT TERMS.
                    right = next((w[0] for w in rows[index - 1][1]
                                  if w[4] == "PAYMENT"), right)
                value = " ".join(w[4] for w in words[last:] if w[0] < right)
                if label in ("SUB-TOTAL", "TOTAL VAT", "INVOICE TOTAL"):
                    nearby = [w for yy, ww in rows if 0 < abs(yy - y) <= 6
                              for w in ww if w[0] > words[last - 1][2] + 3]
                    if nearby:
                        value = " ".join([value] + [w[4] for w in nearby]).strip()
            if value:
                found.append(value.strip())
    return found


MONEY = r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}"


def _invoice(content, source_name, project):
    import pymupdf

    with pymupdf.open(stream=content, filetype="pdf") as document:
        if document.needs_pass or len(document) > MAX_PAGES:
            raise ValueError("Encrypted PDF or page bounds exceeded")
        pages = [_pdf_rows(page) for page in document]
    text_rows = [" ".join(w[4] for w in words) for rows in pages for _, words in rows]
    # Classification uses only text; evidence returned below is strictly allowlisted.
    text = "\n".join(text_rows)
    if re.search(r"\b(?:draft|pro[\s-]?forma|transaction advice|remittance advice)\b",
                 source_name, re.I) or re.search(
                     r"(?im)^(?:DRAFT|PRO[\s-]?FORMA INVOICE|TRANSACTION ADVICE)\b", text):
        return _result("UNSUPPORTED", "Draft or payment/support document, not an issued invoice")
    nessco = ("Nessco" in text and
              any(_anchors(rows, "Invoice #", True) for rows in pages))
    qps = ("QPS Evaluation Services Inc." in text and "Deposit Invoice" in text)
    if not nessco and not qps:
        return _result("UNSUPPORTED", "Unverified issued invoice layout (native text required)")
    header, evidence, issues = {}, {}, []

    def values(label, below=False):
        return [v for rows in pages for v in _anchors(rows, label, below)]

    def assign(key, candidates, parser=lambda v: v):
        parsed = []
        safe = []
        for raw in candidates:
            if re.search(r"\b(?:IBAN|SWIFT|BIC|BANK|ACCOUNT|ROUTING|SORT CODE)\b|"
                         r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]){10,}\b", raw, re.I):
                issues.append(f"Unsafe/non-field content near {key}")
                continue
            safe.append(raw)
            value = parser(raw)
            if value is not None:
                parsed.append(value)
            else:
                issues.append(f"Invalid {key}")
        # Keep only label-associated evidence; no full-page or banking text.
        evidence[key] = safe
        unique = set(parsed)
        if len(unique) == 1:
            header[key] = parsed[0]
        elif len(unique) > 1:
            issues.append(f"Conflicting {key}")

    assign("invoiceNumber", values("Invoice #" if nessco else "Invoice Number", "either"),
           lambda v: v if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9/-]{2,40}", v) else None)
    assign("invoiceDate", values("Date", "either"), _iso_date)
    assign("dueDate", values("DUE DATE", True), _iso_date)
    header["invoiceDirection"] = "CUSTOMER" if nessco else "SUPPLIER"
    if nessco:
        assign("partyReference", values("Bill To", True))
        po = values("PO NO.")
        assign("poNumber", po, lambda v: v if re.fullmatch(r"[A-Za-z0-9 /_.-]{3,80}", v) else None)
        currencies = []
        for key, label in (("netAmount", "SUB-TOTAL"), ("taxAmount", "TOTAL VAT"),
                           ("grossAmount", "INVOICE TOTAL")):
            candidates = values(label)
            amounts = []
            safe_evidence = []
            for raw in candidates:
                # Tax labels include a parenthesized rate; it is not an amount.
                raw = re.sub(r"^\([^)]*\)\s*", "", raw)
                declared = re.match(r"^-\s*(USD|GBP|EUR|CAD)\s+", raw)
                if declared:
                    currencies.append(declared[1])
                    raw = raw[declared.end():]
                match = re.fullmatch(r"(?:(USD|GBP|EUR|CAD)\s+)?(" +
                                     MONEY + r")(?:\s+(USD|GBP|EUR|CAD))?", raw)
                if match:
                    amount = match[2].replace(",", "")
                    try:
                        _decimal(amount)
                    except (ValueError, InvalidOperation):
                        issues.append(f"Out-of-bounds {key}")
                        continue
                    amounts.append(amount)
                    currencies.extend(c for c in (match[1], match[3]) if c)
                    safe_evidence.append(raw)
                else:
                    issues.append(f"Unreliable {key}")
            assign(key, amounts)
            evidence[key] = safe_evidence
        assign("currency", currencies)
        projects = values("PROJECT NUMBER", True)
        if projects and (set(projects) != {project}):
            issues.append("Invoice project mismatch")
        expected = re.fullmatch(r"Invoice\s+(\d+)\.pdf", source_name, re.I)
        if expected and header.get("invoiceNumber") != expected[1]:
            issues.append("Invoice filename/printed number mismatch")
    else:
        header["partyReference"] = "QPS Evaluation Services Inc."
        # The sample explicitly prints USD Amount and TOTAL, but leaves HST
        # blank. Neither net nor zero tax can be inferred from its deposit line.
        if any(re.search(r"\bUSD Amount\b", row, re.I) for row in text_rows):
            header["currency"] = "USD"
            evidence["currency"] = ["USD Amount"]
        totals = values("TOTAL:")
        assign("grossAmount", totals, lambda v: v.replace(",", "") if re.fullmatch(MONEY, v) else None)
    required = ("invoiceNumber", "invoiceDate", "dueDate", "currency",
                "netAmount", "taxAmount", "grossAmount", "partyReference")
    missing = [key for key in required if key not in header]
    if missing:
        issues.append("Missing explicit reliable fields: " + ", ".join(missing))
    if any(isinstance(value, str) and len(value) > 255 for value in header.values()):
        issues.append("Destination invoice field exceeds 255 characters")
    if ("invoiceDate" in header and "dueDate" in header and
            header["dueDate"] < header["invoiceDate"]):
        issues.append("Due date precedes invoice date")
    if all(key in header for key in ("netAmount", "taxAmount", "grossAmount")):
        net, tax, gross = (Decimal(header[key]) for key in
                           ("netAmount", "taxAmount", "grossAmount"))
        if net < 0 or tax < 0 or gross <= 0 or net + tax != gross:
            issues.append("Invoice totals fail arithmetic validation")
    return _result("NEEDS_REVIEW" if issues else "READY",
                   "; ".join(dict.fromkeys(issues)) if issues else
                   "Verified native-text issued invoice and explicit reconciled totals",
                   header, evidence=evidence)


def extract(content: bytes, source_name: str, project: str, family: str) -> dict:
    """Extract supported local documents without performing I/O or guessing.

    Monetary amounts are decimal strings; PR quantities are positive JSON
    numbers when valid. Invalid raw quantities remain strings on review rows.
    ``family`` accepts PR/requisition/purchase requisition or invoice.
    Caller must gate publication on outcome, not on the presence of lines.
    """
    if not isinstance(content, bytes) or not 0 < len(content) <= MAX_BYTES:
        return _result("NEEDS_REVIEW", "Empty, non-bytes or oversized input")
    if not all(isinstance(v, str) for v in (source_name, project, family)):
        return _result("NEEDS_REVIEW", "Source name, project and family must be strings")
    name = PurePosixPath(source_name.replace("\\", "/")).name
    kind = re.sub(r"[\s_-]", "", family).lower()
    try:
        if kind in ("pr", "requisition", "purchaserequisition") and name.lower().endswith(".xlsx"):
            return _pr(content, name, project)
        if kind == "invoice" and name.lower().endswith(".pdf"):
            return _invoice(content, name, project)
        return _result("UNSUPPORTED", "Unsupported document family or extension")
    except (BadZipFile, ET.ParseError, KeyError, ValueError, InvalidOperation,
            OverflowError, RuntimeError, OSError, NotImplementedError):
        return _result("NEEDS_REVIEW", "Malformed document, unsafe package or extraction bounds exceeded")
