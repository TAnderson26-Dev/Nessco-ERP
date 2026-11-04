# ERP Diagnostic Engine — Engineering Design (Phases 1–25)

**Date:** 2026-10-26
**Status:** DRAFT for owner review. Nothing in this document is built,
imported or enabled. Per requirements §52, no Power Automate flow is
generated until this design is reviewed.
**Inputs:**
- [Requirements](./ERP_Diagnostic_Engine_Requirements.md) (original,
  unchanged).
- [Addendum A](./ERP_Diagnostic_Engine_Addendum_A.md) (governs where it
  conflicts).
- [ERP_Schema_Reference.md](../schema/ERP_Schema_Reference.md).
- The README.
- The current builders in `tools/`.

**Evidence labels used here:**
- **[VERIFIED-REPO]:** checked in this repository on 2026-10-26.
- **[VERIFY-TENANT]:** must be confirmed in the tenant before build.
- **[DECISION]:** design choice open to owner review.

---

## Phase 1 — Overall architecture

The engine has three tiers, matching Addendum A §A1:

```
 BUILD TIME (repository)            RUNTIME (tenant)                 ANALYSIS (repository)
 ─────────────────────────          ─────────────────────────        ──────────────────────────
 tools/build_*.py                   Instrumented ERP flows           tools/diag/analyze.py
  + tools/diag/instrument.py  ──►    emit buffered checkpoints  ──►   joins evidence + manifest
  → release ZIP                      DIAG — Export builds        │    → summary.json
  → component manifest ─────────────────────────────────────────┼──► → ai-analysis.md
  → error-code registry              evidence.json + COMPLETE    │    → regression case draft
                                     Worker / PowerShell JSONL ──┘
```

Principles:

1. **Thin runtime, smart repository.** Flows capture observations only.
   Every conclusion is computed by tested repository code.
2. **Static facts are never captured at runtime.** If the builder knows it,
   the manifest records it. The flow stamps only `componentId`,
   `packageVersion` and `buildSha`.
3. **The diagnostic layer must never break the ERP.** Checkpoint writes run
   in their own scope with `runAfter` on all statuses. A diagnostic write
   failure is recorded as `DIAGNOSTIC_ENGINE_HEALTH = FAIL` and never fails
   the business transaction.
4. **Every artifact declares its completeness.** A package without
   `COMPLETE.json` is reported as `INCOMPLETE_PACKAGE`, never analyzed as
   healthy. This reuses the proven Site Inventory pattern [VERIFIED-REPO
   `tools/build_site_inventory_flow.py`].

## Phase 2 — Component dependency model

Initial registry, from the README component table and the builders
[VERIFIED-REPO]. IDs are stable; display names may change.

| Component ID | Name | Package / source | Builder | Depends on → outputs to |
|---|---|---|---|---|
| `SRC-<root>` ×13 | Source project libraries (read-only) | tenant | — | → INTAKE-<root>, RECON |
| `INTAKE-<root>` ×13 | Live intake watchers | `ERP_Intake_<root>_v1.2.0.zip` | `build_document_processors.py` over `build_paired_intake.py` v1.1.1 | SRC → ERP Intake Log, ERP Source Documents, Processing Queue |
| `INTAKE-LEGACY-600000` | Flow 1 (PowerShell-built) | `LIve intake flow` | PowerShell builder | SRC-600000 → Intake Log, Source Documents. **Relationship to INTAKE-600000 [VERIFY-TENANT]: which one is enabled.** |
| `RECON` | Reconciliation (manual) | `ERP_Reconciliation_v1.2.0.zip` | `build_paired_intake.py` + processors overlay | SRC, Reconciliation Control → same as INTAKE |
| `PROC-SETUP` | Processors Setup | `ERP_Processors_Setup_v1.2.0.zip` | `build_document_processors.py` | → ERP schema, staging folders |
| `PROC-DISPATCH` | Processors Dispatch | `ERP_Processors_Dispatch_v1.2.0.zip` | same | Processing Queue → PROC-* |
| `PROC-PR` / `PROC-INVOICE` / `PROC-TRACKER` | Document processors | handoffs v1.2.0, tracker-only v1.2.0 | same / `build_procurement_import_flow.py` | Dispatch → Requisitions, Material Demand, PO Lines, Source Documents |
| `PDF-STAGE` | Procurement PDF staging | `ERP_Procurement_PDF_v1.0.6` | `build_po_automation.py` | SRC PDFs → ERP Staging, PDF Queue |
| `WORKER` | Windows PDF/content worker | `po_automation_worker.py` | — | PDF Queue, Staging → PDF Reviews / Review Lines evidence |
| `PDF-RESULTS` | PDF Results import | `ERP_PDF_Results_v1.2.0.zip` | `build_po_automation.py` | WORKER output → PDF Reviews, Review Lines |
| `OS-TRACKER` | PO Tracker Office Script | `office-scripts/PO-Tracker-Import.ts` | — | tracker workbook → PROC-TRACKER |
| `REPORTING` | Weekly report | v1.2.0 | `build_reporting_flow.py` | ERP lists → ERP Reports |
| `INVENTORY` | Site inventory | v1.0.0 | `build_site_inventory_flow.py` | ERP site → export folder (**reused as schema probe, Phase 8**) |
| `PORTAL-*` | Portal Deploy/Refresh/Maintenance | v1.0.2 | `build_erp_portal.py` | ERP lists → portal pages/support lists |
| `FACELIFT` / `RESTORE` | Site facelift / restore | v1.1.7 (r2 for v1.1.2 backup) | `build_erp_facelift_flow.py`, `build_erp_facelift_restore*.py` | ERP pages/views → backups, journals |

The registry is generated as `packages/manifests/registry.json`; each
manifest contributes its node. Blast radius (§10) is a graph walk in the
analyzer. Unknown edges are recorded as `UNKNOWN`, never assumed.

## Phase 3 — Diagnostic registry

`tools/diag/registry/` (committed, reviewed):

- `components.json`: the generated component registry above.
- `error_codes.json` (**new, Addendum A §A7.2**): every deliberate failure
  code the flows can raise. Each entry records:
  - meaning and component;
  - the expression or action that raises it;
  - likely causes;
  - repository search tokens;
  - the evidence to request.

  Example: `SHAREPOINT_FIELD_VALIDATION_FAILED`, raised today by the
  `int('…')` throw in the Flow 1 builder [VERIFIED-REPO].
- `contracts/*.json`: data contracts (Phase 6).
- `rules/*.json`: business-validation rules for each component (Phase 6).
- `incidents/*.json`: historical incidents used as analyzer regression cases
  (Addendum A §A3.8).

## Phase 4 — Checkpoint architecture

Standard checkpoint IDs follow the requirements §3 sequence. Component-local
checkpoints extend it: `CP-045.PDF_STAGED`, for example.

**Buffered emission (Addendum A §A7.4):**

- Checkpoints accumulate in one array variable, `DiagCheckpoints`.
- A final `DIAG_Finally` scope writes them **once per run**. It runs after
  Succeeded, Failed, Skipped and TimedOut.
- Cost: one or two requests per run instead of one per checkpoint.

Inside parallel `Apply to each` loops, do not append to a shared variable
(the ordering is undefined). Instead:

- each iteration composes its checkpoint;
- a `Select` over the loop outputs collects them after the loop.

Checkpoint record, compact form. Static fields come from the manifest, not
the run:

```json
{"cp":"CP-050","seq":7,"comp":"PROC-PR","ts":"2026-10-26T14:02:03.184Z",
 "cid":"DIAG-20261026-140201-8F74C921","rt":"SUCCEEDED","bv":"FAIL",
 "obs":{"ProjectNumber":null,"SourceRecordKey":"SI_PROJECTS|…"},
 "trunc":false,"err":null}
```

- `seq` orders the records; timestamps are for latency only, never ordering.
- An expected checkpoint that never appears is reported as a `GAP` (§45),
  never as a failure of the next component.

## Phase 5 — Correlation architecture

- **Format:** `DIAG-<yyyyMMdd-HHmmss>-<8 hex>`. The hex comes from
  `guid()`.
- **Mint once** at the entry point (trigger or manual start). Propagate it:
  - in child-flow and HTTP payloads;
  - in the Processing Queue item, via a new optional `CorrelationId` field
    [VERIFY-TENANT add];
  - in the PDF Queue job and the worker's job file.
- **Secondary keys** are captured in every run record:
  - `workflow()?['run']?['name']`, already used in the Portal builder
    [VERIFIED-REPO];
  - `SourceRecordKey`, `SourceEventKey`, item ID and UniqueId, ETag,
    SourceModified, SourceVersion.
- **Joining.** The analyzer never joins on filename or timestamp alone
  (§2). When the correlation ID is missing (pre-instrumentation records), it
  joins on `SourceRecordKey` plus `SourceVersion`. The result is labeled
  `DERIVED`.

## Phase 6 — Data contracts

- **Location:** contracts live in `tools/diag/registry/contracts/`, one per
  edge. Examples: `INTAKE→QUEUE`, `QUEUE→PROC-PR`, `PDF-STAGE→WORKER`.
- **Contents:** each field records its logical name, **exact internal name
  per list**, JSON path, type, required flag, a format regex and an
  allowed-empty flag.
- **Seeded from the schema reference** [VERIFIED-REPO], including the known
  traps:
  - `ProjectNumer` (Intake Log) vs `ProjectNumber` (Source Documents);
  - `FunctionalArea` vs `FunctionArea`;
  - `SourceProjectURL` vs `SourceProjectURL0`;
  - `OUM`, `RequestedDevlieryDate`, `Sourcesystem`;
  - `SourceError`, which some notes call LastError.
- **Runtime vs analyzer checks.** At runtime, flows evaluate only the
  **critical** rules (Release 1: non-empty identity fields and the project
  number format). The analyzer evaluates the full contracts against the
  captured observations and emits the §6 mismatch codes.
- **Business rules.** Example: `ProjectNumber` must match the project-token
  pattern and preserve suffixes (`525004A`, `719001B`). These feed
  `businessValidationStatus` separately from `runtimeStatus` (§1).

## Phase 7 — Field lineage model

- **Tracked fields**, defined in the manifest:
  - `ProjectNumber`, `SourceRecordKey`, `SourceEventKey`;
  - `SourceDocumentURL` / `Source_Link`;
  - `DocumentFamily`, `SourceModified`, `SourceVersion`;
  - and, for PDFs, `ByteLength`, `Sha256`, `Signature`.
- **Capture.** Each checkpoint's `obs` captures the tracked fields present at
  that boundary.
- **Analysis.** The analyzer builds `field-lineage.json`, and for each field
  emits:
  - `FirstMutationCheckpoint`;
  - `MutationType`: `VALUE_LOST`, `VALUE_CHANGED`, `TRUNCATED`,
    `CASE_MISMATCH` and so on;
  - the previous and current values.
- **Expected transformations** are declared in the contract and are not
  mutations. Examples: trimming, or deriving `Source_Link` from
  `{Link}`/path.

## Phase 8 — SharePoint probes

**Reuse the existing Site Inventory flow (Addendum A §A7.5)** [VERIFIED-REPO]:

- It already exports list and field metadata page by page, writes
  `COMPLETE.json` and counts requests.
- The October 20 run (201 JSON files, 33 lists) is the **first schema
  baseline**.

Schema Audit mode = run Inventory, place the export in
`diagnostics/inbox/`, and the analyzer diffs it against:

- (a) the baseline;
- (b) the internal names each manifest expects.

It emits `SHAREPOINT_SCHEMA_MISMATCH` with expected vs actual internal
name, type, required, unique and indexed. No new tenant flow is needed for
Release 1 schema auditing.

**Response-shape validation (§12).** A shared builder helper wraps every
REST `Send an HTTP request` in a guard that checks `body/d/results` or
`body/value` exists. If it doesn't, it raises `RESPONSE_SCHEMA_INVALID`
instead of treating the response as zero records.

## Phase 9 — Connector probes

For each checkpointed connector action, the error-capture scope (Phase 16)
records:

- the action name and connector operation;
- the status and status code;
- the sanitized URI;
- the error code and message;
- start and end times, from `result()`.

The **retry history** (§14) comes from the action's `retryHistory` in
`result()` output, where present [VERIFY-TENANT: field availability per
connector]. If it is absent, the analyzer reports retries as `UNKNOWN`, not
zero.

The analyzer performs HTTP classification (§13).

## Phase 10 — Router diagnostics

The dispatcher and classifier are the routers (`PROC-DISPATCH`, the
document-family classification in intake).

- **Manifest.** It records the ordered rule list: rule ID, expression,
  destination.
- **Runtime.** The flow records only:
  - the input values the rules read;
  - the selected rule ID and destination;
  - whether the fallback was used.
- **Analyzer.** It re-evaluates the declared rules against the recorded
  inputs (in Python, from `tests/classification_cases.py` patterns)
  [VERIFIED-REPO file exists]. It flags rule/destination disagreement as
  `ROUTING_LOGIC_FAILURE`, or as `DEPLOYMENT_DRIFT` if the manifest version
  differs.

## Phase 11 — Concurrency / idempotency (Release 3; data captured from Release 1)

- **Captured from Release 1:** ETag, SourceModified, SourceVersion, run
  start and end, and the trigger concurrency setting from the manifest.
- **Analyzer (Release 2):** detects `OUT_OF_ORDER_WRITE`, `STALE_WRITE` and
  `POSSIBLE_DUPLICATE_PROCESSING` from overlapping records.
- **Replay tests (Release 3):** run only in the diagnostic source library.
- The existing replay detection (`ReplayDetected`, `ReplayCount`) is
  ingested as evidence.

## Phase 12 — Synthetic transaction design (Release 3)

- **Source.** The `ERP Diagnostic Source` library on HOU ERP [DECISION,
  needs owner approval]. Synthetic files go there, **never** in project
  libraries.
- **Watcher.** The diagnostic source library gets its own intake watcher,
  generated by the same builder as the 13 production watchers, so it tests
  the same code path.
- **Tagging.** Records carry `DiagnosticMode = true` and project numbers in
  a reserved range (`DIAG-TEST-###`). Contracts reject that range in
  non-diagnostic destinations.
- **Cleanup.** The analyzer emits a cleanup manifest; a `DIAG — Cleanup` flow
  deletes only items tagged `DiagnosticMode` with a matching correlation ID.

## Phase 13 — Known-good baseline system

A baseline is a frozen set containing:

- the manifests;
- the schema export;
- representative passing run records for each component;
- the latency medians.

Baselines live in `diagnostics/baselines/<date>/` and are private
(git-ignored). A sanitized fingerprint is committed under
`tools/diag/registry/baselines.json`.

**Initial baselines:**
- **Schema:** the October 20 inventory.
- **Release definitions:** the retained ZIPs in `packages/releases/`.
- **Exported live flows:** `packages/exports/`.

`ExpectedChanges.json` (§29) is generated by the builder whenever the
version increments, so intentional changes are not reported as drift.

## Phase 14 — Version / deployment fingerprinting

**Two independent drift checks:**

1. **Runtime stamp vs manifest.** Each run record carries `packageVersion`
   and `buildSha`. A mismatch with the current repository is reported as
   `SOURCE_RUNTIME_MISMATCH` (§40).
2. **Deployed definition vs built definition (Addendum A §A7.3).**
   - The owner exports the live flow ZIP, as already done for
     `packages/exports/`.
   - The analyzer normalizes both definitions, removing connection
     references and GUID noise, and diffs them action by action.
   - This catches hand edits in the designer that a version stamp cannot.
   - Optional future: read definitions via the Power Automate Management
     connector [VERIFY-TENANT: connector permitted by DLP/IT].

## Phase 15 — Diagnostic JSON schema

JSON Schemas live in `tools/diag/schemas/` (draft 2020-12):

- `checkpoint.schema.json`;
- `run-record.schema.json`;
- `evidence-package.schema.json`;
- `manifest.schema.json`;
- `summary.schema.json`;
- `error-code.schema.json`.

Every file carries `diagnosticSchemaVersion`. The analyzer refuses unknown
major versions, reporting `SCHEMA_VERSION_MISMATCH`, and never guesses.

**Truncation rule (Addendum A §A7.7):**
- Any captured value longer than its limit is cut.
- It is stored with `truncated: true`, its original length, and a SHA-256
  of the full value where computable.
- The existing `take(…,50000)` captures [VERIFIED-REPO] adopt this shape.

## Phase 16 — Power Automate modular flow architecture

**Shared instrumentation library (Addendum A §A7.1):**

`tools/diag/instrument.py` is imported by every builder. Today each builder
defines its own helpers [VERIFIED-REPO], so instrumentation would drift.
The library provides:

- `diag_init()`: mints the correlation ID and initializes `DiagCheckpoints`.
- `checkpoint(cp, observed_fields)`: an `AppendToArrayVariable`, or the
  per-iteration compose used inside loops.
- `guarded(scope)`: wraps business actions as Try / Catch / Finally. The
  Catch captures `result('Try')`, filtered to failed actions.
- `assert_(code, condition)`: the standard assertion. It replaces ad hoc
  `int('CODE')` throws with a Compose named `ASSERT_<CODE>`, which fails
  with the registered code and an `obs` payload.
- `diag_finally()`: one run-record write and one evidence write, running
  after all statuses.

**Flow-side diagnostic components** (trimmed per Addendum A §A1):

| Flow | Release | Purpose |
|---|---|---|
| `DIAG — Export` | 1 | Manual. Input: a correlation ID, or a component plus time window. Gathers run records, evidence files, queue/state snapshots and the matching Intake Log / Import Runs / Exceptions rows into one folder, plus `COMPLETE.json`. |
| `DIAG — Self-Test` | 1 | Manual. Checks each step and reports `DIAGNOSTIC_ENGINE_HEALTH` (§44) separately: can write a run record, can write evidence, can read each instrumented list, can run the response-shape guard. |
| `DIAG — Readback` (child) | 2 | Write, readback, compare for critical writes (§19–§20). |
| `DIAG — Cleanup` | 3 | Removes synthetic records only. |

**Conformance tests** (`tests/test_diag_conformance.py`) fail the build if
any instrumented flow:

- lacks `diag_init` or `diag_finally`;
- has a business scope that isn't guarded;
- has a run-after of the Finally scope that misses a status;
- raises an assertion code that is not in `error_codes.json`.

## Phase 17 — AI package generation

`DIAG — Export` produces the **raw** package:

```
DiagnosticExport_<cid-or-window>/
  evidence.json          run records + checkpoints + captured errors
  state.json             cursors, locks, queue counts, last-success per component
  rows/                  matching Intake Log, Import Runs, Exceptions, Queue rows
  attachments/           worker JSONL logs, PowerShell transcripts (owner-added)
  COMPLETE.json          counts + request totals; absence ⇒ INCOMPLETE_PACKAGE
```

`python -m tools.diag analyze diagnostics/inbox/<package>` expands it into
the §36 layout:

- `summary.json`, `timeline.json`, `field-lineage.json`, `contracts.json`;
- `differences.json`, `coverage.json`, `changes-from-baseline.json`;
- `repository-map.json`, `regression-test.json`;
- `ai-analysis.md` (§50 structure), plus the §49 human summary printed to
  the terminal.

## Phase 18 — Repository mapping strategy

Every manifest node lists:

- the builder path;
- generated artifact paths;
- tests that cover it;
- search tokens: action names, internal names, error codes.

`repository-map.json` for a failure includes only the nodes in the failure
boundary and their direct dependencies, so a fix starts from a few files.
Paths that can't be determined are reported as search tokens with
`UNKNOWN` path (§39).

## Phase 19 — Regression-test architecture

- **Analyzer regressions.** `tests/fixtures/diagnostics/<incident>/` holds
  sanitized packages. `tests/test_diag_incidents.py` asserts the analyzer
  reproduces the recorded diagnosis.
- **Seed incidents** (Addendum A §A3.8), reconstructed from README and
  history evidence and labeled `RECONSTRUCTED`:
  - corrupted PDFs: `CONTENT_SIGNATURE_INVALID` at `CP-045.PDF_STAGED`;
  - the facelift v1.1.2 partial apply;
  - the v1.1.7 ownership safe stop: expected `WARN`/`SAFE_STOP`, not a
    defect;
  - the Flow 1 `Source_Link` failure.
- **Defect regressions.** For each confirmed defect, a builder-level test is
  added next to the existing suites (`tests/test_flow1_intake.py` and
  others) and run through the existing simulators in `tests/harness/`
  where applicable.

## Phase 20 — Security / sanitization

- **The analyzer sanitizes on import, not the flow.** Flows already avoid
  secrets; the analyzer adds defense in depth before anything is written
  to fixtures.
- **Default policy** in `tools/diag/sanitize_policy.json`:
  - **REDACT:** authorization headers, tokens, SAS parameters (`sig=`,
    `se=`, `sp=`), passwords, connection IDs.
  - **HASH:** person names, emails, user IDs (`SourceEditor*`), supplier
    contacts.
  - **ALLOW:** project numbers, internal names, GUIDs of lists and fields,
    error codes.
- **Storage.** `/diagnostics/` is git-ignored (done 2026-10-26). Only
  sanitized fixtures are committed, after an explicit analyzer scan that
  fails on any REDACT-class pattern.

## Phase 21 — Performance / request-cost strategy

| Level | Extra requests per run | When |
|---|---|---|
| L0 Off | 0 | emergency disable via a config value |
| **L1 Production (default)** | **1 run record** on WARN/FAIL; **0** on PASS. Successful runs are already recorded in Intake Log / Import Runs. | always |
| L2 Deep | 1 run record + 1 evidence file, every run; observations at every checkpoint | per component, time-boxed, while investigating |
| L3 Synthetic | L2 + readback + replay | diagnostic source only |

- **Switching levels.** The level is read once per run from a
  `ERP Diagnostic Config` list item [DECISION; one extra read]. An
  alternative is an environment variable, if solutions are used
  [VERIFY-TENANT].
- **Variables cost nothing.** Building checkpoints in variables makes no
  connector requests; only the final writes count.

## Phase 22 — Example diagnostic package (abridged)

**Illustrative only.** The byte counts, signature and versions below are
invented to show the shape of the output. The real October 20 incident
recorded "incorrect byte counts and binary-to-text corruption" without
these specific values.

```json
// summary.json  (generated by analyzer)
{
  "overallStatus": "FAIL",
  "runtimeStatus": "SUCCEEDED",
  "businessValidationStatus": "FAILED",
  "lastKnownGoodCheckpoint": "CP-040",
  "firstKnownBadCheckpoint": "CP-045.PDF_STAGED",
  "failureBoundary": "PDF-STAGE",
  "rootCauseClassification": "CONTENT_SIGNATURE_INVALID",
  "evidence": [
    {"tag":"OBSERVED","fact":"Source ByteLength 182344, staged ByteLength 331876"},
    {"tag":"OBSERVED","fact":"Staged signature 'JVBERi0' (base64 text), expected '%PDF-'"},
    {"tag":"DERIVED","fact":"Mutation between CP-040 and CP-045"},
    {"tag":"INFERRED","fact":"Upload action wrote base64 string instead of binary content"}
  ],
  "missingEvidence": ["Upload action raw inputs"],
  "drift": {"runtime":"1.0.5","repository":"1.0.6","result":"SOURCE_RUNTIME_MISMATCH"},
  "repositorySearchTargets": ["tools/build_po_automation.py","CreateFile","base64ToBinary"],
  "recommendedNextActions": ["Confirm deployed version; v1.0.6 contains binary-safe upload"]
}
```

## Phase 23 — Example failure investigation (Flow 1 `Source_Link`)

**What was observed on 2026-10-26, without the engine:**
- Screenshots showed `Source_Link` failing.
- The builder composes `Source_Link` as
  `coalesce(triggerOutputs()?['body/{Link}'],'')` [VERIFIED-REPO
  `LIve intake flow`].
- The invalid `int(...)` guard pattern exists in the same builder.
- The diagnosis stalled waiting for the raw output values.

**With Release 1:**
1. The run record is written by `diag_finally()` on FAIL.
2. It includes `obs.SourceLinkRaw`, `obs.SourceLinkGuidCandidate` and the
   failed action's error from `result()`.
3. The analyzer shows `CP-020 INTAKE_INPUT_VALIDATED` as FAIL, with
   `MISSING_VALUE` / `FORMAT_MISMATCH` on the link and the exact registered
   error code.
4. It points to `LIve intake flow` near `Source_Link` and to the registry
   entry for the assertion.

> **Note (2026-10-26, Release 0):** `LIve intake flow` is the older v1.0.7A
> builder, where `Source_Link` is a plain `coalesce`. The current builder,
> `powershell/ERP Live Intake.ps1` (v1.0.8), guards `Source_Link` with
> `int('SOURCE_FILE_GUID_NOT_RESOLVED')`; the October 13 failure came from the
> earlier guard `int('SOURCE_DOCUMENT_URL_TOO_LONG_WITHOUT_VERIFIED_GUID')`.
> The analyzer already lists both as candidate codes for an uncaptured
> `int()` stop at `Source_Link` (fixture `flow1-source-link`).
5. The owner's only action is running `DIAG — Export` and dropping the ZIP
   in the inbox.

## Phase 24 — How the assistant consumes the package

This is recorded in `.github/copilot-instructions.md` once Release 0 ships.

1. Run `python -m tools.diag analyze diagnostics/inbox/<package>`.
2. Read `summary.json`, then `ai-analysis.md`. Check `drift` first; if the
   result is `SOURCE_RUNTIME_MISMATCH`, resolve the deployed version before
   changing code.
3. Open only the `repository-map.json` targets for the failure boundary.
4. Treat `INFERRED` items as hypotheses; confirm them against code or
   tests.
5. Make the smallest fix.
6. Add a regression case: a sanitized fixture plus a builder test.
7. Rebuild; run the conformance, incident and component tests.
8. Record the incident in CHAT HISTORY.txt and the README work log. A local
   pass is **not** tenant acceptance; the owner's rerun with a new export
   closes the loop.

## Phase 25 — Implementation sequence

| Step | Release | Tenant change? | Deliverable |
|---|---|---|---|
| 1 | 0 | No | `tools/diag/` skeleton: schemas, registry, sanitize policy, `analyze` CLI |
| 2 | 0 | No | Manifest generation added to all builders; `registry.json`; error-code registry seeded from existing assertions |
| 3 | 0 | No | Deployed-vs-built definition diff (works on existing `packages/exports/`) |
| 4 | 0 | No | Inventory-based schema audit against the Oct 20 baseline |
| 5 | 0 | No | Seed incident fixtures + incident tests; interim manual-capture template; update copilot instructions |
| 6 | 1 | **Yes (approval)** | Create `ERP Diagnostic Runs` list, `ERP Diagnostics` library, `ERP Diagnostic Config` item on HOU ERP only |
| 7 | 1 | Yes | `instrument.py` + conformance tests; instrument **one** pilot component first: `INTAKE-600000` / Flow 1 (currently failing) |
| 8 | 1 | Yes | `DIAG — Export`, `DIAG — Self-Test`; owner runs Self-Test, then an Export on a real failure |
| 9 | 1 | Yes | Roll instrumentation to PDF-STAGE + WORKER (integrity checkpoints), then Dispatch/processors, then remaining components |
| 10 | 2 | Yes | Readback/pre-post state, baselines, expected-change manifests |
| 11 | 3 | Yes | Diagnostic source library, synthetic transactions, replay tests, canary |

Every step follows the README change-control gates. Release 0 delivers
value immediately (drift diffs, schema audits, incident replay) with zero
tenant risk.

> **As built (2026-10-26):** steps 1–5 are done; see *Release 0 — as built*
> below. Step 2 differs from the table: per Decision 6, manifests are generated
> from the release ZIPs (`python -m tools.diag manifest`), not by editing the
> builders, and the component registry is `tools/diag/registry/components.json`
> rather than `registry.json`.

## Decisions (2026-10-26, delegated by owner)

The owner gave the assistant design autonomy: "I want you to have autonomy in
the design ... If you have suggestions, I lean on your expertise." The open
questions are resolved as follows. Tenant creation and imports still follow
the README change-control gates; the owner performs all tenant actions.

1. **Diagnostic lists (Release 1):** create on HOU ERP only:
   - `ERP Diagnostic Runs` (list);
   - `ERP Diagnostics` (library);
   - `ERP Diagnostic Config` (list).

   `ERP Diagnostic Source` is added in Release 3. A generated Setup flow will
   create them, with an install checklist for the owner.
2. **Retention:**
   - run records: 90 days;
   - evidence packages: 30 days;
   - baselines: until superseded.

   Pruning is done by `DIAG — Self-Test` and touches diagnostic lists only.
3. **Default level:** L1. A run record is written only on WARN or FAIL;
   L2 is enabled per component while investigating.
4. **Pilot component:** this is a tenant fact, not a design choice. Which
   600000 intake variant is enabled must be read from the tenant. The design
   no longer depends on it:
   - Release 0 analyzes both variants offline.
   - Release 1 instruments the variant the owner confirms is live at the
     time of import.
5. **Power Automate Management connector:** not required. Definition drift
   uses owner-exported ZIPs. The connector remains an optional future
   enhancement if IT permits it.
6. **Manifest generation:** generated from the built release ZIPs by
   `python -m tools.diag manifest`, instead of editing all 11 builders.
   - It works for historical ZIPs too.
   - It cannot disagree with what was actually packaged.
   - Builder provenance comes from a mapping in the component registry.

## Release 0 — as built (2026-10-26)

Repository-only; no tenant changes. Package `tools/diag/` (engine 0.1.0,
`diagnosticSchemaVersion` 1.0), run as `python -m tools.diag <command>`:

| Command | Does | Phase |
|---|---|---|
| `manifest <zip…> [--out packages/manifests]` | Per-flow data access (lists, fields written, `$filter`s), stops in all three idioms (`int('…')` literal, readable `PORTAL STOP:` Compose, Terminate), `NON_ERP_SITE_WRITE` warnings | 3, Decision 6 |
| `flow-diff <built.zip> <export.zip>` | Deployed vs built definition after normalizing connection names, metadata and empty `runAfter` | 14 |
| `schema-baseline <inventory.zip>` / `schema-audit <inventory.zip> [package.zip…] [--check-packages]` | Schema-only baseline (never opens `*-items-*` files); compares inventories and checks every ERP-site field a package writes | 7 |
| `error-codes [zip…]` | Refreshes `registry/error_codes.json` from builder sources and packages; hand-written `meaning`, `operatorAction`, `safeStop`, `rootCauseClass`, `actions` survive regeneration | 3 |
| `analyze <folder|zip> [--out …]` | Timeline, last-known-good / first-known-bad, gaps, field lineage (`VALUE_LOST`, `TRUNCATED`, `ENCODING_DIFFERENCE`, `CASE_MISMATCH`, …), PDF content checks, outcome `PASS`/`SAFE_STOP`/`PARTIAL_APPLY`/`DEFECT`/`UNKNOWN`, version drift; writes `summary.json`, `ai-analysis.md` (§50), `human-summary.txt` (§49) and supporting JSON | 17, 18 |

Design choices made while building (assistant, under the delegated authority):

- **Outcome before class.** Every run first gets an outcome. A deliberate stop
  with no writes is `SAFE_STOP` (overall `WARN`), the same stop after writes is
  `PARTIAL_APPLY`, and the recommended action then forbids a blind rerun.
- **Uncaptured `int()` stops.** Power Automate's message hides the stop text.
  The analyzer reports `DELIBERATE_GUARD_CODE_NOT_CAPTURED` and lists candidate
  codes from the builder lines around the action's definition plus registry
  entries linked to that action (`actions`), tagged `INFERRED`.
- **Content checks accept outcome-only facts.** When only "signature invalid"
  or "byte count differs" was recorded (as on October 20), fixtures use
  `SignatureValid: false` / `ByteCountMatches: false` instead of inventing bytes.
- **Fixtures carry `expected.json`** (the recorded diagnosis) and
  `reconstructionSources`; `tests/test_diag_incidents.py` asserts both and runs
  the sanitizer gate.
- **Schemas** in `tools/diag/schemas/` describe the formats the code emits;
  `tests/test_diag_tools.py` validates fixtures, analyzer summaries, the
  registry and generated manifests against them (skipped if `jsonschema` is
  absent). All 43 local release/export ZIP manifests validate.
- **Manual capture** until Release 1:
  [ERP_Diagnostic_Manual_Capture.md](./ERP_Diagnostic_Manual_Capture.md).

First finding from the schema audit [VERIFIED-REPO against the October 20
inventory]: Site Pages `Description` is `ReadOnlyField: true`, yet four
packages write it directly (Portal Deploy `Write_Page`; facelift v1.1.7
`Write_Workspace_Canvas_With_Description` and `Keep_Workspace_Description_Update`;
Restore r2/v1.1.7 `Write_Restore_Page_With_Description` and
`Restore_Page_Description_Update`). This matches the October 23 r2 run that
restored Overview except its Description. Whether the tenant ignores or rejects
these writes is [VERIFY-TENANT].

*Note 2026-11-02:* the r2 run outcome and package logic suggest the MERGE that
includes Description was accepted, and SharePoint then replaced the value after
publish. This is a `DERIVED` reading; no action output was kept. The options
for the owner are in `packages/checklist.md` item 10.

*Correction 2026-11-02 16:34 UTC:* the successful final r2 run does not prove
that the Description MERGE executed. `Restore_Changed_Page` ignores
Description and can skip the page write/publish on an already-restored page.
Without action-level output, acceptance of that write remains `INFERRED`,
not a confirmed result. The checklist now states this limitation.

### Release 0.1 — whole-system intake and pipeline map (2026-10-26)

Owner requirement (2026-10-26): the engine must **not** be limited to the
failed run; it must see intakes → processors → routers → list logic.

- **`tools/diag/pipeline.py` / `python -m tools.diag pipeline`** maps every
  flow in the latest package of each component: list targets (GUID URIs
  including `concat` with doubled quotes, `getbytitle`, `Source_Contract`,
  entity-type and URL names, runtime-resolved lists), fields written with
  their value expressions (following Compose-built bodies), fields read and
  filtered, triggers, named routes (`Route_*`) and the fields they test,
  value derivation one or two steps back (variables and Composes), and
  hand-offs (A writes list L, B reads or is triggered by L). Static findings:
  `FIELD_NOT_IN_SCHEMA`, `READONLY_FIELD_WRITE`, `READ_FIELD_NOT_IN_SCHEMA`,
  `LIST_NOT_IN_BASELINE`, `CONSUMED_NOT_PRODUCED`, `SHARED_FIELD_WRITERS`.
  Snapshot: [ERP_Pipeline_Map.md](./ERP_Pipeline_Map.md) (regenerate after
  builds; `pipeline.json` stays in git-ignored `diagnostics/pipeline/`).
- **`tools/diag/ingest.py`** takes in everything in an evidence package:
  list rows (`records` in evidence.json, `records/*.csv|*.json`), deployed
  export ZIPs (auto `flow-diff` against the built package), site inventories
  (auto `schema-audit`), and an inventory of every other file.
- **`analyze`** adds `pipelineContext` (upstream/downstream, lists touched,
  field producers/consumers, routes, nearby static findings),
  `recordFindings`, `deployedExports`, `siteInventories`, `attachments`.
  When no run pins the failure but rows show a value lost between two lists,
  the outcome is `DEFECT` / `RECORD_VALUE_LOST` / `METADATA_LOSS`, with the
  writing action as `failedAction`. `--pipeline auto|none|<pipeline.json>`.
- Chain order of rows: evidence `chain`, else numbered file names, else
  pipeline hand-off depth; otherwise a coverage gap is reported.

First run against the 27 latest packages (44 flows) [VERIFIED-REPO]: 1,465
data operations; all but runtime-only file paths and `__next` paging resolve
to a list, the web, or a named runtime-resolved list. Findings:

- `FIELD_NOT_IN_SCHEMA` (6): intake v1.2.0, PROC-HANDOFFS and RECON write the
  ERP Intake Log `SourceEditor*` fields, which are absent from the October 20
  baseline and are provisioned only by the prepared paired Setup v1.1.0.
  Deployment-order risk: Setup must run before those flows [VERIFY-TENANT].
- `LIST_NOT_IN_BASELINE` (9): ERP Processing Queue, ERP Invoices, ERP
  Document Register, the ERP Portal Audit/Control/Maintenance/Metrics/Modules
  lists, and GUID `5c747d95…` (INVOICE_ID in `build_paired_intake.py`;
  possibly ERP Invoices, unproven). A fresh Site Inventory would close this.
- `READONLY_FIELD_WRITE`: Site Pages `Description` (independently reproduces
  the finding above).
- No package writes outside the ERP site.

## Open questions for the owner (superseded by Decisions above)

1. Approve creating, on HOU ERP only:
   - `ERP Diagnostic Runs` (list);
   - `ERP Diagnostics` (library);
   - `ERP Diagnostic Config` (list).
   The `ERP Diagnostic Source` library would follow later, for Release 3.
2. Retention. Suggested: run records 90 days; evidence packages 30 days;
   baselines kept until superseded.
3. Default level. L1 (record only WARN/FAIL) is recommended.
4. Which Flow 1 variant is enabled for 600000: the PowerShell-built Flow 1
   or `ERP_Intake_600000_v1.2.0` [VERIFY-TENANT]? This decides the pilot
   component.
5. Is the Power Automate Management connector permitted? It is optional,
   for automatic definition-drift checks.

## Release 1a — ERP Health Check flow (as built, 2026-10-26)

Owner request (2026-10-26): an in-tenant flow that diagnoses the SharePoint
site and the other flows, "most robust, most information possible". The owner
declared ERP data expendable (alpha), which permits full ERP record export and
write probes on ERP lists. Source sites stay read-only.

**Flow** (`tools/build_health_check_flow.py` →
`packages/releases/ERP_Health_Check_v1.0.0.zip`, plus the self-contained
installer `powershell/ERP Health Check.ps1`). It is manual-only, concurrency 1,
uses the SharePoint connector only, and has a new flow identity. It writes one
folder, `ERP Staging/ERP-Health-<yyyyMMddTHHmmssZ>-<run>/`:

| File | Content |
|---|---|
| `START.json` | schema `ERP-HEALTH-CHECK-1`, run id, version |
| `site-web/currentuser/permissions/timezone-1.json` | site and account context |
| `lists-1.json` | every list (catalog) |
| `<listId>-fields-N.json` | every list's schema |
| `<listId>-items-N.json` | every row of every visible ERP list (not Site Pages, not ERP Staging) |
| `source-<libId>-list.json`, `source-<libId>-items-N.json` | metadata of every item in the 13 approved source libraries (GET only; no file content) |
| `probe-results.json` | per visible generic list: create → read back → update → recycle a `DIAG-PROBE-<run>` item |
| `errors.json` | every failed read/save, `NOT_READ` budget/unsafe-URL stops, page limits |
| `COMPLETE.json` | `COMPLETE` or `COMPLETE_WITH_ERRORS`, counts, connector requests used |

Robustness: every top-level step runs after Succeeded/Failed/TimedOut/Skipped,
so one failure never stops the export; failures are recorded in `errors.json`.
`COMPLETE.json` (not the run colour) is authoritative. A request budget of 996
stops paging before the 1,000-action guard; a typical run is about 270
connector requests. No flow is triggered by ERP list items (11 manual, 26
source-file, 7 recurrence triggers), so probe items start no flows.

**Analyzer** (`tools/diag/health.py`, `python -m tools.diag health
<folder|zip>`) writes `health-report.md` and `summary.json`:
- export completeness and errors; item rows vs `ItemCount`;
- live schema vs baseline, and fields/lists the flows write that are missing
  live (`FIELD_WRITTEN_NOT_IN_LIVE_SCHEMA`, `FLOW_LIST_MISSING_LIVE`);
- probe failures and leftover probe items;
- status values: failed (with top error texts) and stuck waiting/pending items;
- fields the flows write that are empty on every row (`FIELD_NEVER_FILLED`);
- **source → list chain**: each source file is matched to ERP rows by GUID or
  path; reports files never intaken and files that reached only the intake /
  queue lists (`STALLED_BEFORE_TARGET_LISTS`), per library, with each list's
  status/error for examples;
- PO Tracker: newest `PO Tracker*.xlsx` per folder vs the latest ERP Import
  Runs record (`TRACKER_NEWER_THAN_IMPORT`) and age (`TRACKER_NOT_UPDATED`);
- list activity table.

**Decision: no flow run history in Release 1a.** The Power Automate
Management connector has no run-history action. Run history exists only in the
Dataverse `flowrun` table (Premium, solution-aware flows only, 28-day TTL).
Run evidence therefore comes from the ERP lists the flows write (Intake Log,
Processing Queue, Import Runs/Exceptions, PDF Queue). The owner may add
portal run-history CSV exports to an evidence package; `ingest` takes in any file.

**Not built:** an end-to-end canary through the chain. The chain starts from
source-library file triggers, and synthetic files are never placed in source
libraries (Addendum A).

**Unverified in the tenant:** REST `recycle()` on ERP lists, and the
`actions()` error output of failed reads. Tests: `tests/test_health_check.py`
(flow, simulator) and `tests/test_diag_health.py` (analyzer, CLI, simulator
round trip). A local pass is not live acceptance.

## Release 1b — Flow Inventory and fidelity (as built, 2026-10-26)

Owner request: give the assistant real "eyes" into how the site *and its flows*
actually run, and show whether the ERP data matches the project roots.

**ERP Flow Inventory flow** (`tools/build_flow_inventory_flow.py`,
`packages/releases/ERP_Flow_Inventory_v1.0.0.zip`,
`powershell/ERP Flow Inventory.ps1`, schema `ERP-FLOW-INVENTORY-1`):

- A manual flow (concurrency 1). It uses only the **read** operations of the Power Automate
  Management connector: `ListUserEnvironments`, `ListMyFlows`,
  `ListFlowsInEnvironment_V2`, `AdminGetFlow`. The builder raises for any other
  operation. No flow is changed, started or stopped, and nothing is read from or
  written to the source site.
- It writes `ERP Staging/ERP-Flows-<time>-<run>/` containing START, environments,
  `flows-<env>` (state, connections, trigger/action summary, estimated
  suspension), `admin-flows-<env>` (all users' flows, environment admin only),
  `definition-<flowId>` (full deployed definition, environment admin only;
  after the first refusal it stops trying and records one
  `DEFINITIONS_NOT_AVAILABLE`), errors and COMPLETE.
- It is a separate flow from the Health Check because the hand-built Power
  Automate Management connection reference is **unverified at import**; if it
  fails, the Health Check is unaffected.

**Analyzer** `tools/diag/flows.py`:

- **Identifies each deployed flow.** It matches by display name or by action
  fingerprint against every built and exported package; flows bundled in
  Processor Handoffs map to their own component.
- **Version tag.** With a full definition it diffs against each candidate
  (`DERIVED`, exact or N changes); otherwise it compares the summary
  fingerprint (`INFERRED`).
- **Findings:** `FLOW_SUSPENDED`, `FLOW_SUSPENSION_PENDING`,
  `DUPLICATE_ACTIVE_FLOWS`, `SAME_SOURCE_TRIGGER`,
  `DEPLOYED_DEFINITION_DRIFT`, `UNMAPPED_FLOW`, `COMPONENT_NOT_DEPLOYED`
  (automatic components only), `OLDER_VERSION_RUNNING` and `EXPORT_*`.
- **What deployed definitions read and write**, mapped with the pipeline
  resolver.
- **`link_chain`.** For each `STALLED_BEFORE_TARGET_LISTS` it names the
  components that read the holding list and write onward lists. It reports
  `CHAIN_CONSUMER_NOT_RUNNING` (DEFECT) when none of them is started, or
  `CHAIN_CONSUMER_RUNNING` (WARN) when one is started but files still stall.

**Fidelity** (`health.check_fidelity`). The source project-root folder is the
truth. Rows linked to a source file are checked for:

- project number (`PROJECT_MISMATCH`, `PROJECT_MISSING`; lookups resolve through
  ERP Projects);
- file name (`FILE_NAME_MISMATCH`);
- capture time (`STALE_RECORD`);
- vanished source paths in fully read libraries (`ORPHAN_RECORD`);
- duplicate rows;
- the project register in both directions (`PROJECT_FOLDER_NOT_IN_ERP`,
  `ERP_PROJECT_NOT_IN_ROOTS`).

The report adds an accuracy table per list.

**CLI.** `python -m tools.diag health <export> [<export> ...]` detects each export's
schema. One download of `ERP Staging` that contains both runs also works.
When both are present, it links them and appends the flow report.

**Limits:**

- There is still no run history.
- `ListMyFlows` sees only flows the run account created. Use the account that
  owns the ERP flows, or an environment admin.
- The `AdminGetFlow` body shape (`properties.definition`) is assumed.
- Tests: `tests/test_flow_inventory.py` and `tests/test_diag_health.py`. A local
  pass is not live acceptance.

## Release 1c — procurement data quality and tracker content (as built, 2026-10-26)

Trigger: the Operations Reports W42/W44 showed problems the engine could not
yet explain. These were vendor-name variants splitting totals, non-vendor
supplier values, requisitions pointing at deleted projects, "Current" imports
re-reading one tracker file, and 258 of 260 outstanding lines with no due date.
The owner chose to extend the Health Check flow, not to supply the tracker by
hand.

**Health Check v1.1.0** (`tools/build_health_check_flow.py`; supersedes v1.0.0,
which was never imported):

- While paging each source library, rows named `PO Tracker*.xlsx` are kept.
- `trackers.json` lists all of them, newest first.
- The newest 30 are read with `GetFileContentByPath` on the source site, which
  is a read. They are written with `CreateFile` into the export folder as
  `tracker-<uniqueId>.xlsx`. This is the binary-safe pattern already used by
  PO automation; an HTTP request body is a string.
- Trackers beyond the limit, failed reads and an exhausted budget are recorded
  in `errors.json`.
- `COMPLETE.json` adds `trackersFound`.

**Analyzer** `tools/diag/procurement.py`, run by `python -m tools.diag health`.
Field names are taken from the importer's `LIST_SCHEMA`. Lookup targets are
taken from the exported field schema (`LookupList`).

- `LOOKUP_TARGET_MISSING` (DEFECT): any lookup value, in any list, whose
  target record does not exist. Example: requisitions left pointing at the
  deleted 625003-100 / 625003-097 projects.
- `VENDOR_NAME_VARIANT` (WARN): Supplier values that are the same letters, a
  prefix (at least 3 characters) or a token abbreviation of each other, with
  the lines and commitment of each spelling.
- `SUPPLIER_NOT_A_VENDOR`: status words, `GR`, parenthesised or numeric values.
- `SUPPLIER_BLANK`.
- `IMPORT_REREADS_SAME_FILE` (INFO): successful runs that re-read one file and
  changed nothing.
- `IMPORTED_FILE_NOT_NEWEST_TRACKER` (WARN).
- **Tracker content**, using the importer's own rules: the first sheet with
  `Status` + `PO Number` headers; a line has a part, description or qty.
  - Fill rate is reported per column.
  - `TRACKER_DATE_COLUMN_NOT_IMPORTED`: e.g. ETA is filled while `Due Date` is
    not.
  - `TRACKER_DUE_DATES_BLANK_IN_SOURCE`: a data-entry gap, not a defect.
  - `DUE_DATE_DROPPED_BY_IMPORT` (DEFECT): the source has dates but the ERP
    does not.
  - Also: `TRACKER_DUE_COLUMN_MISSING`, `TRACKER_SHEET_NOT_IMPORTED`,
    `TRACKER_LINES_DIFFER_FROM_ERP`, `TRACKER_HEADER_NOT_FOUND`,
    `TRACKER_CONTENT_UNREADABLE`.
- The report adds PO Tracker imports, Tracker content, Suppliers and Lookups
  sections.

Checked against the owner's PO Lines CSV, the vendor rules found exactly the
report's variant pairs and non-vendor values ("Shipped" 78,760.00; "GR";
"(Leviton)"). "GR" is not merged with Graybar.

**Unverified:**

- Whether `GetFileContentByPath` → `CreateFile` with the ERP Staging folder path
  behaves the same as it does in PO automation.
- Whether 30 trackers fit the request budget alongside a full export.

Tests: `tests/test_health_check.py`, which adds tracker-copy and limit tests,
and `tests/test_diag_procurement.py`. A local pass is not live acceptance.
