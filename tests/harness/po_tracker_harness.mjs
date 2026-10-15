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
  writeFileSync(modulePath, readFileSync(scriptPath, "utf8") + "\nexport { parsePoTracker };\n");
  const { parsePoTracker } = await import(pathToFileURL(modulePath).href);
  const grid = JSON.parse(readFileSync(gridPath, "utf8"));
  const result = parsePoTracker(grid.values, grid.rowOffset || 0, projectNumber, sourceName, grid.sheetName || "");
  process.stdout.write(JSON.stringify(result));
} finally {
  rmSync(dir, { recursive: true, force: true });
}
