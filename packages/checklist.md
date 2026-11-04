# Release fix checklist

Last updated: 2026-11-03 19:30 UTC (partial Site Inventory PAGES export read: template changes listed, Restore would stop on the new homepage; export incomplete, ERR-0063). Previous: 18:45 UTC (Facelift v1.1.10 restored and applied, owner-reported; live defects ERR-0058 to ERR-0061; site template applied to HOU ERP, ERR-0062; owner chose a template-style redesign).

This file lists the fixes still owed on the **current release versions** in
[releases/](./releases/). Sources: [ERROR LOG.md](../ERROR%20LOG.md), the
2026-11-02 offline release audit (`diagnostics/audit-20261102/`, git-ignored),
the deploy steps in [README.md](../README.md) and the 2026-W45 Operations Report.

How to read it:

- **Owner** steps happen in the tenant: import, run, export, screenshot.
  **Assistant** steps are offline: build, test, records. The assistant takes no
  tenant actions.
- Tick a box only when the step is done at the level it names. Built is not
  deployed, and deployed is not accepted (Prevention rule 27).
- Status words: **Open**, **Needs evidence**, **Built, not deployed**,
  **Fixed locally**, **Resolved** (tenant evidence only).
- Source libraries stay read-only. No blind reruns, status resets or deletes.

**Six-task status, corrected 2026-11-02:** the release gate, Reconciliation
rotation, Health request budget, saved-intake comparison and facelift options
are delivered offline. The Portal task is only partly complete: its installer
is fixed, but readiness-label changes are not implemented. The owner selected
item 9 option A: wait for Dispatch v1.2.2 acceptance, then build Portal v1.0.3
once. Facelift options are analysis, not a deployed facelift.

**Shipping review, 17:16 UTC:** the owner supplied a successful Dispatch
v1.2.2 run screenshot; actual processing outputs still need acceptance.
Facelift v1.1.7 now has a confirmed local binding blocker (ERR-0052).
Do not apply it. A new version is needed regardless of Description option.

**18:07 update:** v1.1.8 Facelift/Restore and the versioned review bundle are
built and locally verified; v1.1.7 and the unversioned bundle are archived.
Owner chose Description B, base UI before later owner styling, and the public
hero for testing only. Last loaded Restore remains r2. Next is native-preview
review and owner-run v1.1.8 Preflight, not Apply. Portal's deferred timing is unchanged.

**November 2–3 update (supersedes the 18:07 next step):** the owner ran the
v1.1.8 Preflight (passed, no site change), then Apply. Apply stopped at
`Migrated_Canvas_Mismatch` on ERP-Overview.aspx after writes (ERR-0056): the
site is partly changed and still locked by that run. v1.1.9 Facelift, Restore
and review bundle are built and locally verified; the v1.1.8 trio is archived.
Next: restore from the v1.1.8 backup with Restore v1.1.9 (item 10). Do not
rerun the Facelift or clear the lock.

**November 3, 15:05 UTC update (supersedes the v1.1.9 next step):** v1.1.10
Facelift, Restore and review bundle replace v1.1.9, which is archived and was
never imported. v1.1.10 also treats every way SharePoint may spell an
apostrophe as the same, and four privacy pages no longer have one (ERR-0056
open risk). Next: restore from the v1.1.8 backup with Restore v1.1.10, then
v1.1.10 Preflight and Apply (item 10). Do not rerun v1.1.8 or v1.1.9 or
clear the lock.

## Archive rule

Owner rule, 2026-11-02: "after a release version is superseded by its fix, move
it into archive".

When a fix version is built:

1. Build it under a new version (for example `v1.2.3` or `-r1`). Never rebuild
   under a version already used in `releases/` or `archive/` (Prevention
   rule 25).
2. Run its tests and `python -m tools.diag release-gate <new ZIP>` (ERR-0029).
   If a shared builder helper changed, run the full suite and
   regenerate every `powershell/` installer that embeds it (rule 28).
3. In the same change, move the superseded file from `releases/` to
   `archive/`. Search `tools/`, `tests/` and `powershell/` for its filename,
   point any donor or fixture path at `packages/archive/`, and rerun those tests.
4. Update this file: the item, the [current release files](#current-release-files)
   list and the [archive log](#archive-log). Set the ERROR LOG entry to
   "Fixed locally".
5. The owner imports and runs it. Only tenant evidence (run output or an
   export) makes an item **Resolved**.

Also:

- A bundle (`ERP_Processor_Handoffs_v1.2.0.zip`,
  `ERP_Intake_Error_Logging_v1.2.1.zip`) moves to `archive/` only when every
  file inside it is superseded or also ships as a current standalone file.
  The handoffs bundle still nests old Intake v1.2.0, Dispatch v1.2.0 and
  Tracker-Only v1.2.0 packages; never import those nested copies.
- Never import from `archive/`, except as a documented rollback.
- `python3 -m unittest tests.test_release_folder` checks that `releases/` holds
  one version of each package, that no file is in both folders, that archived
  versions are older than the current ones, and that the list at the end of
  this file matches `releases/`.
- Do not rerun the full processor-handoffs build
  (`tools/build_document_processors.py --procurement-export ...`) to make a
  small fix. It writes straight into `releases/` under existing names: it puts
  the 13 Intake v1.2.0 ZIPs back, rebuilds Setup, Reconciliation,
  Tracker-Only, PDF Results and the bundle under the same version numbers
  (rule 25), and overwrites the standalone Dispatch v1.2.2 **Update** ZIP with
  a create-new package. The release-folder test catches only the Intake
  duplicates. `--dispatch-only` builds only the Dispatch Update ZIP.

## Summary

| # | Current release | What is owed | Next step (who) | Planned fix version |
|---|---|---|---|---|
| 1 | Dispatch v1.2.2 | Successful run shown; output acceptance, prior v1.2.1 writes (ERR-0049), throughput (ERR-0007) | Supply existing Dispatch_Summary and destination evidence (Owner) | none identified |
| 2 | Intake ×13 v1.2.1 | Deploy and accept (ERR-0032, ERR-0009); evidence for ERR-0050 and ERR-0051 | Deploy 600000 first (Owner) | v1.2.2 only if ERR-0050/0051 need code |
| 3 | Reconciliation v1.2.2 | 10 of 13 libraries never started (ERR-0047); rotation built | Import as Update after Dispatch v1.2.2 is accepted, then follow the run plan (Owner) | none; deploy only |
| 4 | PDF Results v1.2.0 | Deployment not confirmed; recovery of damaged jobs (ERR-0006, ERR-0030) | Confirm import (Owner) | none planned |
| 5 | PDF worker update v1.2.1 | Owner install/restart; confirm Dubai coverage (ERR-0033); controlled recovery of existing failures (ERR-0006) | Run worker update on PC (Owner) | none planned |
| 6 | Tracker-Only v1.2.1 | Vendor data (ERR-0013); deployment/order evidence | Owner validates and imports as Update (Owner) | none planned |
| 7 | Health Check v1.1.2 | Deployment and run evidence; resume procedure (ERR-0004 fixed locally) | Import as Create as new, run Part ALL (Owner) | none planned |
| 8 | Flow Inventory v1.0.1 | HTTP 403 (ERR-0005); deployment and run evidence | Use portal exports for definitions (Owner) | none planned |
| 9 | Portal v1.0.2 (Deploy, Refresh, Maintenance) | Readiness labels deferred by owner (option A); ERR-0035 installer fixed locally | Accept Dispatch v1.2.2 (Owner), then build labels/metrics update (Assistant) | v1.0.3 after Dispatch acceptance |
| 10 | Facelift and Restore v1.1.10 | Restored and applied (owner-reported 2026-11-03); live defects ERR-0058 to ERR-0061; site template applied to HOU ERP (ERR-0062) | Site Inventory PAGES export, no Restore/Facelift runs until reviewed (Owner; first export incomplete, ERR-0063); then the template-style redesign (Assistant) | next Facelift version (redesign) |
| 11 | Setup v1.2.0, Site Inventory v1.1.0, Intake Contract Check v1.0.0, Mockup Review | Flows: no new fixes; review bundle: Health sample mismatch and mobile overflow (ERR-0053/0054) | Correct mockup sources and refresh review bundle (Assistant, next scoped work) | review bundle refresh |

Before using a planned version, check that the number is not already used in
`releases/` or `archive/`.

## 1. Processors Dispatch v1.2.2

File: `ERP_Processors_Dispatch_v1.2.2.zip`. Status: **Successful run observed;
business acceptance pending** (2026-11-02 owner screenshot/report).
It replaces v1.2.1, which failed in the tenant (ERR-0048).

- [x] **Owner:** successful run reported and shown for ERP Processors Dispatch
  v1.2.2. This is not Reconciliation v1.2.2. ERR-0048's reported run failure
  is resolved; no actual destination counts or rows are visible.
- [ ] **Owner:** supply **Dispatch_Summary from that existing successful run**
  and representative destination evidence. No blind rerun just for evidence.
  Retained deployment/acceptance procedure (not a request to repeat it):
  deploy as in README "Processor Dispatch v1.2.1", deploy steps
  1–5. Export the live flow first. Turn v1.2.1 off and wait for runs to
  finish. Import v1.2.2 as **Update**. Run it once.
  Done when: Dispatch_Summary shows `version` 1.2.2, `priority` up to 3,
  `selected` up to 7 and `superseded` 0 or more, and queue rows show
  ProcessorVersion 1.2.2. Real PR/invoice/tracker/PDF outcomes must be checked
  separately; `selected` is not a completed-record count.
- [ ] **Owner:** ERR-0049. Open one failed v1.2.1 run and look at
  `Sync_Waiting_Requests`, which ran before the failed initializer. Note any
  rows it changed. Do not reset rows or rerun.
- [ ] **Owner + Assistant:** after about a day on v1.2.2, check throughput
  (ERR-0007). On 10/28 about 71 rows/day left PENDING against about 330/day
  arriving, and business rows waited behind metadata rows. A list export for
  this needs the ID column (ERR-0043).
- [ ] **Assistant:** ERR-0010, Processing Queue `RunOwner`. The builder sets it
  to the run name while a row is claimed and clears it on release, so blank at
  rest looks like design. Confirm on a running row, then close that part. No
  code change.
- [ ] **Needs evidence (W45):** requisition 9 is titled `PR 523007-523007`,
  so its requisition number equals its project number. Hypothesis: the PR file
  name had no requisition suffix and the writer fell back to the project
  number. Check the source file name (read-only) before changing anything.

## 2. Intake ×13 v1.2.1

Files: `ERP_Intake_<library>_v1.2.1.zip` (13). The same 13 ZIPs, byte for byte,
are inside `ERP_Intake_Error_Logging_v1.2.1.zip`. Never use the v1.2.0 intakes
nested in the handoffs bundle. Status: **Built, not deployed.** Fixes ERR-0032
(no per-file update of shared ERP Projects rows) and ERR-0009 (error rows record
`SourceError`).

- [ ] **Owner:** export each live intake flow before importing (rollback and
  `flow-diff` evidence). The tenant labels say v1.2.0, but the 10/29 600000 run
  executed `Update_ERP_Project_Index`, which no saved v1.2.0 or v1.2.1 ZIP
  contains. So the live 600000 is most likely the first v1.2.0 build, from
  before the 10/22 correction was rebuilt under the same version (ERR-0032,
  rule 25). Compare; do not assume.
- [ ] **Owner:** update 600000 first (README "Processor handoffs v1.2.0",
  deploy step 6). Keep its GUID/root, five-minute recurrence, splitOn and
  concurrency 3. After review, update the other 12. Do not create duplicates.
  Done when: a normal 600000 run has no `Update_ERP_Project_Index` action
  (ERR-0032), and the next error row has a non-empty SourceError (display name
  LastError; ERR-0009).
- [ ] **Owner:** ERR-0050 (526000; source item 24157 not found). From that run,
  send the trigger item ID, file name, path and time. Say whether item 24157
  still exists (look only).
- [ ] **Owner:** ERR-0051 (525000 `Processing_Request_COLLISION`). From that
  run, send the `Processing_Request_Read` output and the Source_Event_Key,
  Source_Record_Key, project number candidate, document family and source
  identity outputs. Never remove the guard or delete the queue row.
- [ ] **Assistant:** ERR-0050 and ERR-0051. Name the cause from that evidence.
  Build Intake v1.2.2 only if the code is at fault.
- [ ] **Owner decision:** ERR-0003 and ERR-0012, the policy for source moves,
  renames and deletes. Queue items 785–787 look like a 525007 → 525006 source
  move after intake. Do not edit them without the source history.
- [x] **Assistant:** ERR-0008. Compare each library's trigger settings and
  start date. Check the 525000 spike (14,387 files changed since 10/12) for a
  bulk source change. Done 2026-11-02 (offline):
  - All 13 v1.2.1 and all 26 saved v1.2.0 intake triggers are the same, and
    each points at its own library. Live definitions are unreadable
    (ERR-0005).
  - Each library's first Intake Log row is on a different date (10/21–10/23;
    600000 since 10/12). The analyzer had measured every library from 10/12,
    which inflated the counts. Fixed locally in `tools/diag/health.py`: a
    per-library window, an export-start cutoff, and change profiles with a
    bulk-change flag (`tests.test_diag_health`).
  - The 525000 spike can't be split offline (the raw 10/27 ZIP is absent). The
    next Health v1.1.2 export, analyzed with the fixed analyzer, will split it.
- [ ] **Owner:** ERR-0008. Send the Health v1.1.2 export, the 525000 and 523000
  intake run history for 10/26–10/27, and whether 518000, 519000, 520000,
  700000 and 900000 ever ran (they have no Intake Log rows).
- [ ] **Owner decision:** ERR-0009, who retries `RETRY_REQUIRED` rows.
  Reconciliation is manual only.

## 3. Reconciliation v1.2.2

File: `ERP_Reconciliation_v1.2.2.zip`. Status: **Built, not deployed**
(ERR-0047 fixed locally). On 10/28 only 519000 (2,242), 600000 (1,039) and
526000 (53) had advanced. The other 10 control rows were still 0. No run lock
was held. The 10/27 Health Check counted 0 files in 518000. That fits its
10/21 run not advancing, but it is not confirmed in the tenant.

- [x] **Assistant:** build a budgeted rotation (v1.2.2). The new default
  library choice **AUTO** takes the unlocked control row that was least
  recently attempted (oldest `Modified`). Claim and release both write the
  row, so a library that does not advance still moves to the back of the
  queue. Rows that the claim checks would stop on are skipped: a held lock, a
  missing, negative or fractional cursor, or two rows with one library's
  name. If none is left, the run stops read-only at
  `NO_ELIGIBLE_RECONCILIATION_LIBRARY`. A named library still works as
  before. Built as an Update of the v1.2.0 flow (same flow identity).
  `tests.test_document_processors.ReconciliationRotationTests` (6 tests) check
  that every row gets a turn, that a locked, non-advancing or malformed row
  cannot block the others, explicit choice, the empty-candidate stop, Update
  identity and the release gate. Local evidence only.
  v1.2.1 was an earlier build of the same day without the cursor-format and
  duplicate-name checks. It was never handed over; it is archived and must
  not be imported (ERR-0047 update).
- [x] **Assistant:** write the manual run plan for all 13 libraries (README
  "Reconciliation v1.2.2"). One AUTO run per day at most, after Dispatch v1.2.2
  is accepted. A full round is 13 runs. Stop rules are in the README.
- [ ] **Owner:** after Dispatch v1.2.2 is accepted (item 1), export the live
  Reconciliation flow, then import v1.2.2 as **Update**. Run once with AUTO
  and send the run's `Backfill_Summary` and action count.
- [ ] **Owner decision:** coverage at this budget. One 50-item run a day
  cannot traverse the libraries soon. The 10/27 Health Check counted at least
  490,000 files in the 9 libraries it read, which is at least 9,800 runs.
  Choose a narrower scope or more request capacity before expecting full
  coverage.
- [ ] **Owner:** tenant-validate R16 paired ownership (README Next 6, ERR-0025).
- [ ] **Owner:** ERR-0014. The live flow is named "manual paired pilot v1.1.1",
  but the 10/27 Flow Inventory matched it to v1.2.0. Rename it or record why
  not.
- Keep recurrence off. Never re-enable the R14/R15 expiry policy.

## 4. PDF Results v1.2.0

File: `ERP_PDF_Results_v1.2.0.zip`. Status: **Built; deployment not
confirmed.** The 10/27 Flow Inventory showed Results Stopped at v1.0.6.

- [ ] **Owner:** confirm whether v1.2.0 was imported (Update) and whether it
  is on. A screenshot of the flow's details page is enough.
- [ ] **Assistant + Owner:** after the worker fix (item 5), plan a controlled
  recovery of the 50 WorkerFailed jobs and the 51 corrupted legacy PDFs
  (ERR-0006, ERR-0030). No bulk retry. Do not re-enable the old Results flow.

## 5. PDF worker update v1.2.1

File: `ERP_Processor_Worker_Update_v1.2.1.zip`. Status: **Built, not deployed.**
On 10/28: 526 Queued, 50 WorkerFailed (all "Input is not fully synced: byte
count differs from the manifest"), 4 Rejected. No job had left Queued since
about 10/24.

- [x] **Assistant:** wait up to 60 seconds, polling every 5 seconds, for the
  synced copy to match the manifest and remain unchanged while read. A timeout
  remains a visible failed attempt; the existing three-attempt terminal
  behavior is unchanged. Added late-sync and never-sync tests, regenerated
  `powershell/ERP PDF Automation.ps1`, built the standalone worker v1.2.1 ZIP,
  and archived the v1.2.0 handoffs bundle. `tests.test_po_automation` and
  `tests.test_document_processors` pass (86 tests combined).
- [ ] **Owner:** run the worker update on the worker PC, then restart the
  scheduled task "Nessco ERP PDF Worker".
- [ ] **Owner:** ERR-0033. Confirm one PDF from `900000 Projects Dubai` reaches
  Imported. The worker accepts that root (line 101).
- [ ] **Owner:** recover existing WorkerFailed/corrupted jobs only through the
  controlled procedure (ERR-0006, ERR-0030). The new local retry does not repair
  prior failed jobs or confirm Results flow health.

## 6. Tracker-Only v1.2.1

File: `ERP_Procurement_Tracker_Only_v1.2.1.zip`. Status: **Built, not
deployed.** The archived handoffs bundle still contains the superseded v1.2.0
copy; do not import that bundle over the standalone releases.

- [x] **Assistant:** build v1.2.1 with a non-blank
  `Import_Projects/Reset_Stop_Reason` value and preserve the existing flow
  identity for Update. Archived v1.2.0. `tests.test_document_processors`
  verifies the value and Update identity.
- [ ] **Owner:** the W45 report shows a successful tracker import on 11/02 at
  12:26 UTC. Say which procurement flow ran it (the old daily tracker or the
  v1.2.0 queued consumer). Only one tracker writer may stay on.
- [ ] **Owner:** import v1.2.1 as Update but keep it off until the queue/dispatcher
  handoff is deployed (README "Processor handoffs v1.2.0", deploy step 5).
  That means Dispatch v1.2.2 is accepted (item 1).
  Never leave a second daily tracker writer or a separate PDF stager on.
- [ ] **Owner decision:** ERR-0013, vendor merges and non-vendor values. W45
  still shows "Spectrum Camera"/"Spectrum camera", "Ralph's"/"Ralphs",
  "Adv Graphics"/"Advanced Graphics", "Mackay Marine"/"Mackay",
  "GDT"/"GDT/Aruba" and "LRC"/"LRC Wireless", plus "Shipped"
  (USD 78,760.00), "GR" (6,853.87) and "(Leviton)" (15,096.70) as vendors.
  These values come from the tracker cells as typed.

## 7. Health Check v1.1.2

File: `ERP_Health_Check_v1.1.2.zip`. Status: **Built, not deployed.** The
10/27 tenant run of v1.1.0 was COMPLETE_WITH_ERRORS. v1.1.1 was never imported
and is archived.

- [x] **Assistant:** build v1.1.1:
  - give the 17 blank Set variable actions a value: `*_End_After_Save_Error`,
    `*_End_After_Read_Error`, `*_End_Not_Read` and `*_End_Truncated` for Site,
    Fields, Items and Source, plus `Inspect_Lists/Probe/Probe_Reset`
    (ERR-0022);
  - remove the two zero-argument `createArray()` fallbacks, in
    `Site_Catalog_Rows` and `Source_Trackers` (platform rule 35);
  Change the builder and the simulator tests together. A simulator-only change
  on 10/28 broke the Health Check tests. Regenerated
  `powershell/ERP Health Check.ps1`; 27 targeted Health Check, Flow Inventory
  and diagnostic pipeline tests pass.
- [x] **Assistant:** resumable request budget, v1.1.2 (ERR-0004). The cap stays
  at 996 connector requests. On the simulator fixtures each counted connector
  request costs about 4.3 to 5.9 flow actions. At the cap that is roughly
  4,300 to 5,800 actions against the approximately 6,000 daily Power Platform
  requests that every flow shares (DERIVED from fixtures, not measured in the
  tenant). Instead of raising the cap:
  - two trigger inputs: **Part** `ALL` (default), `ERP` or `SOURCE`, and for
    ALL/SOURCE a comma-separated list of 6-digit source library numbers
    (blank = all 13). A bad part, a library list with ERP, or an unknown
    number stops the run before anything is read or written (`HEALTH STOP`);
  - source reads keep 2 requests back for every PO Tracker found so far plus
    one (up to 30), so the trackers found are still copied. On 10/27 the only
    tracker copy was lost to the budget. Known limit: if one page finds two or
    more new trackers as the budget runs out, the extra ones can still be
    `NOT_READ`;
  - `COMPLETE.json` gives `part`, `requestedLibraries` and `resumeLibraries`
    (the libraries left unread). That value is the library input for a Part
    SOURCE run;
  - `python -m tools.diag health <ALL or ERP export> <SOURCE export> ...`
    merges the runs. Each library comes from the latest run that read it
    fully, and a tracker error is cleared when a later run copied it. New
    findings: `EXPORT_MERGED`, `SOURCE_PART_NOT_READ` and
    `RESUME_SOURCE_LIBRARIES`.
  7 new simulator tests (part choice, stops, reserve at every budget edge,
  reserve removed must fail, resume) and 8 new analyzer tests (merge, a later
  failed read, a failed resume, ERP-only, rejected combinations, CLI,
  simulated stop and resume). Each merge rule was broken on purpose, and a test
  failed each time. Local evidence only.
- [ ] **Owner:** import `ERP_Health_Check_v1.1.2.zip` as **Create as new**
  (the package is built as a new flow, as v1.1.0 was). Run it with Part `ALL`
  and blank libraries, not the old v1.1.0 flow. Send the export. Do not
  blindly rerun the incomplete 10/27 export.
- [ ] **Owner:** if `resumeLibraries` is not blank, run Part `SOURCE` with
  that value on another day, and send both exports.

## 8. Flow Inventory v1.0.1

File: `ERP_Flow_Inventory_v1.0.1.zip`. Status: **Built, not deployed.**

- [x] **Assistant:** build v1.0.1 without the three zero-argument
  `createArray()` fallbacks (`Each_Environment`, `Each_Environment/Each_Flow`,
  `Completion`). Regenerated `powershell/ERP Flow Inventory.ps1`; 27 targeted
  Health Check, Flow Inventory and diagnostic pipeline tests pass.
- [ ] **Owner:** import and run v1.0.1. The HTTP 403 on flow definitions
  (ERR-0005) still requires portal exports and `flow-diff`; broader rights are
  not the default fix.

## 9. Portal v1.0.2 (Deploy, Refresh, Maintenance)

Files: `ERP_Portal_Deploy_v1.0.2.zip`, `ERP_Portal_Refresh_v1.0.2.zip`,
`ERP_Portal_Maintenance_v1.0.2.zip`. Status: **Open** (ERR-0035 fixed locally;
the packages are unchanged).

- [x] **Assistant:** ERR-0035. Regenerate `powershell/ERP Portal.ps1` from the
  builder and rerun `tests.test_erp_portal`, the one full-suite failure.
  Compare the ZIPs it produces with the current ones. If any byte changes, ship
  v1.0.3 and archive v1.0.2. Done 2026-11-02 (local):
  - Installer regenerated (12 signature lines).
  - The old and new installer code produce the same Deploy, Refresh and
    Maintenance packages as the shipped v1.0.2. The only difference is the new
    flow identity that every build makes, so **no v1.0.3**. Keep using v1.0.2.
  - The fixed test then exposed a missing `mockups/ERP_Portal_Preview.html`,
    now restored from the builder. `tests.test_erp_portal`: 20/20 pass.
- [ ] **Owner:** ERR-0024. On the next Deploy run, check that
  `Provision_Pages/Create_Missing_Page/Write_Page`, which writes the Site Pages
  Description, succeeds. The audit warning is static only.
- [ ] **Owner:** ERR-0010. Portal Control `RunOwner`, `StartedAt`,
  `PreviousSnapshot` and `SnapshotKey` were empty on 10/27. Check whether they
  fill after the next run. Verify before changing code.
- [ ] **Owner:** ERR-0014. Refresh and Maintenance are Stopped. Record whether
  that is intended.
- [ ] **Assistant:** README Next 7. Align the readiness labels with the
  processors. Do not rerun Deploy just to change labels. *(2026-11-02: waits
  for Dispatch v1.2.2 acceptance, per the owner's option A decision below.)*
- [x] **Owner decision:** readiness labels (README Next 7). **Option A
  selected 2026-11-02 16:42 UTC:** defer until Dispatch v1.2.2 is accepted;
  then build Portal v1.0.3 once. These Portal v1.0.2 texts remain out of date:
  - Integration Modules row "Requisitions": "PR workbook line ingestion is
    not implemented". It is implemented in Processors v1.2.x
    (`PURCHASE_REQUISITION` creates ERP Requisitions and Material Demand
    Lines) but not live-accepted: Dispatch has only run with `selected: 0`,
    and v1.2.2 is not deployed.
    *(17:16 correction: a v1.2.2 successful-run screenshot is now supplied;
    its selected count and destination results are not shown. Acceptance
    and the owner's Portal timing decision remain unchanged.)*
  - Refresh metric "Material demand records": "no automated PR line importer
    is connected". Same status.
  - No Portal metric shows ERP Processing Queue outcomes yet.

  These texts are written by Deploy (module rows) and by Refresh (metrics), so
  the automated live-row updates require a new version. Options retained:
  - **A (selected).** Wait until Dispatch v1.2.2 is accepted, then build Portal v1.0.3
    once with the final wording. Refresh would update the module rows and add
    Processing Queue counts by `Status`. Recommended: the wording would
    otherwise change twice.
  - **B.** Owner edits the two module rows by hand now (ERP-owned data), using
    wording the assistant supplies; Portal v1.0.3 follows after acceptance.
  - **C.** Build v1.0.3 now with "built, not live-accepted" wording.

  Each option needs change-control gate 1 (wording and acceptance criteria).
  A and C add Processing Queue reads to Refresh; measure their request cost
  before use. Refresh is Stopped (ERR-0014).

## 10. Site Facelift and Restore v1.1.10

Files: `ERP_Site_Facelift_v1.1.10.zip` and `ERP_Site_Facelift_Restore_v1.1.10.zip`.
Status: **Applied in the tenant (owner-reported 2026-11-03); live defects
open** (ERR-0058 to ERR-0061); a site template was applied over it
(ERR-0062). ERR-0056 waits only for the Apply run's evidence. v1.1.9 was
never imported; it is archived.

- Facelift SHA-256: `ad4d8b3d28b3c75910b156905e4ad6f11814e9c430040e6a44841f60402fbe1a`
- Restore SHA-256: `e118fc34d690397c10e3a6305c8b8391efa63ec904674a198f717f9285397594`

Tenant facts (owner-reported screenshots, November 3, about 17:18 UTC):

- Restore run `08584078856599843521618504180CU26` Succeeded (9:59 AM local).
- Facelift run `08584078852619131962696092516CU25` Succeeded (10:03 AM;
  Apply_Or_Preflight 8s, most likely the Preflight). The owner then ran the
  Apply; its run ID was not shown.
- The site shows the facelift (published 11/3/26) and the "ERP Workspaces"
  menu, which the Apply creates only after every page passes its readback
  (DERIVED).

Live defects found by the owner (fix in the next version; never overwrite
v1.1.10). *2026-11-03 18:45 UTC owner decisions: no fix-only v1.1.11; build
a template-style redesign as the next Facelift version, covering all of
these.*

- [ ] **Owner, first (ERR-0062):** the "Project management" site template
  was applied to HOU ERP. Run nothing in Restore or the Facelift, Preflight
  included, and delete no template content, until the export below is
  reviewed.
- [ ] **Owner (ERR-0062):** run **ERP Site Inventory** (v1.1.0) with
  **Mode** = `PAGES` and the list-titles box blank. It only reads the site
  and writes JSON files to a new `ERP Staging/ERP-Inventory-…` folder.
  Download that folder as a ZIP and put it in `diagnostics/inbox/`. If it
  stops with INVENTORY STOP, send the message.
  *2026-11-03 19:30 UTC: run `08584078739303334828266193270CU15` was
  downloaded with no `COMPLETE.json`. It stopped after 16 of 58 lists,
  before the Site Pages records (ERR-0063). Owner: check that run's status.
  If it is Running, wait. If it Succeeded, download the same folder again.
  If it Failed, send the failed action and its error.*
- [ ] **Assistant (ERR-0062):** from that export, list what the template
  changed (homepage, theme, navigation, new lists and pages) and agree with
  the owner what to keep.
  *2026-11-03 19:30 UTC: site-level part done from the partial export
  (ERR-0062 note):*
  - *homepage is now `ProjectHome.aspx`;*
  - *the theme is now Teal;*
  - *three template lists were added;*
  - *Site Pages went from 28 to 31 items;*
  - *the nav gained four template links and lost Documents, Pages and Site
    contents.*

  *Restore v1.1.10 would now stop on the homepage with 0 writes
  (simulated). The pages and web parts still wait for the complete export.*
- [ ] **Assistant:** ERR-0058. Quick Links tiles and "Related workspaces"
  show icons with no names or links. Write every name and URL into the web
  part's HTML properties as SharePoint does (check against the owner's
  hand-edited tiles in the export), and make the preview read them from
  there.
- [ ] **Assistant:** ERR-0059. Owner chose: the six workspaces as their own
  links at the front of the top bar, and the eight old list links removed
  from it (Restore puts them back). The move/order method must be verified
  first.
- [x] **Owner decision:** ERR-0060. Keep waiting for Portal v1.0.3 (option
  A); the metrics panel stays empty until then, and the page must say so.
- [ ] **Assistant:** ERR-0061. Projects: Project number, name, an "Open
  folder" link (`SourceProjectURL`, set on all 34 rows on 10/28) and Project
  status. Receiving & Logistics: expected deliveries (open PO lines by due
  date), ERP Receipts and ERP Shipments.
- [x] **Owner decision:** build off the "Project management" template: yes,
  as a redesign in our restorable package, from the saved web parts in the
  export. Microsoft says a site template cannot be undone automatically,
  and Facelift Restore cannot undo it; try future templates on a separate
  test site.
- [ ] **Owner:** send the Apply run's status (run ID), or its
  `activation-observed.json` and the `facelift-complete|1.1.10` audit row,
  to close ERR-0056; confirm Facelift and Restore v1.1.10 are the imported
  versions to close ERR-0057.

Earlier steps (kept as the record):

- [x] **Assistant:** ERR-0056 fixed (first in v1.1.9, kept in v1.1.10). Every
  canvas comparison in Facelift and Restore accepts SharePoint's `;` at the
  end of any inline style. The simulator adds that `;` to every style.
- [x] **Assistant (15:05 UTC):** the apostrophe open risk is closed locally.
  Every canvas comparison in Facelift and Restore treats `'`, `&#39;`,
  `&#x27;` and `&apos;` as one character. The four privacy pages now say
  "This page inherits access from the site; it does not enforce separate
  restrictions." A test keeps page text to characters seen in live readbacks
  (rule 43). The simulator can re-spell `'` in each of the four ways. How
  SharePoint stores an apostrophe is still not OBSERVED.
- [x] **Assistant:** compared with the archived v1.1.9 ZIPs (DERIVED), apart
  from the package's own flow ID, the Facelift differs only in 4 version
  labels, 6 comparison expressions and the privacy text on 4 pages; the
  Restore only in 1 version label, 8 comparison expressions, the same 4
  privacy texts and 4 backup-version checks. The other 22 pages are the
  same. Stop codes and messages are the same (33 Facelift, 31 Restore); the
  registry still has 269 codes. Longest expression: about 3,500 of 8,192
  characters.
- [x] **Assistant:** Restore v1.1.10 accepts v1.1.3–v1.1.10 backups,
  including this v1.1.8 backup. Keep r2 for v1.1.2.
- [x] **Assistant (LOCAL only, not tenant acceptance):** 86 focused Facelift
  tests and 62 release-folder, release-gate and diagnostic tests pass;
  release gate 0 findings across 28 flow ZIPs. Full suite: 491 tests, no
  assertion failures, the two known ERR-0036 setup errors. The v1.1.9 trio
  was moved to `archive/` with unchanged bytes; r2 is unchanged.
- [x] **Owner:** do not rerun the Facelift (v1.1.8 or v1.1.9), and do not
  delete `PortalRunLock`. *(2026-11-03: Restore released the lock; v1.1.10
  ran instead.)*
- [x] **Owner:** from the failed Apply run, send `Failure_Recovery_Details`,
  the pages that failed, and `Read_Site_Presentation`. Say which Restore
  version is imported and whether it is on (ERR-0014). To find failed pages,
  open the `Migrate_Workspaces` loop and go through its iterations; a failed
  one is marked red and its PORTAL STOP names the page. v1.1.10 covers
  Overview and the four privacy pages (ERP-Financial-Transactions,
  ERP-Employee-Directory, ERP-Employee-Expenses, ERP-Time-Off).
  *(2026-11-03: no longer needed; Restore and the v1.1.10 Apply recovered
  the site. Not supplied.)*
- [x] **Owner:** import `ERP_Site_Facelift_Restore_v1.1.10.zip` as **Update**
  to the existing ERP Site Facelift Restore flow (**Create as new** only if
  absent), map the existing ERP SharePoint connection, and turn it on.
  *(2026-11-03, owner-reported; version not shown in the screenshot.)*
- [x] **Owner:** in a quiet window, run Restore with:
  - **Backup folder server-relative path:**
    `/sites/HoustonOperationsERP/SiteAssets/ERP-Facelift-08584079600920279319170262862CU20`
  - **I confirmed all portal/facelift runs are inactive:** Yes

  Expect RESTORED, or RESTORED_WITH_WARNINGS for Description only. If it
  stops, send `Restore_Preflight_Problems` or the named Details output; do
  not rerun it blindly. *(2026-11-03: run
  `08584078856599843521618504180CU26` Succeeded, owner-reported.)*
- [x] **Owner:** after RESTORED, import `ERP_Site_Facelift_v1.1.10.zip` as
  **Update** to the existing ERP Site Facelift flow (the copy that ran on
  November 2). *2026-11-03 15:55 UTC:* run nothing in the Facelift, not even
  the Preflight, until Restore says RESTORED. Before that, the Preflight
  stops safely with `Workspace_Ownership_Unverified` (it happened once; no
  writes). Run it with **Logo server-relative path** = the value used on
  November 2 (advised: `/sites/HoustonOperationsERP/SiteAssets/Nessco-Logo.jpg`)
  and **Preflight only (no changes)** = Yes. Once the Preflight passes, run
  Apply (same logo, Preflight = No) in a quiet window, provided no page other
  than Overview and the four privacy pages failed on November 2. If another
  page failed, stop and send its PORTAL STOP (ERR-0056). Restore is safe to
  run either way, and so is the Preflight once Restore says RESTORED.
  *(2026-11-03: Preflight run `08584078852619131962696092516CU25`
  Succeeded, then the Apply ran; the Apply run ID was not shown.)*
- [ ] **Owner:** after Apply, verify real desktop/mobile rendering, each
  companion list/view, links and ordinary-user access. *(2026-11-03: first
  review found ERR-0058 to ERR-0061 above.)*
- [ ] **Owner + Assistant, before go-live:** supply a verified approved ERP
  Site Assets hero path and ship it under a new version; never overwrite v1.1.10.
  Theme and supported native styling remain owner-managed.
- [ ] **Owner:** ERR-0014. Record whether Restore being Stopped is intended.

<details>
<summary>Historical v1.1.9 checklist (superseded November 3, 15:05 UTC)</summary>

Files: `ERP_Site_Facelift_v1.1.9.zip` and `ERP_Site_Facelift_Restore_v1.1.9.zip`,
now in `archive/`; never imported. This is the preserved v1.1.9 record, not
the current deployment instructions.
Status then: **Fixed locally / Built, not deployed** (ERR-0056). The live site is
partly changed by the v1.1.8 Apply and still locked by that run.

- Facelift SHA-256: `17a3f8ea79d2b0d6929b75c753935424ef0fbbd231ac40b7bddccc814ad6dc90`
- Restore SHA-256: `ea37f652c1cdefabc6039716afab80329994d39cd5c748c205cb74a66b2b8ba4`

Tenant facts (owner-reported, November 2):

- v1.1.8 Preflight passed with no site change: run
  `08584079604981651751345330997CU20`, 26 pages, 57 views.
- v1.1.8 Apply, run `08584079600920279319170262862CU20` (about 19:22 UTC),
  stopped at `Migrated_Canvas_Mismatch` on ERP-Overview.aspx after writes
  (PARTIAL_APPLY). Its `Read_Migrated_Canvas` output shows the page saved and
  published; only the hero image style differs, by SharePoint's added `;`.
- DERIVED from the flow order, not observed: the header and pages were
  written; view styling, the menu, the homepage switch and the lock release
  did not run.

- [x] **Assistant:** ERR-0056 diagnosed and fixed in v1.1.9. Every canvas
  comparison in Facelift and Restore now accepts SharePoint's `;` at the end
  of any inline style, not just the two colour styles. The simulator now adds
  that `;` to every style, as SharePoint does.
- [x] **Assistant:** Restore v1.1.9 accepts v1.1.3–v1.1.9 backups, including
  this v1.1.8 backup. Keep r2 for v1.1.2.
- [x] **Assistant:** a regression test replays the live sequence: v1.1.8 stops
  on Overview after writing all 26 pages and the header; Restore v1.1.9 puts
  everything back; v1.1.9 Apply then completes; Restore undoes that too.
  83 focused Facelift tests pass. Release gate: 0 findings. Full suite: 488
  tests, no assertion failures, the same two known Windows Forms setup errors
  (ERR-0036). The v1.1.8 trio is archived with unchanged bytes; r2 is
  unchanged.
- [x] **Assistant:** diagnostic work. The error-code scanner missed readable
  stops whose message is built with `concat()`, including this one; it is
  fixed and the registry has 269 codes (logged separately as ERR-0057).
  Wrote a MANUAL diagnostic package
  (`diagnostics/inbox/20261102-facelift-apply`, git-ignored) and the sanitized
  fixture `tests/fixtures/diagnostics/facelift-v118-overview-style-partial-apply/`.
- [x] **Assistant (2026-11-03 14:45 UTC):** ERR-0056 now has close criteria,
  a note on why the Preflight could not catch it, and Prevention rule 43
  (cover every SharePoint re-spelling for the whole class before shipping).
  Re-checked v1.1.9 against the live Overview readback: v1.1.8's rules
  reject it, v1.1.9's accept it (DERIVED). Found one open risk: four pages
  have an apostrophe in their text, and no live readback shows how
  SharePoint stores one (see the Apply step below).
- [ ] **Owner:** do not rerun the Facelift, and do not delete `PortalRunLock`.
- [ ] **Owner:** from the failed Apply run, send `Failure_Recovery_Details`,
  whether any page other than Overview failed, and `Read_Site_Presentation`.
  Say which Restore version is imported and whether it is on (ERR-0014).
  To find failed pages, open the `Migrate_Workspaces` loop and go through
  its iterations; a failed one is marked red and its PORTAL STOP names the
  page. Check ERP-Financial-Transactions, ERP-Employee-Directory,
  ERP-Employee-Expenses and ERP-Time-Off in particular.
- [ ] **Owner:** import `ERP_Site_Facelift_Restore_v1.1.9.zip` as **Update**
  to the existing ERP Site Facelift Restore flow (**Create as new** only if
  absent), map the existing ERP SharePoint connection, and turn it on.
- [ ] **Owner:** in a quiet window, run Restore with:
  - **Backup folder server-relative path:**
    `/sites/HoustonOperationsERP/SiteAssets/ERP-Facelift-08584079600920279319170262862CU20`
  - **I confirmed all portal/facelift runs are inactive:** Yes

  Expect RESTORED, or RESTORED_WITH_WARNINGS for Description only. If it
  stops, send `Restore_Preflight_Problems` or the named Details output; do
  not rerun it blindly.
- [ ] **Owner:** after RESTORED, import `ERP_Site_Facelift_v1.1.9.zip` as
  **Update** to the existing ERP Site Facelift flow (the copy that ran on
  November 2). Run it with **Logo server-relative path** = the value used on
  November 2 (advised: `/sites/HoustonOperationsERP/SiteAssets/Nessco-Logo.jpg`)
  and **Preflight only (no changes)** = Yes. Once the Preflight passes, run
  Apply (same logo, Preflight = No) in a quiet window, but only if Overview
  was the only page that failed on November 2. If another page failed
  (watch the four apostrophe pages), stop: a fix version is needed first
  (ERR-0056). Restore and the Preflight are safe to run either way.
- [ ] **Owner:** after Apply, verify real desktop/mobile rendering, each
  companion list/view, links and ordinary-user access.
- [ ] **Owner + Assistant, before go-live:** supply a verified approved ERP
  Site Assets hero path and ship it under a new version; never overwrite v1.1.9.
  Theme and supported native styling remain owner-managed.
- [ ] **Owner:** ERR-0014. Record whether Restore being Stopped is intended.

</details>

<details>
<summary>Historical v1.1.8 checklist (superseded November 3, 14:20 UTC)</summary>

Files: `ERP_Site_Facelift_v1.1.8.zip` and `ERP_Site_Facelift_Restore_v1.1.8.zip`,
now in `archive/`. This is the preserved v1.1.8 record, not the current
deployment instructions. *2026-11-03 note:* the owner imported and ran the
v1.1.8 Facelift Preflight (passed) and then Apply, which stopped part-way
(ERR-0056). Whether Restore v1.1.8 was imported is not known.
Status then: **Fixed locally / Built, not deployed**. No tenant Apply is approved.

- Facelift SHA-256: `071005b47ab9920763b2e78ce5991c32b85c9894d877ab38a3b778a0acfca3c4`
- Restore SHA-256: `d14b37a5be269ccedb1e5326ceaca496cf8ac4491553d6f60a50410956c60a3f`

- [x] **Owner:** authorized the build; chose Description B (no Description
  in either page MERGE, warning-only preservation remains), native base UI
  first, and the existing public hero for this test build. r2 is the last
  owner-reported loaded Restore.
- [x] **Assistant:** ERR-0052. Independent companion list/view/root capture,
  validation, backup and resolution for all four panels. Actual released-flow
  simulation verifies every binding; bad prerequisites/backups stop before writes.
- [x] **Assistant:** ERR-0024. Current Restore warns on generated-summary drift;
  critical page state still blocks unsafe recovery. r2 behavior/hash unchanged.
  Restore v1.1.8 accepts v1.1.3–v1.1.8 backups; keep r2 for v1.1.2.
- [x] **Assistant:** source/ZIP parity, actual-ZIP read-only Preflight and
  complete/partial/late-failure recovery, 26-page native parity, release gate,
  and browser/bundle checks passed locally. Full pre-release source run:
  482 tests ran without assertion failures, but two known Windows Forms
  class-setup errors remain (ERR-0036). This is not a clean full-suite pass.
- [x] **Assistant:** archived both v1.1.7 ZIPs without changing their bytes;
  historical loader accepts their archive locations. Builders refuse
  published-version overwrites; refreshed the diagnostic code registry.
- [x] **Assistant:** final full post-archive run: 485 tests, no assertion
  failures, only the same two Windows Forms setup errors. All seven folder/
  checklist tests passed; all old/new hashes and review-bundle parity remain
  unchanged. Current release gate: 28 flow ZIPs, 0 findings (18:25 UTC).
- [ ] **Owner:** review the package-derived native preview, not the optional
  themed mockup as a promise of installed colors/glyphs.
- [ ] **Owner:** import as **Update** to the matching existing Facelift and
  Restore flows only; map the existing ERP SharePoint connection. Run
  **Facelift Preflight only = Yes**, retain `Preflight_Report`, and inspect any
  named stop/Details. Restore is a recovery tool, not an installation step.
  *2026-11-03 note: the Facelift was imported and its Preflight passed on
  November 2 (owner-reported). The Restore import was not reported.*
- [ ] **Owner:** give separate Apply approval after Preflight; then verify real
  desktop/mobile rendering, each companion list/view, links and ordinary-user
  access. Optional Description warnings are not proof that metadata was kept.
  *2026-11-03 note: the owner approved and ran Apply on November 2; it stopped
  part-way (ERR-0056). Superseded by the v1.1.9 steps above.*
- [ ] **Owner + Assistant, before go-live:** supply a verified approved ERP
  Site Assets hero path and ship it under a new version; never overwrite v1.1.8.
  Theme and supported native styling remain owner-managed.
- [ ] **Owner:** ERR-0014. Record whether Restore being Stopped is intended.

</details>

<details>
<summary>Historical v1.1.7 checklist and Description choices (superseded November 2, 18:07 UTC)</summary>

Files: `ERP_Site_Facelift_v1.1.7.zip` and `ERP_Site_Facelift_Restore_v1.1.7.zip`.
Both files below are now in `archive/`; the following is the preserved
pre-build record, not the current deployment instructions.
Status: **Open shipping blocker** (ERR-0052); do not apply v1.1.7. The earlier
"Fixed locally / Preflight pending" status addressed ERR-0024, not this newly
discovered binding defect. SHA-256 checked
2026-11-02; they match the rebuilt values in the README:

- Facelift `813db7dfc268e85100b87db3e935eb073704ba0cb738162aa5bdcb22343f59c7`
- Restore `c543e0670caf08dceebe2249d6a246ef9552262184245a72a2a02907a9320fc6`

The first v1.1.7 builds (`74483fff…`, `760bea51…`) were replaced under the same
version on 10/23. Check the hash of any copy before importing it.

- [ ] **Assistant, after authorization:** build Facelift v1.1.8 and compatible
  Restore. Four companion panels currently reuse the primary list/view:
  Procurement exceptions -> PO Lines; Receiving receipts -> PO Lines;
  Requisitions demand -> Requisitions; Documents register -> Source Documents.
  Resolve all list/view/root bindings independently during Preflight and Apply;
  preserve correct backup/Restore behavior for old and new versions. Add
  per-part binding assertions, not just generated-canvas/preview equality.
- [ ] **Assistant:** after the correction, run apply/partial-apply/recovery and
  legacy Restore tests, release gate, source/ZIP parity and all 26 preview
  comparisons. Archive superseded v1.1.7 ZIPs and repoint donors in the same
  change. Current ZIPs remain untouched until replacements exist.
- [ ] **Owner:** after a corrected release is ready, import as Update and run
  **Preflight only = Yes**. The old v1.1.7 Preflight is read-only but cannot
  detect ERR-0052; a pass would not authorize its apply.
- [ ] **Owner + Assistant:** resolve the existing hero-image prerequisite:
  owner supplies the verified approved Site Assets path; include it in the new
  package and regenerate previews. Theme selection remains owner-managed;
  the connector package does not install the Nessco Tech palette.
- [ ] **Owner decision:** before approving any apply, decide how to treat the
  four Description writes (Facelift `Write_Workspace_Canvas_With_Description`
  and `Keep_Workspace_Description_Update`; Restore
  `Write_Restore_Page_With_Description` and `Restore_Page_Description_Update`).
  The warning is static; tenant behavior is unverified.
  *(2026-11-02, assistant: options prepared from package code and the r2 run.)*
  - **What they do.** If a page already has a Description, the page write
    (MERGE) includes it; Restore uses the backed-up value and skips the page
    MERGE entirely if critical page state is already restored. A separate
    `ValidateUpdateListItem` puts it back if SharePoint changed it. That second step only adds a
    warning on failure. Its readback stops the run (no completion, lock kept)
    if the read fails or the page's content, publish level or checkout state changed.
  - **Evidence correction, 2026-11-02.** The Restore v1.1.7 Description actions,
    page write and Publish have the same definitions as Restore r2, which ran
    successfully with a Description warning (owner-reported; no action-level
    output retained). But `Restore_Changed_Page` ignores Description and can
    skip the MERGE and publish on a rerun. Therefore a successful final r2
    run does **not** prove that its MERGE-with-Description executed or that
    all four writes will be accepted. The earlier claim of proven acceptance
    was too strong; acceptance of that path remains INFERRED.
  **17:16 version correction:** these remain Description-policy options only.
  ERR-0052 now requires a new version even for A; the earlier "No rebuild"
  advice is superseded.
  - **A. Keep Description behavior.** Retain the risk that a Description
    rejection in the MERGE interrupts apply. Description-only warnings are
    nonblocking only when the critical-state readback and completion succeed;
    they are not a reason to ignore a failed run. In the October backup Overview
    was the only page with a Description; pages with an empty Description skip
    both writes.
    Whether other pages have since gained automatic summaries is not known;
    any that have take the same guarded path.
  - **B. Drop Description from the page MERGE** and keep only the
    warning-only update. This removes the one place where a Description
    rejection could fail a page write. Cost: v1.1.8 of both packages, new
    tests and hashes, Preflight again. Restore would no longer match the
    retained r2 definitions.
  - **C. Remove all four writes** and let SharePoint manage page summaries.
    Fewest writes and no Description warnings; a custom Description is not
    kept (only Overview's marker existed, and it is already gone). Same cost
    as B.
- [ ] **Owner:** ERR-0014. Restore is Stopped. Record whether that is intended.
- No apply without the owner's approval after Preflight.

</details>

## 11. Other releases and mockup review

- `ERP_Processors_Setup_v1.2.0.zip`: ran successfully in the tenant (README).
- `ERP_Site_Inventory_v1.1.0.zip`: tenant-verified 10/28 (ERR-0042).
- `ERP_Intake_Contract_Check_v1.0.0.zip`: no known fixes.
- `ERP_Mockup_Review_v1.1.10.zip`: review bundle, not a flow; both 26-page sets.
  SHA-256: `f2e3dc95d23875d9924eea3c4dc19c64238036c7b98a84387d7604516237825b`.
  Regenerated from the v1.1.10 package. Compared with the archived v1.1.9
  bundle (55 files each): 23 files are the same, 23 differ only in version
  labels, 8 also carry the new privacy text (four mockups and four workspace
  previews), and the index differs only in version and generation time.
  *(v1.1.9 bundle SHA-256, archived:
  `766f60ee90da5209589982a1c37a91559ee8aa4c7989b98001594506655403f4`.)*
  *Earlier record (v1.1.9 bundle):* regenerated from the v1.1.9 package.
  Compared with the archived v1.1.8
  bundle, the same 55 files differ only in version labels and the index
  generation time; the pages look the same. The previous unversioned
  `ERP_Mockup_Review.zip` and `ERP_Mockup_Review_v1.1.8.zip` are archived.
  *(v1.1.8 bundle SHA-256, archived:
  `6e9f264c7dafaa2ef9292185bd45075943fb74ca3e71a0197871fcb07683253d`.)*
  - [x] ERR-0053: Health now uses ERP PDF Queue and the PDF Jobs view's
    Title/ProjectNumber/SourceName/JobState/ResultMessage columns; generator
    rejects a mockup data-list/package binding mismatch.
  - [x] ERR-0054: constrained the local grid/table that previously made the
    390 px Overview document 468 px wide; no custom tenant CSS.
  - [x] ERR-0055: phone/tablet dropdown alignment and clipping guarded.
    All 52 saved pages pass 208 open-menu browser checks; 860 local-link
    occurrences resolve. All 26 native outputs equal ZIP-derived generation;
    bundled files equal saved outputs. HTTP(S) blocked; no tenant visual claim.

## Tools and records (not release files)

- [x] **Assistant:** ERR-0029. Shared release gate built (owner approved
  2026-11-02): `tools/diag/release_gate.py`, `python -m tools.diag
  release-gate`, and `tests/test_release_gate.py`. It scans every flow in
  `releases/`, including bundled flows, for Parse JSON `pattern`, expressions
  of 8,192+ characters, case-duplicate action names, blank Set variable
  values, zero-argument `createArray()`, unknown function names, raw `<` in
  formatter JSON and nesting over 8. Current releases: 28 flow ZIPs, 0
  findings. Archive: it catches all 26 known failures (Dispatch v1.2.1,
  Restore v1.1.6, Health Check v1.1.0, Flow Inventory v1.0.0, Tracker v1.2.0
  and its bundled copy). Static only; not import acceptance.
  Verification correction, 2026-11-02: malformed manifest/definition JSON was
  silently skipped as if it were a non-flow bundle. The gate now skips only
  readable packages with no flow definitions; malformed standalone or nested
  flows fail explicitly. Regression: `tests.test_release_gate.PackageReadTests`.
- [x] **Assistant:** ERR-0001. `tools/diag/health.py` `check_schema` now
  accepts valid Lookup/User `<Name>Id` writes and still reports truly missing
  fields. Regression: `tests.test_diag_pipeline`
  (`test_health_schema_check_accepts_lookup_and_user_id_writes`). Fixed locally
  2026-11-02; analyzer only, no package change.
- [ ] **Owner decision:** ERR-0036. Skip the Windows Forms builder tests on
  Linux.
- [ ] **Assistant:** ERR-0040 leftovers sit in the standalone
  `tools/build_procurement_import_flow.py` (v1.3.0; never released or deployed,
  ERR-0033): the silent no-UniqueId filter and the file count written to
  `LineCount`. Fix them before that builder is ever released. Its helpers are
  shared, so run the full suite (rule 28).
- [ ] **Owner:** ERR-0043. Before exporting a list CSV, show the ID, Created,
  Modified, Created By and Modified By columns and clear filters.

## Data repairs (Owner; ERP-owned rows only)

- [ ] ERR-0002. In the 10/28 export, ERP Requisitions IDs 1–3 and ERP Material
  Demand Lines IDs 1–3 point at the deleted ERP Projects ID 3; Requisition 4
  and Demand Line 4 point at the deleted ID 4. Point all 8 at ERP Projects
  ID 2 (`625003`). W45 counts 10 requisitions but lists only IDs 5–10, so
  this looks not done yet.
- [ ] Check: ERP Projects ID 45 (`526005`) is named "Closed". Look at the source
  folder name (read-only). If the folder says Closed, the row is correct.

## New capability (not fixes)

PDF to PO Lines (README Next 4; required for pilot acceptance), the seven-area
sorters (Next 10) and Reporting coverage of processor outcomes (Next 8) are new
work, not fixes to a current release. They are tracked in the README Next list.

## W45 Operations Report notes

Report `diagnostics/pipeline/ERP output/Operations Report - 2026-W45.pdf`
(git-ignored), ERP Reporting v1.2.0, manual run 2026-11-02 13:46 UTC, compared
with W44 (26 Oct 15:09 UTC).

- ERP Projects 33 → 41. The 8 added rows are IDs 38–45: 524006, 523009,
  526006, 522002, 521012, 520001, 524014 and 526005. Intake creates projects.
- PO Lines unchanged at 654. The report's change table shows 8 added rows (the
  projects), 0 changed and 0 removed. Latest 625003 tracker import 02 Nov
  12:26 UTC ("Current").
- Import Runs 16 → 23, but the change detail lists 0 added Import Runs. Not
  verified; check before trusting Flow 4 change counts.
- Import Exceptions 360 (292 WARNING, 68 INFO; 258 are missing due dates).
  These are tracker source-data issues, not package defects.
- Reconciliation health "NOT VERIFIED" (ERR-0047). Invoices, production and
  expenditure "NOT CONNECTED".

## Archive log

| Date | Moved to `archive/` | Superseded by | Why |
|---|---|---|---|
| 2026-10-28 | `ERP_Intake_<13 libraries>_v1.2.0.zip` | v1.2.1 | Error rows record SourceError (ERR-0009); builder preflight fix (ERR-0045) |
| 2026-10-28 | `ERP_Processors_Dispatch_v1.2.0.zip` | v1.2.1, then v1.2.2 | Throughput (ERR-0007) |
| 2026-10-28 | `ERP_Processors_Dispatch_v1.2.1.zip` | v1.2.2 | Failed in the tenant: zero-argument `createArray()` (ERR-0048) |
| 2026-10-28 | `ERP_PDF_Results_v1.0.6.zip` | v1.2.0 | Processor handoffs release |
| 2026-10-28 | `ERP_Site_Inventory_v1.0.0.zip` | v1.1.0 | Adds SCHEMA, PAGES and RECORDS modes with a request-budget check; tenant-verified 10/28 (ERR-0042) |
| 2026-10-28 | `ERP_Reconciliation_SI_Projects_v0.3.1_REPAIR_PILOT.zip` | Paired Reconciliation (now v1.2.0) | Old R14 expiry policy; do not re-enable |
| 2026-10-28 | `ERP_Site_Facelift_v1.1.3.zip` to `v1.1.6.zip` | v1.1.7 | Older facelift builds |
| 2026-10-28 | `ERP_Site_Facelift_Restore_v1.1.3.zip`, `-r1`, `-r2`, `v1.1.4` to `v1.1.6` | v1.1.7 | v1.1.6 cannot import (ERR-0016); r2 kept as recovery evidence |
| 2026-11-02 | `ERP_Health_Check_v1.1.0.zip` | v1.1.1 | Set Variable values and empty-array expressions (ERR-0022; rule 35); request budget remains open (ERR-0004) |
| 2026-11-02 | `ERP_Flow_Inventory_v1.0.0.zip` | v1.0.1 | Empty-array expressions (rule 35); HTTP 403 remains open (ERR-0005) |
| 2026-11-02 | `ERP_Procurement_Tracker_Only_v1.2.0.zip` | v1.2.1 | Set Variable reset value (ERR-0022); old copy remains inside archived handoffs bundle |
| 2026-11-02 | `ERP_Processor_Handoffs_v1.2.0.zip` | Current standalone releases and `ERP_Processor_Worker_Update_v1.2.1.zip` | Worker sync wait/retry; every nested package is superseded or available as a current standalone release |
| 2026-11-02 | `ERP_Reconciliation_v1.2.0.zip` | v1.2.2 | AUTO rotation across all 13 libraries (ERR-0047); kept as the Update donor |
| 2026-11-02 | `ERP_Reconciliation_v1.2.1.zip` | v1.2.2 | Never handed over. Lacked the cursor-format and duplicate-name skips; rebuilt once under the same number, against rule 25 (ERR-0047). Do not import |
| 2026-11-02 | `ERP_Health_Check_v1.1.1.zip` | v1.1.2 | Never imported. Part ALL/ERP/SOURCE inputs, tracker reserve and resumable source reads (ERR-0004) |
| 2026-11-02 | `ERP_Site_Facelift_v1.1.7.zip`, `ERP_Site_Facelift_Restore_v1.1.7.zip` | v1.1.8 | Independent companion bindings and Description B (ERR-0052, ERR-0024); preserved as historical backup-validation inputs |
| 2026-11-02 | `ERP_Mockup_Review.zip` | `ERP_Mockup_Review_v1.1.8.zip` | Corrected Health samples, responsive tables/menus and package-derived previews (ERR-0053–0055) |
| 2026-11-03 | `ERP_Site_Facelift_v1.1.8.zip`, `ERP_Site_Facelift_Restore_v1.1.8.zip`, `ERP_Mockup_Review_v1.1.8.zip` | v1.1.9 | v1.1.8 Apply stopped on SharePoint's `;` after the Overview hero style (ERR-0056). Facelift v1.1.8 is kept as a historical backup-validation input for Restore v1.1.9 and the ERR-0056 regression |
| 2026-11-03 | `ERP_Site_Facelift_v1.1.9.zip`, `ERP_Site_Facelift_Restore_v1.1.9.zip`, `ERP_Mockup_Review_v1.1.9.zip` | v1.1.10 | Never imported. Four pages wrote an apostrophe and the comparison did not treat `'`, `&#39;` and `&#x27;` as one (ERR-0056 open risk). Facelift v1.1.9 is kept as a historical backup-validation input for Restore v1.1.10 and as the negative case in the apostrophe regression |

Some archived ZIPs are still read as Update donors or test fixtures (see
[README.md](./README.md)). Keep them.

## Current release files

The list below must match `releases/` exactly (`tests.test_release_folder`).

<!-- release-files:start -->
- `ERP_Flow_Inventory_v1.0.1.zip`
- `ERP_Health_Check_v1.1.2.zip`
- `ERP_Intake_518000_v1.2.1.zip`
- `ERP_Intake_519000_v1.2.1.zip`
- `ERP_Intake_520000_v1.2.1.zip`
- `ERP_Intake_521000_v1.2.1.zip`
- `ERP_Intake_522000_v1.2.1.zip`
- `ERP_Intake_523000_v1.2.1.zip`
- `ERP_Intake_524000_v1.2.1.zip`
- `ERP_Intake_525000_v1.2.1.zip`
- `ERP_Intake_526000_v1.2.1.zip`
- `ERP_Intake_600000_v1.2.1.zip`
- `ERP_Intake_700000_v1.2.1.zip`
- `ERP_Intake_800000_v1.2.1.zip`
- `ERP_Intake_900000_v1.2.1.zip`
- `ERP_Intake_Contract_Check_v1.0.0.zip`
- `ERP_Intake_Error_Logging_v1.2.1.zip`
- `ERP_Mockup_Review_v1.1.10.zip`
- `ERP_PDF_Results_v1.2.0.zip`
- `ERP_Portal_Deploy_v1.0.2.zip`
- `ERP_Portal_Maintenance_v1.0.2.zip`
- `ERP_Portal_Refresh_v1.0.2.zip`
- `ERP_Processor_Worker_Update_v1.2.1.zip`
- `ERP_Processors_Dispatch_v1.2.2.zip`
- `ERP_Processors_Setup_v1.2.0.zip`
- `ERP_Procurement_Tracker_Only_v1.2.1.zip`
- `ERP_Reconciliation_v1.2.2.zip`
- `ERP_Site_Facelift_Restore_v1.1.10.zip`
- `ERP_Site_Facelift_v1.1.10.zip`
- `ERP_Site_Inventory_v1.1.0.zip`
<!-- release-files:end -->
