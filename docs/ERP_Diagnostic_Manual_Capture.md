# ERP Diagnostic Engine — Interim Manual Capture

Applies until Release 1 ships `DIAG — Export` (Addendum A §A3.6). Use this
when a flow run fails, stops, or produces wrong data. **Screenshots alone are
not enough**: the run history hides the values that explain most failures.

## 1. What to paste (owner)

From the failed run in Power Automate (**My flows → flow → run**):

1. **Flow name and package version** (the version is in the flow name or the
   imported ZIP name, e.g. `ERP Intake - SI Projects v1.0.8`).
2. **Run ID and start time** (from the run URL or the run list).
3. **Mode / inputs used to start it** (e.g. Preflight only = Yes, backup
   folder path).
4. **The first failed action:** its name, and its **raw Inputs and raw
   Outputs** JSON. Open the action → **Show raw inputs** / **Show raw
   outputs** → copy all.
5. **The action immediately before it that succeeded:** its raw Outputs.
6. **The error code and message** exactly as shown.
7. **Whether anything was written** before the failure (pages published,
   items created, files copied), if you know.

### Extra captures that matter for this repository

| If you see… | Also paste… | Why |
|---|---|---|
| `The template language function 'int' was invoked with a parameter that is not valid` | Raw outputs of the 2–3 Compose actions that feed the failed action | This is a deliberate stop. Power Automate hides the stop code, so the inputs are the only evidence (Flow 1 `Source_Link`, October 13). |
| `PORTAL STOP:` / `INVENTORY STOP:` / `ERP PDF STOP:` / `PAIRED INTAKE:` | The matching `…_Details` output | Readable stops are usually safe (no writes); the details say which check failed and on which item. |
| Facelift / Restore failure | `Workspace_Ownership_Details` or `Restore_Failure_Details`, and the backup folder path | Distinguishes a safe preflight stop from a partial apply. Do not rerun over a partial apply. |
| PDF / file content problems | One affected file's size in the library, and the source file's size | Content corruption shows up as a byte-count difference (October 20). |
| `Column '…' does not exist` / field validation | The list name and the field display name | Checked against the schema baseline offline. |

Remove anything you would not want stored: the assistant sanitizes on
import, but only what is pasted can be checked.

### Send everything along the chain (nothing is rejected)

The engine is not limited to the failed run. Whatever is in the package
folder or ZIP is taken in, inventoried (size and hash) and, where it can be
read, analyzed. More is better:

| Supply | How | What the engine does with it |
|---|---|---|
| **The item's rows in every list it passed through** (intake log, processing queue, project/requisition/invoice lists, PDF queue, …) | List view → Export → CSV, saved as `records/1 <List title>.csv`, `records/2 <List title>.csv`, … (the number is the chain order, upstream first), or the REST JSON as `records/<n> <List>.json` | Maps display names to internal names via the schema baseline; flags unknown columns and FAIL/ERROR/STOP/BLOCKED status values; follows each value along the chain and reports `RECORD_VALUE_LOST` / `RECORD_VALUE_CHANGED` between two lists, naming the flow, action and expression that writes the downstream value |
| Upstream and downstream runs (the intake that queued the item, the processor/router that picked it up) | Same checklist as above, one run each | Every run is analyzed; the worst outcome leads |
| The deployed flow export ZIP | Power Automate → Export → Package (.zip), keep the release file name | Compared with the built package of the same component and version (`DEPLOYED_MATCHES_BUILT` / `DEPLOYED_DEFINITION_DRIFT`) |
| A fresh `ERP Site Inventory` ZIP | Run the inventory flow, download the folder | Compared with the schema baseline (new lists, changed or missing fields) |
| Screenshots, notes, logs | Anything | Listed under "Supplied Files"; screenshots are not machine-readable, so type the values they show into the notes |

If only one value is known to identify the item (file name, item ID, key),
put it in `evidence.json` as `"correlationKeys": ["PO-518123.pdf"]`; rows in
the CSVs that do not contain it are ignored, so whole-list exports are fine.
`"chain": ["ERP Intake Log", "ERP Processing Queue"]` sets the order
explicitly; without it the file prefixes, then the pipeline hand-off map, are
used.

## 2. What the assistant does with it

1. Writes `diagnostics/inbox/<yyyyMMdd>-<component>/evidence.json` with
   `"provenance": "MANUAL"` (template below). `diagnostics/` is git-ignored.
   Values that were not supplied go in `missingEvidence`; nothing is
   invented.
2. Runs `python -m tools.diag analyze diagnostics/inbox/<folder>` and reads
   `summary.json` and `ai-analysis.md` (design Phase 24). With the local
   release ZIPs present, the analysis includes the pipeline map: who wrote
   what the failed flow read (upstream), who reads what it wrote
   (downstream), its named routes, and every list row finding.
3. If a fix is made, adds a sanitized copy under
   `tests/fixtures/diagnostics/<incident>/` with an `expected.json`, so
   `tests/test_diag_incidents.py` keeps the diagnosis from regressing.

Without `COMPLETE.json` the analyzer reports `INCOMPLETE_PACKAGE`; a manual
capture includes `COMPLETE.json` only once the checklist above is satisfied.

## 3. Template

```json
{
  "diagnosticSchemaVersion": "1.0",
  "packageId": "MANUAL-<yyyyMMdd>-<component>",
  "provenance": "MANUAL",
  "environment": "production (Nessco tenant)",
  "repositoryCommit": null,
  "deployed": [{"componentId": "<from tools/diag/registry/components.json>", "version": "<deployed version>"}],
  "missingEvidence": ["<anything in the checklist that was not supplied>"],
  "downstreamSymptoms": [],
  "runs": [{
    "runId": "<run ID>",
    "componentId": "<componentId>",
    "flowName": "<flow display name>",
    "version": "<deployed version>",
    "mode": "<trigger | preflight-only | apply | scheduled>",
    "runtimeStatus": "FAILED",
    "writesPerformed": false,
    "expectedCheckpoints": [],
    "errors": [{"action": "<failed action>", "code": "<code or null>", "message": "<exact message>"}],
    "checkpoints": [
      {"cp": "CP-0x0", "seq": 1, "rt": "SUCCEEDED", "bv": "PASS", "obs": {"<field>": "<value from preceding action>"}},
      {"cp": "CP-0x0", "seq": 2, "rt": "FAILED", "bv": "FAIL", "obs": {"<field>": "<value from failed action inputs>"},
       "err": {"code": "<code or null>", "message": "<exact message>", "action": "<failed action>"}}
    ]
  }]
}
```

Checkpoint IDs follow Requirements §3 (`CP-010` intake triggered …
`CP-110` readback verified). `schemas/evidence-package.schema.json` in
`tools/diag/` is the formal definition.

## 4. ERP Health Check export (preferred whole-site capture, 2026-10-26)

1. Import `packages/releases/ERP_Health_Check_v1.1.2.zip` (or run
   `powershell/ERP Health Check.ps1` on Windows to build it) with
   **Create as new** and the SharePoint connection. Turn it on.
2. Run it manually with *Part* `ALL` and the library list blank (the
   defaults). It creates and recycles one `DIAG-PROBE-<run>` item per ERP list
   (check the site recycle bin if a probe was left). **2026-11-02 note:** the
   earlier "several minutes, about 270 requests" estimate was wrong. The 10/27
   v1.1.0 run took about 2 hours and stopped on its request budget after 995
   requests (ERR-0004).
3. In HOU ERP `ERP Staging`, download the folder `ERP-Health-<time>-<run>`
   (SharePoint gives a ZIP). Open `COMPLETE.json`: `COMPLETE` or
   `COMPLETE_WITH_ERRORS` are both usable; if it is missing, the run stopped.
   If `resumeLibraries` is not blank, run the flow again on another day with
   *Part* `SOURCE` and that value as the library list, then download that
   folder too.
4. Put the ZIP(s) in `diagnostics/inbox/` and run
   `python -m tools.diag health diagnostics/inbox/<ALL zip> [<SOURCE zip> ...]`.
   Pass the ALL (or ERP) export together with any SOURCE exports; they are
   merged into one report.
   Optionally add portal run-history CSVs for the flows involved.
5. v1.1.0 (2026-10-26) also copies the newest 30 `PO Tracker*.xlsx` files into
   the export folder as `tracker-<uniqueId>.xlsx` (read from the source with
   GET only). Download the whole folder so they are included.

## 5. ERP Flow Inventory export (flows' real state, 2026-10-26)

1. Import `packages/releases/ERP_Flow_Inventory_v1.0.1.zip` (or build it with
   `powershell/ERP Flow Inventory.ps1`) with **Create as new**.
   - Select the SharePoint connection.
   - Select or create a **Power Automate Management** connection, signed in as
     the account that owns the ERP flows (an environment admin also gets full
     definitions).
   - If import rejects the connection, report the exact message.
2. Run it manually. It only reads, and it writes
   `ERP Staging/ERP-Flows-<time>-<run>`.
3. Download that folder, or download `ERP Staging` with both the Health and Flows
   folders in it. Then run
   `python -m tools.diag health diagnostics/inbox/<health zip> diagnostics/inbox/<flows zip>`.
