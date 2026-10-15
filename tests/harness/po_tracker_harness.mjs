// Runs office-scripts/PO-Tracker-Import.ts offline against a JSON cell grid.
// Usage: node po_tracker_harness.mjs <grid.json> <projectNumber> <sourceName>
// grid.json: {"sheetName": "...", "rowOffset": 0, "values": [[...], ...]}
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const scriptPath = join(here, "..", "..", "office-scripts", "PO-Tracker-Import.ts");
const [gridPath, projectNumber = "", sourceName = ""] = process.argv.slice(2);

const dir = mkdtempSync(join(tmpdir(), "po-tracker-"));
try {
  const modulePath = join(dir, "script.mts");
  writeFileSync(modulePath, readFileSync(scriptPath, "utf8") + "\nexport { parsePoTracker, main };\n");
  const { parsePoTracker, main } = await import(pathToFileURL(modulePath).href);
  const grid = JSON.parse(readFileSync(gridPath, "utf8"));
  let result;
  if (grid.worksheets) {
    // {"worksheets": [{"name": "Sheet1", "values": [[...]]}]} -> run main() on a fake workbook
    const workbook = {
      getWorksheets: () => grid.worksheets.map((ws) => ({
        getName: () => ws.name,
        getUsedRange: () => (ws.values.length === 0 ? undefined : {
          getValues: () => ws.values,
          getRowIndex: () => 0,
          getColumnIndex: () => 0,
          getAddress: () => `${ws.name}!A1:?${ws.values.length}`,
        }),
      })),
    };
    result = main(workbook, projectNumber, sourceName);
  } else {
    result = parsePoTracker(grid.values, grid.rowOffset || 0, projectNumber, sourceName, grid.sheetName || "");
  }
  process.stdout.write(JSON.stringify(result));
} finally {
  rmSync(dir, { recursive: true, force: true });
}
