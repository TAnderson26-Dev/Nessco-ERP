# Nessco ERP — standing instructions for AI assistants

These instructions load automatically in every chat. Chat memory does not carry
over between sessions; use the repository records below as project memory.

## Start of every session

1. Read the top of [CHAT HISTORY.txt](../CHAT%20HISTORY.txt) (scope, rules, ACTIVE
   TASK) and the latest entries at its end.
2. Skim the relevant [README.md](../README.md) section and the latest
   **Work log** entries. Both files are large; read targeted ranges or search
   them rather than loading them whole.
3. Before troubleshooting a recurring issue, search CHAT HISTORY.txt and the
   README for prior errors, diagnoses, and decisions on that topic.
4. Before building or revising any package, read the Prevention rules in
   [ERROR LOG.md](../ERROR%20LOG.md) and search it for the component and error
   codes involved. Do not repeat a step an entry says caused a failure.

## Project rules (from the owner; do not relax)

- **Source systems are read-only.** Never create, modify, rename, move, delete,
  check out, re-tag, or restructure anything in project source sites/libraries
  (Systems Integration Projects, SIA Bids, others). Only ERP-owned data in
  Houston Operations ERP (HOU ERP) may change. HOU OPS is production; no writes.
- **The assistant takes no tenant actions.** Provide packages, scripts, and
  step-by-step instructions; the user runs them.
- **Evidence before automation.** Do not guess SharePoint internal names, GUIDs,
  schemas, or business rules. If required facts or access are missing, stop and
  name what is needed.
- **Keep evidence levels distinct.** Local builds/tests are not tenant
  acceptance. Never describe a local pass as live success.
- **Prevent foreseeable failures before shipping.** Test failure cases up front
  rather than fixing one late failure at a time.
- **Facelift:** mockups may show only feasible native SharePoint behavior, and
  the native preview must be generated from the facelift package code only.
- **Diagnostic Engine:** the design is
  [docs/ERP_Diagnostic_Engine_Design.md](../docs/ERP_Diagnostic_Engine_Design.md)
  (requirements: [docs/ERP_Diagnostic_Engine_Requirements.md](../docs/ERP_Diagnostic_Engine_Requirements.md),
  governed by Addendum A). Release 0 (offline tooling, `tools/diag/`) is
  built; Release 1+ changes the tenant and needs owner approval.
- **Follow the change-control gates** in the README before any new flow or
  significant modification.

## Diagnosing a failure (Diagnostic Engine, design Phase 24)

1. If the owner has a package, it goes in `diagnostics/inbox/` (git-ignored).
   Until Release 1 exists, ask for the interim manual capture in
   [docs/ERP_Diagnostic_Manual_Capture.md](../docs/ERP_Diagnostic_Manual_Capture.md)
   and write it up as a `"provenance": "MANUAL"` `evidence.json`.
2. Run `python -m tools.diag analyze diagnostics/inbox/<package>`; read
   `summary.json`, then `ai-analysis.md`. Check `drift` first: on
   `SOURCE_RUNTIME_MISMATCH`, resolve the deployed version before changing code.
3. A `SAFE_STOP` is not a defect by itself; a `PARTIAL_APPLY` means writes
   happened, so never advise a blind rerun.
4. Open only the `repositorySearchTargets`. Treat `INFERRED` items (e.g.
   candidate stop codes) as hypotheses; confirm in code or tests.
5. Make the smallest fix, then add a regression: a sanitized fixture under
   `tests/fixtures/diagnostics/<incident>/` (with `expected.json`) and a
   builder test.
6. Other offline tools: `manifest` (what a package reads/writes),
   `flow-diff` (deployed export vs built ZIP), `schema-audit` (inventory vs
   `tools/diag/registry/schema_baseline_20261028.json`, plus package field
   writes), `error-codes` (refresh the registry after builder changes),
   `release-gate` (scan flow ZIPs for constructs Power Automate has rejected
   before; run it on every new build before it goes in `packages/releases/`).
   Tests: `python3 -m unittest tests.test_diag_tools tests.test_diag_incidents tests.test_diag_pipeline tests.test_release_gate`.
7. Look at the whole chain, not just the failed run: `python -m tools.diag
   pipeline` (or [docs/ERP_Pipeline_Map.md](../docs/ERP_Pipeline_Map.md) when
   the release ZIPs are absent) shows who writes what each flow reads.
   `analyze` includes `pipelineContext` and `recordFindings`; when they point
   upstream, fix the producer, not the symptom. Ask the owner for the item's
   rows in every list along the chain (`records/<n> <List>.csv`) and the
   deployed export; anything supplied is taken in.
8. For whole-site health, ask for the ERP Health Check export
   (`powershell/ERP Health Check.ps1` / `ERP_Health_Check_v1.1.2.zip`) and run
   `python -m tools.diag health <zip>`. If its `COMPLETE.json` lists
   `resumeLibraries`, ask for a Part `SOURCE` run with that value and pass all
   the exports to one `health` command. Read `health-report.md`, starting
   with DEFECTs. The source → list chain table shows where files stop; its
   "not taken in" counts start at each library's own first Intake Log row and
   end when the export started (ERR-0008). The flow
   does not see run history; ask for portal run-history CSVs when needed.
   Tests: `tests.test_health_check tests.test_diag_health`.
9. For the flows' real state (which flows are running, suspended, duplicated,
   or drifted from the built package) and for ERP-vs-project-root accuracy, also
   ask for the ERP Flow Inventory export (`ERP_Flow_Inventory_v1.0.1.zip`). Pass
   both exports to `python -m tools.diag health <health zip> <flows zip>`. The
   report then links stalled files to whether their consumer flow is running
   (`CHAIN_CONSUMER_*`), and its "Accuracy against the project roots" section
   compares ERP rows with the source folders (the truth). Tests:
   `tests.test_flow_inventory`.
10. For procurement data quality (PO Lines, vendors, requisitions, PO Tracker
   imports) the same Health Check export is enough: `tools/diag/procurement.py`
   reports dangling lookups, vendor-name variants, non-vendor supplier values,
   repeat imports of one tracker file, and reads the copied tracker workbooks
   with the importer's header rules to tell a blank source cell from a column
   the importer never reads. Tests: `tests.test_diag_procurement`.

## Keeping the project record

- Whenever a package revision fails (local build/test, import, or tenant run),
  or a diagnostic export reports a defect, add or update an entry in
  ERROR LOG.md using its template: cause (Confirmed/Suspected), evidence
  level, and the step not to repeat. Never delete entries; change status
  with a dated note. Update its Prevention rules when a lesson is confirmed.
- The README, CHAT HISTORY.txt and ERROR LOG.md are living records. Do not delete content
  unless it is wrong or an exact duplicate; annotate superseded statements with
  a dated note instead.
- At the end of meaningful work, append a dated (UTC), task-labeled entry to
  CHAT HISTORY.txt: user decisions, work done, evidence/test results, open
  items, and unverified claims. Update the ACTIVE TASK block at the top.
- Never copy credentials, tokens, or unnecessary personal/business data into
  either file.

## Repository layout

- `powershell/` — standalone PowerShell builders and Windows launchers.
- `flows/` — flow definition snapshots (`*.definition.json`) and the
  extensionless Flow 1/Flow 2 builders (`LIve intake flow`,
  `Reconciliation flow`).
- `schema/` — `ERP_Portal_Schema.json` and `ERP_Schema_Reference.md`.
- `samples/` (git-ignored) — private business samples; owner-dropped list
  CSV/workbook exports go in `samples/erp-exports/`.
- `reference/` (git-ignored) — company documents (`company/`) and business
  reference data (`data/`).
- `diagnostics/` (git-ignored) — diagnostic packages (`inbox/`), health and
  pipeline outputs.
- The repository root holds only README.md, CHAT HISTORY.txt, ERROR LOG.md
  and the three Windows worker modules (`review_po_pdfs.py`,
  `po_automation_worker.py`, `document_content.py`). The workers stay at the
  root on purpose: `review_po_pdfs.py` locates `samples/` beside itself, and
  their source is embedded in the Windows installers. Do not leave new files at
  the root.
- `packages/releases/` — generated import ZIPs, latest revision of each package
  only; `packages/archive/` — superseded revisions (never import; some are
  Update donors or test fixtures); `packages/exports/` — retained live-flow
  exports and evidence (build/recovery inputs; preserve them).
- `packages/checklist.md` — fixes still owed on each current release. When a
  fix version is built, move the version it supersedes to `packages/archive/`
  in the same change, repoint donor/fixture paths, and update the checklist
  (its release-file list must match `packages/releases/`). Check with
  `python3 -m unittest tests.test_release_folder`.
- `mockups/` — UI review pages; `docs/` — requirements and design records.
- `tests/` — regression tests, including Power Automate simulators under
  `tests/harness/`.
