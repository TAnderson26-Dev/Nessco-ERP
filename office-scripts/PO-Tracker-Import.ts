/**
 * Nessco ERP — PO Tracker importer (Office Script).
 *
 * READ-ONLY: this script only reads cell values and returns JSON. It must
 * never write to, format, add, delete, or save anything in the workbook.
 * Run it only on an ERP-owned staging copy, never on a project-site file.
 *
 * Tracker layout (verified against Kaskida 625003 snapshots):
 *   - repeated blocks: [header row] -> line rows -> footer row
 *   - a footer row holds the PREVIOUS block's total (PO Value column) and the
 *     NEXT block's title (Status column); the first title sits above row 2
 *   - PO header fields appear only on a PO's first line and carry down
 *   - one block may contain several POs; a PO may appear in several blocks
 */

const SCHEMA_VERSION = "PO-TRACKER-IMPORT-2";

interface PoLine {
  lineKey: string;
  importable: boolean;
  projectNumber: string;
  poNumber: string;
  poDate: string;
  poStatus: string;
  poStatusRaw: string;
  raisedBy: string;
  supplier: string;
  currency: string;
  system: string;
  partNumber: string;
  description: string;
  uom: string;
  lineType: string;
  qtyOrdered: number | null;
  qtyReceived: number | null;
  qtyBackordered: number | null;
  unitPrice: number | null;
  lineTotal: number | null;
  dueDate: string;
  dueDateRaw: string;
  receivedDate: string;
  receivedDateRaw: string;
  grNumber: string;
  lineStatus: string;
  comments: string;
  storesShelf: string;
  hsCode: string;
  eccn: string;
  countryOfOrigin: string;
  blockTitle: string;
  sourceRow: number;
  exceptionCodes: string;
  rowHash: string;
}

interface ImportException {
  exceptionKey: string;
  severity: string;
  code: string;
  sourceRow: number;
  lineKey: string;
  message: string;
}

interface ImportSummary {
  lineCount: number;
  importableLineCount: number;
  poCount: number;
  blockCount: number;
  blocksWithTotal: number;
  blocksTotalMatched: number;
  committedTotal: number;
  unmatchedFooterTotal: number;
  linesByStatus: string;
  errorCount: number;
  warningCount: number;
}

interface PoTrackerResult {
  schemaVersion: string;
  projectNumber: string;
  sourceName: string;
  sheetName: string;
  sheetsScanned: string;
  lines: PoLine[];
  exceptions: ImportException[];
  summary: ImportSummary;
}

type CellValue = string | number | boolean;

// Minimal ambient Office Scripts types for type-checking outside Excel.
declare namespace ExcelScript {
  interface Workbook {
    getWorksheets(): Worksheet[];
  }

  interface Worksheet {
    getUsedRange(valuesOnly?: boolean): Range;
    getName(): string;
  }

  interface Range {
    getValues(): CellValue[][];
    getRowIndex(): number;
  }
}

interface ColumnMap {
  status: number;
  raisedBy: number;
  poNumber: number;
  poDate: number;
  currency: number;
  supplier: number;
  system: number;
  partNumber: number;
  qty: number;
  received: number;
  backordered: number;
  uom: number;
  description: number;
  unitPrice: number;
  lineTotal: number;
  poValue: number;
  dueDate: number;
  comments: number;
  receivedDate: number;
  grNumber: number;
  storesShelf: number;
  hsCode: number;
  eccn: number;
  countryOfOrigin: number;
}

interface ParsedDates {
  first: string;
  last: string;
  count: number;
  hasOtherText: boolean;
  hasIncompleteDate: boolean;
  invalid: boolean;
}

interface PoHeader {
  status: string;
  raisedBy: string;
  poDate: string;
  currency: string;
  supplier: string;
}

interface Block {
  title: string;
  lineSum: number;
  lineCount: number;
  firstRow: number;
  closed: boolean;
}

function main(
  workbook: ExcelScript.Workbook,
  projectNumber: string,
  sourceName: string
): PoTrackerResult {
  const scanned: string[] = [];
  for (const sheet of workbook.getWorksheets()) {
    const used = sheet.getUsedRange(true);
    if (!used) {
      scanned.push(`${sheet.getName()} (empty)`);
      continue;
    }
    const usedAddress = used.getAddress();
    const values = used.getValues() as CellValue[][];
    if (findHeaderRow(values) >= 0) {
      const result = parsePoTracker(values, used.getRowIndex(), projectNumber, sourceName,
        sheet.getName());
      scanned.push(`${sheet.getName()} ${usedAddress} (tracker)`);
      result.sheetsScanned = scanned.join("; ");
      return result;
    }
    scanned.push(`${sheet.getName()} ${usedAddress} first row: ` +
      describeRow(values.length > 0 ? values[0] : []));
  }
  const empty = parsePoTracker([], 0, projectNumber, sourceName, "");
  empty.sheetsScanned = scanned.length > 0 ? scanned.join("; ") : "(workbook has no worksheets)";
  return empty;
}

function describeRow(row: CellValue[]): string {
  const cells = row.map((value) => cleanText(value)).filter((text) => text !== "").slice(0, 6);
  return cells.length > 0 ? cells.join(" | ").substring(0, 160) : "(blank)";
}

function parsePoTracker(
  values: CellValue[][],
  rowOffset: number,
  projectNumber: string,
  sourceName: string,
  sheetName: string
): PoTrackerResult {
  const lines: PoLine[] = [];
  const exceptions: ImportException[] = [];
  const project = cleanText(projectNumber);
  const poHeaders = new Map<string, PoHeader>();
  const keyCounts = new Map<string, number>();
  const lineSignatures = new Map<string, string>();
  const blocks: Block[] = [];
  let columns: ColumnMap | null = null;
  let block: Block | null = null;
  let pendingTitle = "";
  let previous: PoLine | null = null;
  let unmatchedFooterTotal = 0;

  if (findHeaderRow(values) < 0) {
    exceptions.push(makeException("ERROR", "HEADER_NOT_FOUND", 0, "",
      "No row containing both 'Status' and 'PO Number' headers was found."));
  }

  for (let r = 0; r < values.length; r++) {
    const row = values[r];
    const sourceRow = rowOffset + r + 1;
    if (isHeaderRow(row)) {
      columns = mapColumns(row);
      block = { title: pendingTitle, lineSum: 0, lineCount: 0, firstRow: sourceRow, closed: false };
      blocks.push(block);
      pendingTitle = "";
      previous = null;
      continue;
    }
    if (!columns) {
      const title = cleanText(row.length > 0 ? row[0] : "");
      if (title) {
        pendingTitle = title;
      }
      continue;
    }

    const cols: ColumnMap = columns;
    const part = cellText(row, cols.partNumber);
    const description = cellText(row, cols.description);
    const qtyText = cellText(row, cols.qty);
    if (!part && !description && !qtyText) {
      const footerValue = cellNumber(row, cols.poValue);
      if (footerValue !== null) {
        if (block && !block.closed && block.lineCount > 0) {
          block.closed = true;
          if (Math.abs(footerValue - block.lineSum) > 0.05) {
            exceptions.push(makeException("WARNING", "BLOCK_TOTAL_MISMATCH", sourceRow, "",
              `Block starting at row ${block.firstRow} lines sum to ${round2(block.lineSum)} ` +
              `but the footer total is ${round2(footerValue)}.`));
          }
        } else {
          unmatchedFooterTotal += footerValue;
          exceptions.push(makeException("WARNING", "FOOTER_TOTAL_WITHOUT_LINES", sourceRow, "",
            `Total ${round2(footerValue)} has no unmatched line items above it; ` +
            "the tracker may be missing lines or contain a stray subtotal."));
        }
      }
      const statusCell = cellText(row, cols.status);
      if (statusCell && normalizeStatus(statusCell) === "") {
        pendingTitle = statusCell;
      }
      continue;
    }

    const codes: string[] = [];
    const rowExceptions: ImportException[] = [];
    const addIssue = (severity: string, code: string, message: string) => {
      codes.push(code);
      rowExceptions.push(makeException(severity, code, sourceRow, "", message));
    };
    if (block && block.closed) {
      addIssue("WARNING", "LINE_AFTER_BLOCK_TOTAL",
        "Line sits below its block's total row and is not included in any block total.");
    }

    let poNumber = "";
    const poRaw = cellText(row, cols.poNumber);
    if (poRaw) {
      const match = poRaw.match(/\d{9}/);
      if (match) {
        poNumber = match[0];
        if (match[0] !== poRaw) {
          addIssue("INFO", "PO_NUMBER_EXTRACTED", `PO number extracted from '${poRaw}'.`);
        }
      } else {
        addIssue("ERROR", "PO_NUMBER_UNPARSED", `PO number '${poRaw}' is not a 9-digit PO.`);
      }
    } else if (previous) {
      poNumber = previous.poNumber;
      if (!poNumber && previous.exceptionCodes.split(";").indexOf("PO_NUMBER_UNPARSED") >= 0) {
        addIssue("ERROR", "PO_NUMBER_UNPARSED",
          `Carries the unreadable PO number from row ${previous.sourceRow}.`);
      }
    }
    const poNotRaised = !poNumber && codes.indexOf("PO_NUMBER_UNPARSED") < 0;
    if (poNotRaised) {
      addIssue("WARNING", "PO_NOT_YET_RAISED",
        "Line has no PO number yet; tracked as demand. Its key will change once a PO is raised.");
    }

    const prior: PoLine | null = previous;
    const continuing = prior !== null && poNumber === prior.poNumber;
    const known = poHeaders.get(poNumber);
    const inherit = (field: string, own: string, fromPrevious: string, fromKnown: string): string => {
      if (own) {
        return own;
      }
      if (continuing) {
        return fromPrevious;
      }
      if (fromKnown) {
        return fromKnown;
      }
      if (fromPrevious) {
        if (codes.indexOf("HEADER_INHERITED_FROM_BLOCK") < 0) {
          addIssue("INFO", "HEADER_INHERITED_FROM_BLOCK",
            `PO ${poNumber} has blank header fields (first: ${field}); values taken from the line above.`);
        }
        return fromPrevious;
      }
      return "";
    };

    const poDateParsed = parseDates(cellValue(row, cols.poDate));
    const poStatusRaw = inherit("status", cellText(row, cols.status),
      prior ? prior.poStatusRaw : "", known ? known.status : "");
    const raisedBy = inherit("raised by", cellText(row, cols.raisedBy),
      prior ? prior.raisedBy : "", known ? known.raisedBy : "");
    const poDate = inherit("PO date", poDateParsed.first,
      prior ? prior.poDate : "", known ? known.poDate : "");
    const currency = inherit("currency", cellText(row, cols.currency).toUpperCase(),
      prior ? prior.currency : "", known ? known.currency : "");
    const supplier = inherit("supplier", cellText(row, cols.supplier),
      prior ? prior.supplier : "", known ? known.supplier : "");
    let system = cellText(row, cols.system);
    if (!system && continuing && prior) {
      system = prior.system;
    }

    if (poNumber && !known) {
      poHeaders.set(poNumber, { status: poStatusRaw, raisedBy, poDate, currency, supplier });
    }

    const poStatus = normalizeStatus(poStatusRaw);
    if (poStatusRaw && !poStatus) {
      addIssue("WARNING", "PO_STATUS_UNRECOGNIZED", `PO status '${poStatusRaw}' is not recognized.`);
    }
    if (!currency) {
      addIssue("WARNING", "CURRENCY_MISSING", "No purchase currency on this PO.");
    }

    const qtyOrdered = parseNumberCell(row, cols.qty, "Qty", addIssue);
    const lineCancelled = /^cancel/i.test(cellText(row, cols.received)) ||
      /^cancel/i.test(cellText(row, cols.backordered));
    if (lineCancelled) {
      addIssue("INFO", "LINE_MARKED_CANCELLED", "Rec/BO cell says the line is cancelled.");
    }
    const qtyReceived = lineCancelled ? null : parseNumberCell(row, cols.received, "Rec", addIssue);
    const qtyBackordered = lineCancelled ? null :
      parseNumberCell(row, cols.backordered, "BO", addIssue);
    const unitPrice = parseNumberCell(row, cols.unitPrice, "Unit price", addIssue);
    const lineTotal = parseNumberCell(row, cols.lineTotal, "Total price", addIssue);
    const lineType = qtyOrdered === null ? "CHARGE" : "MATERIAL";

    if (qtyOrdered !== null && unitPrice !== null && lineTotal !== null) {
      const expected = qtyOrdered * unitPrice;
      if (Math.abs(expected - lineTotal) > Math.max(1, Math.abs(lineTotal) * 0.01)) {
        addIssue("WARNING", "LINE_TOTAL_MISMATCH",
          `Qty x unit price = ${round2(expected)} but line total is ${round2(lineTotal)}.`);
      }
    }
    if (qtyOrdered !== null && qtyReceived !== null && qtyReceived > qtyOrdered) {
      addIssue("WARNING", "RECEIVED_EXCEEDS_ORDERED",
        `Received ${qtyReceived} exceeds ordered ${qtyOrdered}.`);
    }
    if (qtyOrdered !== null && qtyReceived !== null && qtyBackordered !== null &&
      Math.abs(qtyReceived + qtyBackordered - qtyOrdered) > 0.0001) {
      addIssue("WARNING", "QTY_BALANCE_MISMATCH",
        `Received ${qtyReceived} + backordered ${qtyBackordered} does not equal ordered ${qtyOrdered}.`);
    }

    const dueRaw = cellText(row, cols.dueDate);
    const due = parseDates(cellValue(row, cols.dueDate));
    if (dueRaw && (due.invalid || due.count === 0)) {
      addIssue("WARNING", "DUE_DATE_UNPARSED", `Due date '${dueRaw}' could not be read as a date.`);
    } else if (due.hasOtherText || due.hasIncompleteDate) {
      addIssue("INFO", "DUE_DATE_HAS_TEXT", `Due date cell contains extra text: '${dueRaw}'.`);
    }

    const receivedRaw = cellText(row, cols.receivedDate);
    const received = parseDates(cellValue(row, cols.receivedDate));
    let grNumber = cellText(row, cols.grNumber);
    const grInDateCell = receivedRaw.match(/^GR\s*#?\s*(\d+)$/i);
    if (grInDateCell) {
      if (!grNumber) {
        grNumber = grInDateCell[1];
      }
      addIssue("INFO", "RECEIVED_DATE_HAS_TEXT",
        `Received date cell holds a GR reference ('${receivedRaw}') instead of a date.`);
    } else if (receivedRaw && (received.invalid || received.count === 0)) {
      addIssue("WARNING", "RECEIVED_DATE_UNPARSED",
        `Received date '${receivedRaw}' could not be read as a date.`);
    } else {
      if (received.count > 1) {
        addIssue("INFO", "MULTIPLE_RECEIPT_DATES",
          `Several receipt dates recorded; latest ${received.last} used.`);
      }
      if (received.hasOtherText || received.hasIncompleteDate) {
        addIssue("INFO", "RECEIVED_DATE_HAS_TEXT",
          `Received date cell contains extra text: '${receivedRaw}'.`);
      }
    }

    const receivedDate = received.invalid ? "" : received.last;
    let lineStatus = deriveLineStatus(lineType, poStatus, qtyOrdered, qtyReceived,
      qtyBackordered, receivedDate, grNumber);
    if (lineCancelled) {
      lineStatus = "CANCELLED";
    } else if (poNotRaised && lineStatus === "OPEN") {
      lineStatus = "NOT_ORDERED";
    }
    if (lineStatus === "RECEIVED" && qtyReceived === null && qtyOrdered !== null) {
      addIssue("INFO", "RECEIVED_QTY_NOT_RECORDED",
        "Receipt evidence (date or GR) exists but the received quantity is blank.");
    }
    const dueDate = due.invalid ? "" : due.first;
    if (lineType === "MATERIAL" && !dueDate && (lineStatus === "OPEN" ||
      lineStatus === "PARTIALLY_RECEIVED" || lineStatus === "BACKORDERED")) {
      addIssue("WARNING", "DUE_DATE_MISSING", "Open line has no usable due date.");
    }

    const keyPart = normalizeKeyPart(part || description || "LINE");
    const baseKey = `${project}|${poNumber || "NO-PO"}|${keyPart}`;
    const occurrence = (keyCounts.get(baseKey) || 0) + 1;
    keyCounts.set(baseKey, occurrence);
    const lineKey = `${baseKey}|${occurrence}`;

    const signature = [poNumber, keyPart, qtyOrdered, unitPrice, lineTotal].join("|");
    const duplicateOf = lineSignatures.get(signature);
    if (duplicateOf) {
      addIssue("WARNING", "POSSIBLE_DUPLICATE_LINE", `Same PO, item, qty and price as ${duplicateOf}.`);
    } else {
      lineSignatures.set(signature, lineKey);
    }

    let hasError = false;
    for (const e of rowExceptions) {
      e.lineKey = lineKey;
      hasError = hasError || e.severity === "ERROR";
      exceptions.push(e);
    }

    const line: PoLine = {
      lineKey,
      importable: !hasError,
      projectNumber: project,
      poNumber,
      poDate,
      poStatus,
      poStatusRaw,
      raisedBy,
      supplier,
      currency,
      system,
      partNumber: part,
      description,
      uom: cellText(row, cols.uom),
      lineType,
      qtyOrdered,
      qtyReceived,
      qtyBackordered,
      unitPrice: unitPrice === null ? null : round4(unitPrice),
      lineTotal: lineTotal === null ? null : round2(lineTotal),
      dueDate,
      dueDateRaw: dueRaw,
      receivedDate,
      receivedDateRaw: receivedRaw,
      grNumber,
      lineStatus,
      comments: cellText(row, cols.comments),
      storesShelf: cellText(row, cols.storesShelf),
      hsCode: cellText(row, cols.hsCode),
      eccn: cellText(row, cols.eccn),
      countryOfOrigin: cellText(row, cols.countryOfOrigin),
      blockTitle: block ? block.title : "",
      sourceRow,
      exceptionCodes: codes.join(";"),
      rowHash: "",
    };
    lines.push(line);
    previous = line;
    if (block) {
      block.lineCount += 1;
      block.lineSum += lineTotal === null ? 0 : lineTotal;
    }
  }

  if (!project) {
    exceptions.push(makeException("ERROR", "PROJECT_NUMBER_MISSING", 0, "",
      "No project number was supplied to the importer."));
    for (const line of lines) {
      line.importable = false;
    }
  }

  const cleanSource = cleanText(sourceName);
  for (const line of lines) {
    line.rowHash = hashText(`${JSON.stringify(line)}|${cleanSource}`);
  }
  const exceptionKeyCounts = new Map<string, number>();
  for (const e of exceptions) {
    const base = `${project}|${e.code}|${e.lineKey || `ROW ${e.sourceRow}`}`;
    const seen = (exceptionKeyCounts.get(base) || 0) + 1;
    exceptionKeyCounts.set(base, seen);
    e.exceptionKey = seen === 1 ? base : `${base}|${seen}`;
  }

  const statusCounts = new Map<string, number>();
  let committed = 0;
  for (const line of lines) {
    statusCounts.set(line.lineStatus, (statusCounts.get(line.lineStatus) || 0) + 1);
    if (line.importable && line.lineTotal !== null) {
      committed += line.lineTotal;
    }
  }
  const statusParts: string[] = [];
  statusCounts.forEach((count, status) => statusParts.push(`${status}=${count}`));
  const blocksWithTotal = blocks.filter((b) => b.closed).length;
  const mismatches = exceptions.filter((e) => e.code === "BLOCK_TOTAL_MISMATCH").length;

  return {
    schemaVersion: SCHEMA_VERSION,
    projectNumber: project,
    sourceName: cleanSource,
    sheetName,
    sheetsScanned: "",
    lines,
    exceptions,
    summary: {
      lineCount: lines.length,
      importableLineCount: lines.filter((l) => l.importable).length,
      poCount: new Set(lines.filter((l) => l.poNumber).map((l) => l.poNumber)).size,
      blockCount: blocks.length,
      blocksWithTotal,
      blocksTotalMatched: blocksWithTotal - mismatches,
      committedTotal: round2(committed),
      unmatchedFooterTotal: round2(unmatchedFooterTotal),
      linesByStatus: statusParts.sort().join(";"),
      errorCount: exceptions.filter((e) => e.severity === "ERROR").length,
      warningCount: exceptions.filter((e) => e.severity === "WARNING").length,
    },
  };
}

function makeException(severity: string, code: string, sourceRow: number, lineKey: string,
  message: string): ImportException {
  return { exceptionKey: "", severity, code, sourceRow, lineKey, message };
}

function deriveLineStatus(lineType: string, poStatus: string, ordered: number | null,
  received: number | null, backordered: number | null, receivedDate: string,
  grNumber: string): string {
  if (lineType === "CHARGE") {
    return "CHARGE";
  }
  if (backordered !== null && backordered > 0) {
    return "BACKORDERED";
  }
  if (ordered !== null && received !== null && ordered > 0 && received >= ordered) {
    return "RECEIVED";
  }
  if (received !== null && received > 0) {
    return "PARTIALLY_RECEIVED";
  }
  if (received === null && (receivedDate || grNumber)) {
    return "RECEIVED";
  }
  if (poStatus === "CLOSED" || poStatus === "CANCELLED") {
    return poStatus;
  }
  return "OPEN";
}

function normalizeStatus(value: string): string {
  const upper = value.trim().toUpperCase();
  if (upper === "CANCELED") {
    return "CANCELLED";
  }
  if (upper === "OPEN" || upper === "RECEIVED" || upper === "CLOSED" || upper === "PENDING" ||
    upper === "CANCELLED") {
    return upper;
  }
  return "";
}

function findHeaderRow(values: CellValue[][]): number {
  for (let r = 0; r < values.length; r++) {
    if (isHeaderRow(values[r])) {
      return r;
    }
  }
  return -1;
}

function isHeaderRow(row: CellValue[]): boolean {
  let hasStatus = false;
  let hasPo = false;
  for (const value of row) {
    const name = headerName(value);
    if (name === "status") {
      hasStatus = true;
    } else if (name === "po number") {
      hasPo = true;
    }
  }
  return hasStatus && hasPo;
}

function headerName(value: CellValue): string {
  return cleanText(value).toLowerCase().replace(/\s+/g, " ");
}

function mapColumns(row: CellValue[]): ColumnMap {
  const find = (test: (name: string) => boolean): number => {
    for (let c = 0; c < row.length; c++) {
      if (test(headerName(row[c]))) {
        return c;
      }
    }
    return -1;
  };
  return {
    status: find((n) => n === "status"),
    raisedBy: find((n) => n === "raised by"),
    poNumber: find((n) => n === "po number"),
    poDate: find((n) => n === "po date"),
    currency: find((n) => n.indexOf("purchase curr") === 0),
    supplier: find((n) => n === "supplier"),
    system: find((n) => n === "system"),
    partNumber: find((n) => n === "part number" || n === "item"),
    qty: find((n) => n === "qty"),
    received: find((n) => n === "rec"),
    backordered: find((n) => n === "bo"),
    uom: find((n) => n === "uom"),
    description: find((n) => n === "item description" || n === "description"),
    unitPrice: find((n) => n.indexOf("unit price") === 0),
    lineTotal: find((n) => n.indexOf("total price") === 0),
    poValue: find((n) => n === "po value"),
    dueDate: find((n) => n === "due date"),
    comments: find((n) => n === "comments"),
    receivedDate: find((n) => n === "received date"),
    grNumber: find((n) => n === "gr no." || n === "gr no" || n === "gr number"),
    storesShelf: find((n) => n === "stores shelf"),
    hsCode: find((n) => n === "hs"),
    eccn: find((n) => n === "eccn"),
    countryOfOrigin: find((n) => n === "coo"),
  };
}

function cellValue(row: CellValue[], column: number): CellValue {
  if (column < 0 || column >= row.length) {
    return "";
  }
  const value = row[column];
  return value === null || value === undefined ? "" : value;
}

function cleanText(value: CellValue): string {
  if (value === null || value === undefined) {
    return "";
  }
  return String(value).replace(/\u00a0/g, " ").trim();
}

function cellText(row: CellValue[], column: number): string {
  const value = cellValue(row, column);
  if (typeof value === "number") {
    return Number.isInteger(value) ? String(value) : String(round4(value));
  }
  return cleanText(value);
}

function cellNumber(row: CellValue[], column: number): number | null {
  const value = cellValue(row, column);
  if (typeof value === "number") {
    return value;
  }
  const text = cleanText(value).replace(/[$,\s]/g, "");
  if (!text) {
    return null;
  }
  const parsed = Number(text);
  return isNaN(parsed) ? null : parsed;
}

function parseNumberCell(row: CellValue[], column: number, label: string,
  addIssue: (severity: string, code: string, message: string) => void): number | null {
  const text = cellText(row, column);
  if (!text) {
    return null;
  }
  const parsed = cellNumber(row, column);
  if (parsed === null) {
    addIssue("WARNING", "NUMBER_UNPARSED", `${label} '${text}' is not a number.`);
  }
  return parsed;
}

function parseDates(value: CellValue): ParsedDates {
  const result: ParsedDates = { first: "", last: "", count: 0, hasOtherText: false,
    hasIncompleteDate: false, invalid: false };
  if (typeof value === "number") {
    if (value < 30000 || value > 60000) {
      result.invalid = true;
      return result;
    }
    const iso = serialToIso(value);
    result.first = iso;
    result.last = iso;
    result.count = 1;
    return result;
  }
  const text = cleanText(value);
  if (!text) {
    return result;
  }
  const dates: string[] = [];
  const slashPattern = /(\d{1,2})\/(\d{1,2})\/(\d{2,4})/g;
  let match = slashPattern.exec(text);
  while (match) {
    const iso = toIso(Number(match[3]), Number(match[1]), Number(match[2]));
    if (iso) {
      dates.push(iso);
    } else {
      result.invalid = true;
    }
    match = slashPattern.exec(text);
  }
  const isoPattern = /(\d{4})-(\d{2})-(\d{2})/g;
  match = isoPattern.exec(text);
  while (match) {
    const iso = toIso(Number(match[1]), Number(match[2]), Number(match[3]));
    if (iso) {
      dates.push(iso);
    } else {
      result.invalid = true;
    }
    match = isoPattern.exec(text);
  }
  const remainder = text.replace(slashPattern, " ").replace(isoPattern, " ");
  result.hasIncompleteDate = /\d{1,2}\/\d{1,2}/.test(remainder);
  result.hasOtherText = /[A-Za-z]/.test(remainder.replace(/\band\b/gi, ""));
  if (dates.length > 0) {
    const sorted = dates.slice().sort();
    result.first = sorted[0];
    result.last = sorted[sorted.length - 1];
    result.count = dates.length;
  }
  return result;
}

function toIso(year: number, month: number, day: number): string {
  const fullYear = year < 100 ? 2000 + year : year;
  if (month < 1 || month > 12 || day < 1 || day > 31 || fullYear < 1990 || fullYear > 2100) {
    return "";
  }
  const date = new Date(Date.UTC(fullYear, month - 1, day));
  if (date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) {
    return "";
  }
  return date.toISOString().substring(0, 10);
}

function serialToIso(serial: number): string {
  const date = new Date((Math.floor(serial) - 25569) * 86400000);
  return date.toISOString().substring(0, 10);
}

function normalizeKeyPart(value: string): string {
  return value.toUpperCase().replace(/\|/g, "/").replace(/\s+/g, " ").trim().substring(0, 60);
}

/** Two independent FNV-1a 32-bit hashes, used only to detect changed rows. */
function hashText(text: string): string {
  let a = 0x811c9dc5;
  let b = 0x01000193 ^ text.length;
  for (let i = 0; i < text.length; i++) {
    const code = text.charCodeAt(i);
    a = Math.imul(a ^ code, 0x01000193);
    b = Math.imul(b ^ code, 0x5bd1e995);
  }
  return (a >>> 0).toString(16).padStart(8, "0") + (b >>> 0).toString(16).padStart(8, "0");
}

function round2(value: number): number {
  return Math.round(value * 100) / 100;
}

function round4(value: number): number {
  return Math.round(value * 10000) / 10000;
}
