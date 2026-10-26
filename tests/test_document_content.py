"""Synthetic fixtures contain invented values only; private samples stay local.

Run: python -m unittest discover -s tests -p test_document_content.py -v
The optional private-sample tests print aggregate coverage counts, not contents.
"""

from collections import Counter
from io import BytesIO
import json
from pathlib import Path
import re
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

import pymupdf

import document_content as parser


ROOT = Path(__file__).resolve().parents[1]
NS = parser.NS["s"]
REL = parser.REL_NS
FILENAME = "PR 123456-007 Example.xlsx"


def workbook(width=9, line_rows=None, project="123456 Example",
             labels=None, marker=True, extra_sheet=False, shared=False):
    labels = labels or list(parser.LAYOUT9 if width == 9 else parser.LAYOUT8)
    rows = {
        1: {1: "SI PROJECT NO. and NAME:", 4: project,
            width - 1: "RECOMMENDED SUPPLIER 1 :", width: "Example Supplier"},
        2: {1: "PR DESCRIPTION:", 4: "Example equipment",
            width - 1: "RECOMMENDED SUPPLIER 2 :", width: "Other Supplier"},
        3: {width - 1: "PURCHASE REQUESTER:", width: "Example Requester"},
        4: {width - 1: "PROJECT BUDGET APPROVER:", width: "Example Approver"},
        5: {width - 1: "REQUIRED DELIVERY DATE:", width: "2026-10-01"},
        12: dict(enumerate(labels, 1)),
    }
    default = (["1", "2.5", "EA", "Test System", "Example Maker", "Model-X",
                "Part-X", "Example description", "Raw note"] if width == 9 else
               ["1", "2.5", "EA", "Test System", "14.12", "Part-X",
                "Example description", "Raw note"])
    for number, values in (line_rows if line_rows is not None else [(13, default)]):
        rows[number] = dict(enumerate(values, 1)) if isinstance(values, list) else values
    if marker:
        rows[max(rows) + 3] = {1: "**INSERT ADDITIONAL ROWS ABOVE THIS LINE**"}
        rows[max(rows) + 1] = {1: "Footer, not a line", 6: "Private footer"}
    sheet = ET.Element(f"{{{NS}}}worksheet")
    data = ET.SubElement(sheet, f"{{{NS}}}sheetData")
    strings = []
    for number, cells in sorted(rows.items()):
        row = ET.SubElement(data, f"{{{NS}}}row", r=str(number))
        for column, value in sorted(cells.items()):
            letters, n = "", column
            while n:
                n, digit = divmod(n - 1, 26)
                letters = chr(65 + digit) + letters
            cell = ET.SubElement(row, f"{{{NS}}}c", r=f"{letters}{number}",
                                 t="s" if shared else "inlineStr")
            if shared:
                strings.append(value)
                ET.SubElement(cell, f"{{{NS}}}v").text = str(len(strings) - 1)
            else:
                ET.SubElement(ET.SubElement(cell, f"{{{NS}}}is"),
                              f"{{{NS}}}t").text = value
    book = ET.Element(f"{{{NS}}}workbook")
    sheets = ET.SubElement(book, f"{{{NS}}}sheets")
    ET.SubElement(sheets, f"{{{NS}}}sheet", name="PR", sheetId="1",
                  attrib={f"{{{REL}}}id": "rId1"})
    if extra_sheet:
        ET.SubElement(sheets, f"{{{NS}}}sheet", name="Other PR", sheetId="2",
                      attrib={f"{{{REL}}}id": "rId2"})
    rels = ET.Element("Relationships")
    ET.SubElement(rels, "Relationship", Id="rId1", Type=REL + "/worksheet",
                  Target="worksheets/sheet1.xml")
    if extra_sheet:
        ET.SubElement(rels, "Relationship", Id="rId2", Type=REL + "/worksheet",
                      Target="worksheets/sheet2.xml")
    contents = {"xl/workbook.xml": ET.tostring(book),
                "xl/_rels/workbook.xml.rels": ET.tostring(rels),
                "xl/worksheets/sheet1.xml": ET.tostring(sheet)}
    if extra_sheet:
        contents["xl/worksheets/sheet2.xml"] = ET.tostring(sheet)
    if shared:
        sst = ET.Element(f"{{{NS}}}sst")
        for value in strings:
            ET.SubElement(ET.SubElement(sst, f"{{{NS}}}si"),
                          f"{{{NS}}}t").text = value
        contents["xl/sharedStrings.xml"] = ET.tostring(sst)
    return zip_contents(contents)


def zip_contents(contents):
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for name, content in contents.items():
            archive.writestr(name, content)
    return output.getvalue()


def mutate(content, path, operation):
    with ZipFile(BytesIO(content)) as archive:
        contents = {n: archive.read(n) for n in archive.namelist()}
    contents[path] = operation(contents[path])
    return zip_contents(contents)


SHEET = "xl/worksheets/sheet1.xml"


def invoice(number="900001", net="100.00", tax="20.00", gross="120.00",
            currency="USD", due="15-Nov-2026", duplicate=None, shifted=False,
            banking=False, direction="customer"):
    document = pymupdf.open()

    def page(identifier):
        p = document.new_page()

        def text(x, y, value):
            p.insert_text((x, y), value, fontsize=10)

        if direction == "supplier":
            for x, y, value in [(40, 50, "QPS Evaluation Services Inc."),
                                (350, 90, "Deposit Invoice"),
                                (450, 130, "Date"), (430, 145, "October 1, 2026"),
                                (450, 180, "Invoice Number"),
                                (450, 195, identifier), (400, 250, "USD Amount"),
                                (400, 400, "TOTAL:"), (510, 400, "120.00")]:
                text(x, y, value)
            return
        for x, y, value in [(40, 45, "Nessco Example"), (450, 45, "Invoice"),
                            (400, 75, "Invoice #"), (490, 75, identifier),
                            (400, 95, "Date"), (490, 95, "1-Oct-2026"),
                            (350, 140, "Bill To"), (350, 155, "Example Customer"),
                            (40, 205, "PROJECT NUMBER"),
                            (40, 220, "123456"), (260, 205, "OTHER INFO"),
                            (260, 220, "PO NO. TEST-PO-1"),
                            (400, 205, "PAYMENT TERMS"), (420, 220, "Net 45"),
                            (510, 205, "DUE DATE"), (500, 220, due),
                            (350, 500, "SUB-TOTAL"), (470, 500, f"{currency} {net}"),
                            (350, 520, "TOTAL VAT (20.0%)"),
                            (350, 540, "INVOICE TOTAL"),
                            (470, 536 if shifted else 540, f"{currency} {gross}")]:
            text(x, y, value)
        if tax is not None:
            text(470, 520, f"{currency} {tax}")
        if banking:
            text(40, 600, "BANK DETAILS USD GBP EUR IBAN SECRET-BANK-EXAMPLE")
            text(40, 620, "Account Number 999988887777 Routing 123123123")

    page(number)
    if duplicate:
        page(duplicate)
    output = document.tobytes()
    document.close()
    return output


class RequisitionTests(unittest.TestCase):
    def extract(self, content=None, name=FILENAME, project="123456"):
        result = parser.extract(content or workbook(), name, project, "PR")
        json.dumps(result, allow_nan=False)
        return result

    def test_nine_column_verified_and_raw(self):
        result = self.extract()
        self.assertEqual(result["outcome"], "READY")
        self.assertEqual(result["header"], {
            "requisitionNumber": "123456-007", "description": "Example equipment",
            "supplier1": "Example Supplier", "supplier2": "Other Supplier",
            "requester": "Example Requester", "approver": "Example Approver",
            "requestedDeliveryDate": "2026-10-01"})
        self.assertEqual(len(result["lines"]), 1)
        line = result["lines"][0]
        self.assertEqual(line["sourceRow"], 13)
        self.assertEqual(line["qty"], 2.5)
        self.assertEqual(line["manufacturer"], "Example Maker")
        self.assertEqual(line["model"], "Model-X")
        self.assertEqual(line["vendorPartNumber"], "Part-X")
        self.assertEqual(line["description"], "Example description")
        self.assertEqual(line["rawFields"]["2"], "2.5")
        self.assertTrue(set(parser.LINE_FIELDS) <= line.keys())

    def test_eight_column_subcode_is_not_manufacturer(self):
        result = self.extract(workbook(width=8))
        self.assertEqual(result["outcome"], "READY")
        line = result["lines"][0]
        self.assertEqual(line["subCode"], "14.12")
        self.assertEqual(line["manufacturer"], "")
        self.assertEqual(line["model"], "")
        self.assertEqual(line["vendorPartNumber"], "Part-X")

    def test_noncanonical_item_identities_and_oversized_fields_are_held(self):
        for item, system in (("01", ""), ("1", "X" * 256)):
            with self.subTest(item=item, system_length=len(system)):
                row = [item, "1", "EA", system, "", "", "PN", "Description", ""]
                result = self.extract(workbook(line_rows=[(13, row)]))
                self.assertEqual(result["outcome"], "NEEDS_REVIEW")
                self.assertEqual(result["lines"][0]["rawFields"]["1"], item)
        row = [" 1 ", "1", "EA", "", "", "", "PN", "Description", ""]
        result = self.extract(workbook(line_rows=[(13, row)]))
        self.assertEqual(result["outcome"], "READY")
        self.assertEqual(result["lines"][0]["itemNumber"], "1")
        self.assertEqual(result["lines"][0]["rawFields"]["1"], " 1 ")

    def test_shared_strings_and_dynamic_row(self):
        row = ["1", "3", "EA", "System", "", "", "PN", "Description", ""]
        result = self.extract(workbook(line_rows=[(49, row)], shared=True))
        self.assertEqual(result["outcome"], "READY")
        self.assertEqual(result["lines"][0]["sourceRow"], 49)
        self.assertEqual(result["lines"][0]["qty"], 3)

    def test_shifted_description_is_not_guessed(self):
        row = ["1", "3", "EA", "System", "Maker", "Model", "Description in G", "", ""]
        result = self.extract(workbook(line_rows=[(13, row)]))
        self.assertEqual(result["outcome"], "NEEDS_REVIEW")
        self.assertEqual(result["lines"][0]["description"], "")
        self.assertEqual(result["lines"][0]["vendorPartNumber"], "Description in G")

    def test_all_invalid_substantive_rows_are_retained(self):
        for quantity in ("0", "-1", "NaN", "Infinity", "2 each", "1,000", "", "1e3",
                         "0." + "0" * 400 + "1"):
            with self.subTest(quantity=quantity):
                row = ["1", quantity, "EA", "", "", "", "PN", "Description", ""]
                result = self.extract(workbook(line_rows=[(13, row)]))
                self.assertEqual(result["outcome"], "NEEDS_REVIEW")
                self.assertEqual(len(result["lines"]), 1)

    def test_partial_row_and_duplicate_item_are_not_dropped(self):
        rows = [(13, ["1", "1", "EA", "", "", "", "", "Description"]),
                (15, ["1", "1", "EA", "", "", "", "", "Description"]),
                (17, {8: "Orphan description"})]
        result = self.extract(workbook(line_rows=rows))
        self.assertEqual(result["outcome"], "NEEDS_REVIEW")
        self.assertEqual(len(result["lines"]), 3)

    def test_project_mismatch_and_suffix_preservation(self):
        for actual, expected in (("654321 Example", "123456"),
                                 ("123456A Example", "123456"),
                                 ("123456 Example", "123456A"),
                                 ("123456 654321 Example", "123456")):
            with self.subTest(actual=actual, expected=expected):
                self.assertEqual(self.extract(workbook(project=actual), project=expected)
                                 ["outcome"], "NEEDS_REVIEW")
        result = self.extract(workbook(project="123456A Example"),
                              name="PR 123456A-007 Example.xlsx", project="123456A")
        self.assertEqual(result["outcome"], "READY")
        self.assertEqual(result["header"]["requisitionNumber"], "123456A-007")

    def test_multi_pr_and_absent_identity(self):
        for name in ("PR 123456-007 & 008.xlsx", "PR 123456-007 and 008.xlsx",
                     "PR 123456-007 PR 123456-008.xlsx", "Request.xlsx"):
            with self.subTest(name=name):
                self.assertEqual(self.extract(name=name)["outcome"], "NEEDS_REVIEW")

    def test_multiple_tables_missing_stop_and_unknown_layout(self):
        self.assertEqual(self.extract(workbook(extra_sheet=True))["outcome"], "NEEDS_REVIEW")
        self.assertEqual(self.extract(workbook(marker=False))["outcome"], "NEEDS_REVIEW")
        labels = list(parser.LAYOUT9)
        labels[7] = "DESCRIPTION OF GOODS/SERVICES"
        self.assertEqual(self.extract(workbook(labels=labels))["outcome"], "UNSUPPORTED")

    def test_excel_dates_and_invalid_dates(self):
        for raw, expected in (("1", "1900-01-01"), ("61", "1900-03-01"),
                              ("2026-02-30", None), ("60", None)):
            content = mutate(workbook(), SHEET, lambda b: b.replace(
                b"2026-10-01", raw.encode()))
            result = self.extract(content)
            self.assertEqual(result["header"].get("requestedDeliveryDate"), expected)
            if expected is None:
                self.assertEqual(result["outcome"], "NEEDS_REVIEW")

    def test_formula_and_duplicate_cell(self):
        for insertion in (b'<f>1+1</f>', b''):
            def change(data):
                root = ET.fromstring(data)
                row = root.find(".//s:row[@r='13']", parser.NS)
                cell = row.find("s:c", parser.NS)
                if insertion:
                    ET.SubElement(cell, f"{{{NS}}}f").text = "1+1"
                else:
                    row.append(ET.fromstring(ET.tostring(cell)))
                return ET.tostring(root)
            self.assertEqual(self.extract(mutate(workbook(), SHEET, change))["outcome"],
                             "NEEDS_REVIEW")

    def test_zip_xml_and_cell_bounds(self):
        changes = [
            lambda b: b.replace(b'A13', b'CM13'),
            lambda b: b.replace(b'A13', b'A10001'),
            lambda b: b.replace(b'A13', b'A12'),
            lambda b: b'<!DOCTYPE x [<!ENTITY x "bad">]>' + b,
        ]
        for change in changes:
            with self.subTest(change=change):
                self.assertEqual(self.extract(mutate(workbook(), SHEET, change))
                                 ["outcome"], "NEEDS_REVIEW")
        for bound in ("MAX_MEMBER", "MAX_EXPANDED", "MAX_MEMBERS", "MAX_CELLS",
                      "MAX_SHEETS", "MAX_TEXT"):
            with self.subTest(bound=bound), patch.object(parser, bound, 0 if bound == "MAX_SHEETS" else 1):
                self.assertEqual(self.extract()["outcome"], "NEEDS_REVIEW")

    def test_external_relationship_and_traversal(self):
        path = "xl/_rels/workbook.xml.rels"
        for replacement in (b'TargetMode="External" Target="https://example.invalid/x"',
                            b'Target="../outside.xml"'):
            data = mutate(workbook(), path, lambda b: b.replace(
                b'Target="worksheets/sheet1.xml"', replacement))
            self.assertEqual(self.extract(data)["outcome"], "NEEDS_REVIEW")
        content = mutate(workbook(), SHEET, lambda b: b)
        with ZipFile(BytesIO(content)) as archive:
            parts = {n: archive.read(n) for n in archive.namelist()}
        parts["../outside.xml"] = b"<x/>"
        self.assertEqual(self.extract(zip_contents(parts))["outcome"], "NEEDS_REVIEW")

    def test_duplicate_zip_member(self):
        output = BytesIO()
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with ZipFile(output, "w") as archive:
                archive.writestr("same", "a")
                archive.writestr("same", "b")
        self.assertEqual(self.extract(output.getvalue())["outcome"], "NEEDS_REVIEW")

    def test_blank_styled_cells_do_not_change_layout(self):
        def change(data):
            root = ET.fromstring(data)
            row = root.find(".//s:row[@r='12']", parser.NS)
            ET.SubElement(row, f"{{{NS}}}c", r="K12", s="1")
            return ET.tostring(root)
        self.assertEqual(self.extract(mutate(workbook(), SHEET, change))["outcome"], "READY")

    def test_shared_index_and_duplicate_header(self):
        content = mutate(workbook(shared=True), SHEET, lambda b: b.replace(
            b"<ns0:v>0</ns0:v>", b"<ns0:v>999999</ns0:v>", 1))
        self.assertEqual(self.extract(content)["outcome"], "NEEDS_REVIEW")
        content = mutate(workbook(), SHEET, lambda b: b.replace(
            b"PURCHASE REQUESTER:", b"PROJECT BUDGET APPROVER:"))
        self.assertEqual(self.extract(content)["outcome"], "NEEDS_REVIEW")

    def test_boolean_quantity_is_not_numeric_one(self):
        def change(data):
            root = ET.fromstring(data)
            cell = root.find(".//s:c[@r='B13']", parser.NS)
            cell.clear()
            cell.set("r", "B13")
            cell.set("t", "b")
            ET.SubElement(cell, f"{{{NS}}}v").text = "1"
            return ET.tostring(root)
        self.assertEqual(self.extract(mutate(workbook(), SHEET, change))["outcome"],
                         "NEEDS_REVIEW")

    def test_marker_does_not_hide_substantive_same_row(self):
        content = workbook(line_rows=[
            (13, ["1", "1", "EA", "", "", "", "", "Description"]),
            (14, ["**INSERT ADDITIONAL ROWS ABOVE THIS LINE**", "4"])])
        result = self.extract(content)
        self.assertEqual(result["outcome"], "NEEDS_REVIEW")
        self.assertEqual(len(result["lines"]), 1)


class InvoiceTests(unittest.TestCase):
    def extract(self, content=None, name="Invoice 900001.pdf"):
        result = parser.extract(content or invoice(), name, "123456", "invoice")
        json.dumps(result, allow_nan=False)
        return result

    def test_native_customer_invoice(self):
        result = self.extract()
        self.assertEqual(result["outcome"], "READY", result["message"])
        self.assertEqual(result["header"], {
            "invoiceNumber": "900001", "invoiceDate": "2026-10-01",
            "dueDate": "2026-11-15", "invoiceDirection": "CUSTOMER",
            "partyReference": "Example Customer", "poNumber": "TEST-PO-1",
            "netAmount": "100.00", "taxAmount": "20.00", "grossAmount": "120.00",
            "currency": "USD"})
        self.assertEqual(result["lines"], [])

    def test_small_total_baseline_offset(self):
        self.assertEqual(self.extract(invoice(shifted=True))["outcome"], "READY")

    def test_bank_details_do_not_affect_currency_or_escape(self):
        result = self.extract(invoice(banking=True))
        self.assertEqual(result["outcome"], "READY")
        encoded = json.dumps(result)
        for secret in ("SECRET-BANK", "999988887777", "123123123", "IBAN", "GBP", "EUR"):
            self.assertNotIn(secret, encoded)

    def test_banking_content_at_field_anchor_is_not_evidence(self):
        content = invoice(due="BANK SECRET-DETAILS")
        result = self.extract(content)
        self.assertEqual(result["outcome"], "NEEDS_REVIEW")
        self.assertNotIn("SECRET-DETAILS", json.dumps(result))
        self.assertNotIn("dueDate", result["header"])

    def test_conflicting_currency_and_date_values(self):
        for extra in ("EUR 120.00", "USD 121.00"):
            document = pymupdf.open(stream=invoice(), filetype="pdf")
            document[0].insert_text((470, 560), extra, fontsize=10)
            document[0].insert_text((350, 560), "INVOICE TOTAL", fontsize=10)
            content = document.tobytes()
            document.close()
            self.assertEqual(self.extract(content)["outcome"], "NEEDS_REVIEW")
        self.assertEqual(self.extract(invoice(due="1-Sep-2026"))["outcome"], "NEEDS_REVIEW")

    def test_project_mismatch(self):
        result = parser.extract(invoice(), "Invoice 900001.pdf", "654321", "invoice")
        self.assertEqual(result["outcome"], "NEEDS_REVIEW")

    def test_blank_tax_is_not_zero(self):
        result = self.extract(invoice(tax=None, gross="100.00"))
        self.assertEqual(result["outcome"], "NEEDS_REVIEW")
        self.assertNotIn("taxAmount", result["header"])
        self.assertIn("grossAmount", result["header"])

    def test_explicit_zero_tax_is_valid(self):
        self.assertEqual(self.extract(invoice(tax="0.00", gross="100.00"))
                         ["outcome"], "READY")

    def test_negative_and_oversized_totals_are_not_ready(self):
        for params in ({"net": "-100.00", "tax": "20.00", "gross": "-80.00"},
                       {"net": "100000000000000000000.00"},
                       {"net": "-100.00", "tax": "220.00", "gross": "120.00"}):
            self.assertEqual(self.extract(invoice(**params))["outcome"], "NEEDS_REVIEW")

    def test_conflicting_invoice_and_repeated_same_invoice(self):
        self.assertEqual(self.extract(invoice(duplicate="900002"))["outcome"],
                         "NEEDS_REVIEW")
        self.assertEqual(self.extract(invoice(duplicate="900001"))["outcome"], "READY")

    def test_arithmetic_invalid_currency_missing_due_and_filename_mismatch(self):
        for content, name in ((invoice(gross="119.99"), "Invoice 900001.pdf"),
                              (invoice(currency="$"), "Invoice 900001.pdf"),
                              (invoice(due="30-Feb-2026"), "Invoice 900001.pdf"),
                              (invoice(), "Invoice 900002.pdf")):
            with self.subTest(name=name):
                self.assertEqual(self.extract(content, name)["outcome"], "NEEDS_REVIEW")

    def test_draft_support_and_transaction_advice(self):
        for name in ("Draft Invoice.pdf", "Transaction Advice.pdf", "Remittance advice.pdf",
                     "Pro Forma Invoice.pdf"):
            self.assertEqual(self.extract(name=name)["outcome"], "UNSUPPORTED")
        document = pymupdf.open()
        page = document.new_page()
        page.insert_text((40, 40), "Transaction Advice\nPayment confirmation")
        data = document.tobytes()
        document.close()
        self.assertEqual(self.extract(data, "Advice.pdf")["outcome"], "UNSUPPORTED")

    def test_supplier_deposit_returns_only_explicit_fields(self):
        result = self.extract(invoice(direction="supplier"), "Deposit Invoice.pdf")
        self.assertEqual(result["outcome"], "NEEDS_REVIEW")
        self.assertEqual(result["header"]["invoiceDirection"], "SUPPLIER")
        self.assertEqual(result["header"]["currency"], "USD")
        self.assertEqual(result["header"]["grossAmount"], "120.00")
        self.assertNotIn("netAmount", result["header"])
        self.assertNotIn("taxAmount", result["header"])

    def test_scanned_empty_and_malformed_pdf(self):
        document = pymupdf.open()
        document.new_page()
        data = document.tobytes()
        document.close()
        self.assertEqual(self.extract(data)["outcome"], "UNSUPPORTED")
        self.assertEqual(self.extract(b"not a PDF")["outcome"], "NEEDS_REVIEW")
        with patch.object(parser, "MAX_PAGES", 0):
            self.assertEqual(self.extract()["outcome"], "NEEDS_REVIEW")


class ApiTests(unittest.TestCase):
    def test_input_and_extension_dispatch(self):
        for data in (b"", None, "text"):
            self.assertEqual(parser.extract(data, "a.pdf", "123456", "invoice")
                             ["outcome"], "NEEDS_REVIEW")
        for name, family in (("Draft.xlsx", "invoice"), ("x.docx", "PR"),
                             ("Invoice.pdf", "other")):
            self.assertEqual(parser.extract(b"x", name, "123456", family)
                             ["outcome"], "UNSUPPORTED")
        self.assertEqual(parser.extract(b"x", None, "123456", "PR")["outcome"],
                         "NEEDS_REVIEW")
        with patch.object(parser, "MAX_BYTES", 1):
            self.assertEqual(parser.extract(b"xx", "a.pdf", "123456", "invoice")
                             ["outcome"], "NEEDS_REVIEW")


class PrivateSampleTests(unittest.TestCase):
    def test_private_pr_archive_coverage(self):
        path = ROOT / "samples/requisitions/kaskida/Procurement (1).zip"
        if not path.exists():
            self.skipTest("Private PR archive not available")
        results = []
        with ZipFile(path) as archive:
            entries = [n for n in archive.namelist() if n.lower().endswith(".xlsx")
                       and "PR" in Path(n).name.upper()]
            self.assertEqual(len(entries), 211)
            projects = Counter(match[1] for name in entries
                               if (match := re.search(
                                   r"PR[\s_-]*(\d{6}[A-Za-z]?)\s*-\s*\d+", name, re.I)))
            expected_project = projects.most_common(1)[0][0]
            for name in entries:
                with self.subTest(entryIndex=len(results)):
                    result = parser.extract(archive.read(name), Path(name).name,
                                            expected_project, "PR")
                    json.dumps(result, allow_nan=False)
                    self.assertIn(result["outcome"], ("READY", "NEEDS_REVIEW", "UNSUPPORTED"))
                    if result["outcome"] == "READY":
                        self.assertTrue(result["lines"])
                        self.assertTrue(all(line["qty"] > 0 and line["description"]
                                            and not line.get("issues")
                                            for line in result["lines"]))
                    results.append(result)
        counts = Counter(r["outcome"] for r in results)
        self.assertEqual(counts, Counter(READY=68, NEEDS_REVIEW=114, UNSUPPORTED=29))
        self.assertEqual(sum(len(r["lines"]) for r in results), 1357)
        print("PRIVATE_PR_COVERAGE", json.dumps({
            "documents": len(results), "outcomes": dict(counts),
            "extractedLines": sum(len(r["lines"]) for r in results),
            "readyLines": sum(len(r["lines"]) for r in results if r["outcome"] == "READY")
        }, sort_keys=True))

    def test_private_issued_and_supporting_invoice_coverage(self):
        path = ROOT / "samples/requisitions/kaskida/Commercial.zip"
        if not path.exists():
            self.skipTest("Private commercial archive not available")
        results, support = [], Counter()
        with ZipFile(path) as archive:
            for name in archive.namelist():
                if not name.lower().endswith(".pdf"):
                    continue
                content = archive.read(name)
                expected_project = "123456"
                if re.search(r"/Invoice \d+\.pdf$", name, re.I):
                    with pymupdf.open(stream=content, filetype="pdf") as document:
                        match = re.search(r"PROJECT NUMBER\s+(\d{6}[A-Za-z]?)\b",
                                          document[0].get_text())
                        if match:
                            expected_project = match[1]
                result = parser.extract(content, Path(name).name,
                                        expected_project, "invoice")
                json.dumps(result, allow_nan=False)
                if re.search(r"/Invoice \d+\.pdf$", name, re.I):
                    results.append(result)
                    if result["outcome"] == "READY":
                        from decimal import Decimal
                        h = result["header"]
                        self.assertEqual(Decimal(h["netAmount"]) + Decimal(h["taxAmount"]),
                                         Decimal(h["grossAmount"]))
                else:
                    support[result["outcome"]] += 1
        self.assertEqual(len(results), 15)
        self.assertEqual(Counter(r["outcome"] for r in results),
                         Counter(READY=7, NEEDS_REVIEW=8))
        self.assertEqual(support["READY"], 0)
        print("PRIVATE_INVOICE_COVERAGE", json.dumps({
            "issued": len(results),
            "issuedOutcomes": dict(Counter(r["outcome"] for r in results)),
            "supportOutcomes": dict(support)
        }, sort_keys=True))

    def test_private_supplier_deposit(self):
        matches = list((ROOT / "samples/procurement").rglob("Deposit Invoice*.pdf"))
        if not matches:
            self.skipTest("Private supplier deposit PDF not available")
        for path in matches:
            result = parser.extract(path.read_bytes(), path.name, "123456", "invoice")
            self.assertEqual(result["outcome"], "NEEDS_REVIEW")
            self.assertEqual(result["header"]["invoiceDirection"], "SUPPLIER")
            self.assertEqual(result["header"]["currency"], "USD")
            self.assertIn("grossAmount", result["header"])
            self.assertNotIn("taxAmount", result["header"])
            self.assertNotIn("netAmount", result["header"])


if __name__ == "__main__":
    unittest.main()
