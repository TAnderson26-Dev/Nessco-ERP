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

## 2. What the assistant does with it

1. Writes `diagnostics/inbox/<yyyyMMdd>-<component>/evidence.json` with
   `"provenance": "MANUAL"` (template below). `diagnostics/` is git-ignored.
   Values that were not supplied go in `missingEvidence`; nothing is
   invented.
2. Runs `python -m tools.diag analyze diagnostics/inbox/<folder>` and reads
   `summary.json` and `ai-analysis.md` (design Phase 24).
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
