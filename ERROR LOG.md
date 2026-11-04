# Nessco ERP — Error Log

Living record of failures: package revisions that failed to build, test,
import or run, and defects found by diagnostic exports. It sits alongside
[README.md](./README.md) (architecture and work log) and
[CHAT HISTORY.txt](./CHAT%20HISTORY.txt) (decisions). Its purpose is to stop
the same mistake from being made twice.

## How to use this log

**Before building or revising any package:** read the
[Prevention rules](#prevention-rules) and search this file for the component
(e.g. `INTAKE`, `PROC-DISPATCH`, `PDF`, `FACELIFT`) and any error code you are
about to touch. If a past entry names a step that caused a failure, do not
repeat it.

**When something fails, add an entry.** That includes: local build or test
failures of a revision, import failures, failed or partial tenant runs,
diagnostic DEFECT/WARN findings, and false positives from our own tools.

Rules:

- One entry per distinct cause. Repeat occurrences go under the same entry as
  a new dated line, not a new entry.
- Never delete an entry. When it is resolved or proved wrong, change its
  status and add a dated note.
- Keep evidence levels distinct, using the Diagnostic Engine terms:
  `OBSERVED` (seen in an export, run or test output), `DERIVED` (computed from
  observed data), `INFERRED` (hypothesis), `OWNER-REPORTED`. A cause stays
  **Suspected** until confirmed in code, tests or tenant evidence.
- A local pass is not tenant acceptance. Do not mark an entry Resolved on a
  local test alone; use **Fixed locally** until the owner confirms a tenant run.
- No credentials, tokens, or unnecessary personal/business data.

Status values: `Open` · `Investigating` · `Fixed locally` · `Resolved`
(tenant-confirmed) · `Not a defect` · `Accepted` (known, by design).
An entry is closed when its status is `Resolved`, `Not a defect` or
`Accepted`. Entries with close criteria close only when all of them are met.

### Entry template

```
### ERR-NNNN — Short title
- Logged: YYYY-MM-DD HH:MM UTC · Status: Open
- Component / package: <component id> <package name and version>
- Stage: Local build | Local test | Import | Tenant run | Diagnostic export
- Evidence: <OBSERVED/DERIVED/INFERRED/OWNER-REPORTED> — <report/file/run id>
- Symptom: what was seen, with counts.
- Cause: Confirmed | Suspected — explanation.
- Do not repeat: the step or assumption that caused it.
- Fix / next step: what was or must be done, by whom.
- Regression: test or fixture that now guards it (or "none yet").
```

## Prevention rules

Lessons distilled from the entries below. Rules marked *(provisional)* rest
on a suspected cause and must be revisited when the entry is confirmed.

1. **Lookup columns are written as `<Name>Id` over SharePoint REST.** A
   written `ProjectId` against a live `Project` Lookup column is correct; any
   schema check must allow it. (ERR-0001)
2. **Do not delete or recreate ERP Projects rows that other lists look up.**
   Child rows keep the old numeric ID and silently fall out of reports.
   *(provisional)* (ERR-0002)
3. **Derive the project number from the project-root folder of the source
   path, not from document names or contents.** *(provisional)* (ERR-0003)
4. **Size diagnostic request budgets for the whole source estate** (10
   libraries / ~588k rows) and report what was skipped; a budget-limited
   export cannot support "not intaken" or "stalled" conclusions for the
   skipped libraries. (ERR-0004)
   **2026-11-02 note:** the whole estate is now covered by resumable Part
   runs (Health Check v1.1.2), not by a larger single-run cap; see rule 38.
5. **Do not rely on Power Automate admin endpoints** for flow lists or
   definitions under the run account; they return 403. Use portal exports.
   (ERR-0005)
6. **Never treat a successful cloud run as proof of valid output.** Verify
   stored byte length / content (PDF corruption history) and that the
   consumer flow is actually running before declaring a stage healthy.
   (ERR-0006)
7. **Every status a producer writes must have a consumer that moves it
   forward** (PENDING, RETRY_REQUIRED, Queued). A status with no running
   consumer becomes a silent backlog. (ERR-0006, ERR-0007, ERR-0009)
8. **Writers must handle source changes after intake** (edit, rename, move,
   delete); otherwise ERP rows go stale or orphaned. (ERR-0012)
9. **Normalize supplier names and reject non-vendor values at import.**
   (ERR-0013)
10. **Refresh the schema baseline before relying on schema-audit results**,
    and record who changed list settings. (ERR-0011)
11. **Identify deployed flows by export/fingerprint, not display name.**
    (ERR-0014)

Power Automate import and runtime rules (each has failed at least once):

12. **No `pattern` or `patternProperties` in any Parse JSON schema.** Do format
    checks in explicit conditions. This failed three times. (ERR-0015)
13. **Every expression under 8,192 characters.** Never inline canvases,
    lookup tables or long text. (ERR-0016)
14. **`substring()` start must be strictly less than the length**, and
    `int()` only on values already checked to be numeric. (ERR-0017, ERR-0018)
15. **Action names unique ignoring case; no literal blank Set Variable value;
    only real WDL function names.** (ERR-0022)
16. **No raw `<` in SharePoint formatter JSON.** A 502 can hide an XML error.
    (ERR-0021)
    **2026-11-03:** a saved CustomFormatter also comes back with `>` as
    `&gt;` (tenant inventory 2026-10-28). A formatter the flow compares
    exactly must contain no `<`, `>` or `&`; the Facelift row format is
    tested for this. (ERR-0056)
17. **Verify every field InternalName from a live inventory**; date writes must
    use the format that field path accepts, fixed per field. (ERR-0019,
    ERR-0020)
18. **Compare SharePoint read-backs after normalizing** URL encoding and case;
    never require fields SharePoint may omit (null) or regenerate (page
    Description). Cosmetic drift is a warning, not a stop after writes.
    (ERR-0023, ERR-0024)
    **2026-11-03:** normalize each re-spelling for its whole class, not for
    the values already seen. v1.1.8 allowed the trailing `;` SharePoint adds
    to inline styles only on the two colour styles, and stopped on the one
    other inline style (the Overview hero image). (ERR-0056)
19. **Upload files as binary; never through a string HTTP body.** (ERR-0030)
20. **Compare timestamps from one endpoint only.** (ERR-0031)
21. **Do not update a shared parent row from concurrent per-file runs.**
    (ERR-0032)
22. **Every lock needs a tested release path for failed and cancelled runs**,
    and every batch a request estimate against the ~6,000/day allowance.
    (ERR-0025)

Release process:

23. **When the platform rejects something, fix every builder and add it to
    the shared release gate**, not just the builder that failed. (ERR-0029)
24. **Make the simulator reproduce a tenant failure before fixing it.** A local
    pass is never acceptance. (ERR-0026)
    **2026-11-03:** the simulator must re-spell every value of a class the
    way SharePoint does. It re-spelled only the two colour styles, so v1.1.8
    passed locally and stopped in the tenant. (ERR-0056)
25. **Never rebuild under an existing version number**; bump the version or
    add `-rN`, and move superseded/broken ZIPs out of `packages/releases/`.
    (ERR-0028)
    **2026-11-02 clarification (owner rule):** when a fix version is built,
    move the version it supersedes to `packages/archive/` in the same change,
    repoint donor/fixture paths, and update `packages/checklist.md`.
    `tests.test_release_folder` checks the folders and the checklist list. It
    cannot catch a same-name rebuild; only a new version number prevents that.
26. **Run every generator and its tests immediately after editing it.**
    (ERR-0034)
27. **"Built" is not "deployed"**: confirm with an export before describing a
    version as live, and run setup flows before their dependants.
    (ERR-0033)
28. **After changing any shared builder helper, run the full suite** and
    regenerate every `powershell/` installer that embeds it. (ERR-0035)
    *(2026-11-02: when a fix makes a failing assertion pass, rerun the whole
    test. A failed assertion stops its test, so later checks in it never ran;
    the Portal installer drift hid a missing preview file for a week.)*
29. **Every run lock must be released on every stop path**, including
    prerequisite and preflight stops. Instructions must say how to confirm a
    lock is inactive *before* the owner deletes it. (ERR-0037)
30. **Never hand the owner a URL, command or value containing a placeholder**
    (`<LIST GUID>`, `<site>`). Fill in the real value, or say exactly
    where to get it, in the same step. (ERR-0039)
31. **The README must name the same failure codes as the built flow.** Take
    them from `python -m tools.diag error-codes`, not from memory.
    (ERR-0040)
    **2026-11-03:** the scanner missed readable stops whose message is built
    with `concat()` to name the page; four such codes, including the one that
    fired live, were unregistered until the scanner fix. (ERR-0056, ERR-0057)
32. **Before moving a file, check how it finds its own neighbors.** Search it
    for `__file__`, `$PSScriptRoot` and relative paths, and the builders for
    places that embed its source. Run the full suite before and after the
    move, and compare. (ERR-0044)
33. **Preserve the observed identity split in Update-only flow packages.**
    The manifest resource ID may differ from the flow definition's `name`/`id`;
    validate the package path/resource relationship and preserve the definition
    identity instead of assuming those IDs are equal. (ERR-0045)
34. **Before requesting evidence, inspect and reconcile the existing repo
    exports, diagnostic reports, screenshots and history.** Ask only for
    genuinely missing, time-bounded evidence; do not make the owner resend
    worker errors or status data already present. (ERR-0046)
35. **Never write `createArray()` with no arguments.** Initialize an empty
    array variable with a literal `[]` value. A zero-argument `createArray()` is
    tolerated only as an unreached `coalesce(...)` fallback; the simulator must
    not be trusted to catch it. (ERR-0048)
    **2026-11-02 clarification:** remaining fallback calls are latent failure
    paths, not an approved exception for new or revised packages.
36. **Trace all predecessor stages before calling a failure read-only.**
    A skipped processing loop does not rule out earlier polling/rotation
    writes. Do not advise leaving a failed flow enabled on that assumption.
    (ERR-0049)
37. **A selector that orders rows by a timestamp the run itself writes must
    skip every row a later write-free stop would reject.** Otherwise the stop
    leaves the timestamp unchanged and the same row is chosen on every run.
    Mirror each pre-claim check in the selector's filter, and test each one.
    (ERR-0047)
38. **A request budget must reserve what earlier reads already committed it
    to, and a budget stop must name what to resume.** Count the flow actions a
    request costs before raising a cap. Guard each read with the cost of the
    follow-up work it can create (for example a tracker copy), and write the
    unread scope in a form the next run accepts as input. (ERR-0004)
39. **Measure coverage per source from its own start, up to the export
    start.** Take each library's window from its own first ERP record (its
    intake flow began on its own date), not the site-wide first record. End it
    when the export started, because ERP lists are read before the sources.
    Report files outside the window separately; they are not misses. (ERR-0008)
40. **A release scan must fail on unreadable flow content.** Skip only a
    positively identified non-flow bundle, not every `ValueError`; JSON parse
    errors also inherit from it. Cover malformed standalone and nested flows
    in the gate tests. (ERR-0029)
41. **Validate each List web part's actual list, view and root independently
    of its label.** A multi-list canvas cannot reuse a single primary-list
    placeholder. Apply/readback equality and package/preview parity can both
    pass while the same wrong binding is reproduced. Cover distinct lists in
    preflight, apply, backup and version-compatible Restore. (ERR-0052)
42. **Mockup rows and columns must come from the declared list/view contract.**
    Do not combine a package-derived heading with another list's sample data.
    Measure local mobile overflow separately from native SharePoint acceptance.
    Check open-menu bounds and clipping, not just the closed-page width.
    (ERR-0053, ERR-0054, ERR-0055)
43. **A package that writes to SharePoint and then checks the readback must
    allow for every way SharePoint re-spells what it wrote, for the whole
    class.** Before shipping, list each kind of value the package writes
    (page text, inline styles, links, web-part data, view formatters,
    navigation titles, page Description) and how SharePoint stores it. The
    comparison and the local simulator must both cover each re-spelling for
    every value of that kind, not value by value. A passed Preflight does
    not test this, because it writes nothing; the Apply's readback is the
    first real test. A written construct with neither a saved tenant
    readback nor a whole-class rule is a named risk, resolved before the
    owner runs the Apply. Known re-spellings (OBSERVED unless noted):
    - Inline styles: `:` becomes `&#58;` and a `;` is added at the end.
    - Text: `:` becomes `&#58;`. Apostrophes: not yet seen (ERR-0056 open
      risk). Since v1.1.10 (2026-11-03): every comparison treats `'`,
      `&#39;`, `&#x27;` and `&apos;` as one; packaged text has no
      apostrophe; and a test limits page text to characters seen in live
      readbacks.
    - Web-part data: `{` and `}` become `&#123;` and `&#125;`.
    - URLs: spaces become `%20`; compare them without regard to case.
    - Saved view formatters: `>` comes back as `&gt;`.
    - Page Description: may be dropped or regenerated.
    - Navigation titles: `&` may come back as `&amp;` (precaution, not seen).
    (ERR-0023, ERR-0024, ERR-0056)
44. **Write each web part in the form SharePoint itself saves, and preview
    what SharePoint renders.** Before shipping a web-part type, compare our
    markup with a saved tenant readback of the same type made in the
    SharePoint editor (for Quick Links: every name and URL repeated in
    `data-sp-htmlproperties`). The preview must read the same parts
    SharePoint reads, and must draw navigation in the live node order with
    the bar's overflow. A passed readback only proves SharePoint kept our
    markup, not that it renders it. (ERR-0058, ERR-0059; the Quick Links
    cause is still Suspected, so this rule is a precaution for it.)

## Entries

### Source: ERP Health Check export, 2026-10-27

Export `ERP-Health-20261027T154236Z-08584084911298665961041856549CU13`
(COMPLETE_WITH_ERRORS; 55 lists, 10 source libraries / 588,047 source rows,
995 requests, 8 export errors). Analyzed offline with
`python -m tools.diag health`. Report:
[health-report.md](./diagnostics/health/ERP-Health-20261027T154236Z-08584084911298665961041856549CU13/health-report.md);
combined PDF:
[ERP_Diagnostic_Results_2026-10-27.pdf](./diagnostics/pipeline/Diagnostic%20results/ERP_Diagnostic_Results_2026-10-27.pdf).
Combined counts: 6 DEFECT, 230 WARN, 7 INFO. Owner reviewed the report on
2026-10-28 and agreed with the defect identifications; ERR-0001 below records
a later correction for three of the six.

### ERR-0001 — Analyzer false positive: lookup `<Name>Id` writes flagged as missing fields
- Logged: 2026-10-28 14:20 UTC · Status: Fixed locally (2026-11-02; tenant data was never affected)
- Component / package: Diagnostic Engine `tools/diag/health.py` (`check_schema`)
- Stage: Diagnostic export analysis
- Evidence: DERIVED — 3 × `DEFECT FIELD_WRITTEN_NOT_IN_LIVE_SCHEMA`:
  ERP Material Demand Lines `ProjectId`, `RequisitionId`; ERP Requisitions
  `ProjectId`. OBSERVED in
  `tools/diag/registry/schema_baseline_20261020.json`: Material Demand Lines
  has `Project` and `Requisition` (Lookup); Requisitions has `Project`
  (Lookup). OBSERVED in the same report: those rows store `"ProjectId": 3`,
  so the writes landed.
- Symptom: Three of the six DEFECTs in the 2026-10-27 report (and the PDF)
  are not real write failures.
- Cause: Confirmed — `check_schema` compares written field names directly
  with live InternalName/Title and does not recognize the SharePoint REST
  convention that a Lookup column `X` is written as `XId`.
- Do not repeat: Do not "fix" flows or add `ProjectId`/`RequisitionId`
  columns in the tenant based on this finding.
- Fix / next step: `check_schema` now accepts `XId` when live `X` is a
  Lookup/User field. Re-run analysis on the retained summary; older reports
  remain historical evidence.
- Regression: `tests.test_diag_pipeline` accepts valid Lookup/User ID writes
  and still flags a genuinely missing field.
- Update 2026-11-02 14:37 UTC: focused tests pass. The fix is local analysis
  behavior only; it does not change tenant data or establish tenant acceptance.

### ERR-0002 — Material Demand Lines and Requisitions point at deleted ERP Projects
- Logged: 2026-10-28 14:20 UTC · Status: Investigating (cause confirmed; 8 child rows still to re-point)
- Component / package: PROC-DISPATCH / PROC-HANDOFFS (writers); ERP Projects
- Stage: Tenant run (found by diagnostic export)
- Evidence: DERIVED — `LOOKUP_TARGET_MISSING`: 4 ERP Material Demand Lines
  and 4 ERP Requisitions rows have Project = ERP Projects IDs 3 and 4, which
  no longer exist. Examples: Requisitions `PR 625003-101`, `PR 625003-099`,
  `PR 625003-100`; Demand Lines `SI-PROJECTS|625003-100|PR 625003-101|1`.
- Symptom: Reports grouped by project silently drop these rows.
- Cause: Suspected — ERP Projects rows 3 and 4 were deleted or recreated
  after the child rows were written (project 625003). Who/what deleted them
  is not established.
- Do not repeat: Deleting/recreating ERP Projects rows without re-pointing
  their child lookups. *(provisional)*
- Fix / next step: Owner to supply ERP Projects version history / recycle
  bin for IDs 3–4; then re-point the 8 child rows to the current 625003
  record (ERP-owned data only).
- Regression: none yet.
- Update 2026-10-28 14:57 UTC: DERIVED from `samples/erp-exports/` (10/15 CSVs). At that
  time the same child rows pointed at ERP Projects named `625003-100` (3
  rows) and `625003-097` (1 row). Both existed in ERP Projects alongside
  `625003`. The counts and titles match the 10/27 findings for IDs 3 and 4
  exactly. So IDs 3–4 were very likely the `625003-100` and `625003-097`
  rows: requisition numbers written as project numbers, deleted later.
  Revised suspected cause: the producer (PROC-HANDOFFS/Dispatch) parsed the
  requisition-folder number as the project number and created extra
  projects. The real project is `625003`. Fix the producer, then re-point
  the 8 children to 625003. Still open: who deleted IDs 3–4 and when (site
  recycle bin), and whether the current code still parses `625003-NNN` as
  a project number.
- Update 2026-10-28 15:01 UTC: OWNER-REPORTED — the owner is the only person who deletes,
  and deleted `625003-097` and `625003-100` because they belong to the
  parent project 625003 Kaskida. OBSERVED (10/15 CSV): both rows were
  created on 10/7 (Last Source Sync 8:25 and 8:34 AM) with no Source Project
  URL. `PR 625003-102`, synced at 8:49 AM the same day, was correctly
  assigned to `625003`. Current Live Intake (`Project_Number_From_Folder`)
  accepts only a 6-digit number as a project number.
  Cause: Confirmed — an early 10/7 producer stored requisition-suffix
  numbers as projects. That was fixed the same day. Deleting the rows was
  correct, but their 8 child rows were not re-pointed first, so they lost
  their project.
  Next: re-point 4 Requisitions and 4 Material Demand Lines to `625003`.
  This is ERP-owned data, edited by the owner. Prevention rule 2 applies to
  future deletions.
- Update 2026-10-28 16:40 UTC: OBSERVED in the complete 10/28 RECORDS export:
  the current ERP Projects row is ID 2, ProjectNumber `625003`; all 4 affected
  Requisitions and 4 Material Demand Lines still point to ProjectId 3 or 4.
  Row-level IDs and the current target are now available for an owner-reviewed
  repair.
- Update 2026-11-02 14:16 UTC: OBSERVED in the 10/28 RECORDS export: ERP
  Requisitions IDs 1–3 (`PR 625003-101`, `-099`, `-100`) and ERP Material
  Demand Lines IDs 1–3 have ProjectId 3; Requisition 4 (`PR 625003-097`) and
  Demand Line 4 have ProjectId 4. Neither project exists; the target is ERP
  Projects ID 2 (`625003`). OBSERVED in the W45 Operations Report (generated
  2026-11-02 13:46 UTC): ERP Requisitions count 10, but its requisition
  register lists only IDs 5–10, and 625003 shows 2 requisitions. INFERRED:
  the 8-row repair is not done yet. Owner steps: `packages/checklist.md`,
  "Data repairs".

### ERR-0003 — Processing Queue rows carry the wrong project number
- Logged: 2026-10-28 14:20 UTC · Status: Open
- Component / package: INTAKE-525000 (v1.2.0) → ERP Processing Queue
- Stage: Tenant run (found by diagnostic export)
- Evidence: DERIVED — `PROJECT_MISMATCH`: 3 of 1,841 rows (IDs 785, 786,
  787) have ProjectNumber `525007`, but the files sit under
  `525000 Projects/525006 - McDermott - 2GW BalWin4/Documentation/_Transmittals/In/2026-10-23 360536-MDR-TRN-NE558-000665/`.
  Overall project accuracy 5,534 of 5,548 rows (99.8%).
- Symptom: Three transmittal documents filed against the wrong project.
- Cause: Suspected — the project number came from something other than the
  project-root folder (file/transmittal name or a stale mapping). Not yet
  confirmed in the builder code.
- Do not repeat: Deriving project number from anything but the root folder.
  *(provisional)*
- Fix / next step: Trace ProjectNumber derivation in the intake/handoff
  builder; correct the 3 ERP rows once the cause is confirmed.
- Regression: none yet.
- Update 2026-10-28 14:57 UTC: The repo CSVs cannot answer this one. The newest Processing
  Queue CSV is from 10/22 (439 rows). Rows 785–787 are 10/23 transmittals
  (`…/In/2026-10-23 360536-MDR-TRN-NE558-000665/…`) created after that export.
  In the 10/22 CSV, all 12 rows with 525007 sit in the 525007 LanWin1 folder,
  and 0 rows show a number/folder mismatch. A current CSV is needed.
- Update 2026-10-28 16:40 UTC: OBSERVED in the 10/28 RECORDS export, items
  785–787 have `ProjectNumber=525007` and stored `SourcePath` under
  `525007 - McDermott - 2GW LanWin1`; they were created 10/23. The 10/27
  Health Check matched those rows to the same source files by source identity
  and observed the files under project-root `525006`. This supports a source
  move after intake (or another source-location change), rather than proving
  the intake producer parsed the project number incorrectly. Exact move
  time/cause is unverified. Do not edit the three ERP rows or change the
  producer based on this finding alone; inspect source version/history and
  validate move-aware reconciliation first.

### ERR-0004 — Health Check export ran out of request budget
- Logged: 2026-10-28 14:20 UTC · Status: Fixed locally (v1.1.2, 2026-11-02);
  tenant acceptance pending
- Component / package: HEALTH `ERP_Health_Check_v1.1.0.zip` (10/27 tenant run);
  fix in `ERP_Health_Check_v1.1.2.zip`
- Stage: Tenant run
- Evidence: OBSERVED — `EXPORT_COMPLETE_WITH_ERRORS`, 8 × `EXPORT_NOT_READ
  REQUEST_BUDGET_REACHED` after 995 requests: list/items for source
  libraries `37a5a269…`, `43af5797…`, `1e65178c…`; items for `494e1496…`;
  one PO tracker `452ff07e…`. OBSERVED — `ROWS_DIFFER_FROM_ITEMCOUNT` on
  Intake Log (3309 vs 3305), Processing Queue (1959 vs 1952), Source
  Documents (2173 vs 2171): items changed during the run.
- Symptom: Part of the source estate was not read; per-library coverage for
  those libraries is incomplete. Run took about 2 hours.
- Cause: Confirmed — fixed request budget smaller than the estate needs.
- Do not repeat: Shipping a diagnostic flow with a fixed budget without
  checking it against the library/row count; drawing conclusions about
  unread libraries.
- Fix / next step: v1.1.1 fixes the empty Set Variable values and zero-argument
  array fallbacks, but does not change the request budget. Design a
  configurable or resumable budget for v1.1.2; do not blindly rerun.
- Regression: `tests.test_health_check` guards the nonblank values and
  explicit empty-array variable. Budget behavior still has no regression.
- Update 2026-11-02 14:37 UTC: v1.1.1 built and v1.1.0 archived. The package is
  not deployed; the 10/27 incomplete export remains the latest tenant evidence.
- Update 2026-11-02 15:53 UTC: **v1.1.2 built** (SHA-256
  `a8f032e7a7522e2d08189bf35e2ad07882327ea1d8b02ec0b26e540056f8d248`);
  v1.1.1, never imported, archived. Evidence level: local build and simulator
  tests only.
  - Design: the 996-request cap stays. On the simulator fixtures one counted
    connector request costs about 4.3 to 5.9 flow actions (ALL 564 actions/121
    requests, ERP 252/43, SOURCE 349/81), so a capped run is already near the
    approximately 6,000 shared daily Power Platform requests (DERIVED, not
    tenant-measured). Raising the cap would starve other flows.
  - Instead the run is split and resumable. Trigger input **Part** is `ALL`
    (default), `ERP` or `SOURCE`; ALL/SOURCE take an optional comma-separated
    list of 6-digit source library numbers. A bad Part, a list with ERP, or an
    unknown number stops before any read or write (`HEALTH STOP: ...`).
  - Source reads keep `2*min(trackers found + 1, 30)` requests back, so the
    PO Tracker found on the last page read can still be copied. On 10/27 the
    only tracker copy (`452ff07e…`) was lost to the budget (OBSERVED). A
    budget-start sweep in the simulator showed the formula without `+1` lost
    a copy at 23 of 71 start points; the shipped formula lost none.
  - `COMPLETE.json` adds `part`, `requestedLibraries`, `sourceLibraries` and
    `resumeLibraries` (unread libraries, ready to paste into a Part SOURCE run).
  - `python -m tools.diag health <ALL or ERP export> <SOURCE export> ...`
    merges the runs. For each library it takes the latest run that read it
    fully, else the latest attempt with its errors. A tracker error clears
    only when a run copied that file. New findings: `EXPORT_MERGED`,
    `SOURCE_PART_NOT_READ`, `RESUME_SOURCE_LIBRARIES`.
  - Known limit: if one page finds two or more new trackers just as the
    budget runs out, the extras can still be `NOT_READ` (recorded, and
    simulator-asserted).
  - Regression: 7 new `tests.test_health_check` tests (part choice, input
    stops, reserve sweep, reserve removed must fail, resume run) and 8 new
    `tests.test_diag_health` merge tests. Each of 5 merge rules was broken on
    purpose and a test failed each time. Both suites: 14/14 pass.
  - Next: owner imports v1.1.2 as **Create as new**, runs Part ALL, and, if
    `resumeLibraries` is not blank, a Part SOURCE run on another day; then
    sends both exports. Not tenant-accepted until then.

### ERR-0005 — Flow Inventory cannot read flow definitions (HTTP 403)
- Logged: 2026-10-28 14:20 UTC · Status: Open
- Component / package: FLOW-INVENTORY `ERP_Flow_Inventory_v1.0.1.zip` (current local build)
- Stage: Tenant run
- Evidence: OBSERVED — export
  `ERP-Flows-20261027T191625Z-08584084783003071259142001155CU24`,
  COMPLETE_WITH_ERRORS: admin flow list and definition requests returned
  HTTP 403 `EnvironmentAccessDenied` for environment "Nessco Group
  (default)". 29 owned flows listed, 0 definitions.
- Symptom: No deployed-vs-built definition comparison possible; component
  matches are by display name (INFERRED).
- Cause: Confirmed — the run account lacks maker/admin rights for those
  admin endpoints.
- Do not repeat: Designing collection that depends on admin endpoints; asking
  for broader tenant permissions as the default fix.
- Fix / next step: Use portal flow exports (`flow-diff`) for definitions.
- Regression: `tests.test_flow_inventory` guards explicit empty-array handling;
  it does not test the tenant's admin endpoint permissions.
- Update 2026-11-02 14:37 UTC: v1.0.1 built and v1.0.0 archived. The package is
  not deployed; the HTTP 403 and portal-export workaround remain.

### ERR-0006 — PDF pipeline backlog and failures
- Logged: 2026-10-28 14:20 UTC · Status: Open
- Component / package: PDF-RESULTS v1.0.6 (Stopped), Procurement PDF branch,
  ERP PDF Queue, worker Update v1.2.1 (local build)
- Stage: Tenant run
- Evidence: OBSERVED — ERP PDF Queue: 50 `WorkerFailed`, 4 `Rejected`;
  DERIVED — 406 `Queued` unchanged for more than 24 h (oldest 2026-10-20
  12:23 UTC). Flow Inventory: ERP PDF Results **Stopped**. README
  (2026-10-20): all 51 staged PDFs had wrong byte counts / binary-to-text
  corruption; v1.0.6 switched to binary CreateFile/UpdateFile with a
  stored-length check.
- Symptom: PDFs reach ERP PDF Queue and go no further (e.g. 523000: 100 PDFs).
- Cause: Confirmed in part — the 10/27 Flow Inventory shows PDF Results
  Stopped, so results cannot be imported through that consumer. WorkerFailed
  cause was not read at initial logging; see the 10/28 row-level update below.
- Do not repeat: Treating successful cloud runs as proof of valid PDFs;
  re-enabling PDF Results before the damaged jobs have a controlled recovery.
- Fix / next step: Verify whether the prepared Results v1.2.0 update was
  imported and enabled after the 10/27 snapshot. Recover damaged jobs only
  through the documented controlled procedure; do not bulk-retry or blindly
  re-enable the old Results flow.
- Regression: v1.0.6 stored-length check (local).
- Update 2026-10-28 14:57 UTC: DERIVED from `diagnostics/pipeline/ERP output/ERP PDF Queue
  (1).csv` (10/26, 137 rows). All 23 WorkerFailed rows at that time had
  `ValueError: Input is not fully synced: byte count differs from the
  manifest`. The 114 Queued rows said `Manifest published. Awaiting
  workstation.` Suspected cause: the workstation worker read local synced
  copies before the sync finished, and the worker then went unrun. Whether
  the 10/27 count of 50 has the same message needs a current CSV.
- Update 2026-10-28 17:12 UTC: the already-present complete 10/28 RECORDS
  inventory (`ERP-Inventory-20261028T154303Z-08584084047028355009518096721CU09`)
  supplies that current row evidence: 580 PDF Queue rows — 526 `Queued`, all
  saying "Manifest published. Awaiting workstation"; 50 `WorkerFailed`, all
  with `ValueError: Input is not fully synced: byte count differs from the
  manifest`; and 4 `Rejected` for invalid project-folder identifier or PDF
  size. The 10/27 Flow Inventory separately records PDF Results `Stopped` at
  v1.0.6, while the v1.2.0 update was prepared but live deployment is not
  confirmed. No new worker-log request is needed to establish those 50
  recorded failure messages. Their underlying sync cause and any post-10/27
  Results state/run remain unverified.
- Update 2026-11-02 14:49 UTC (offline fix): `po_automation_worker.py` now
  retries source stat/read/stability checks for up to 60 seconds at 5-second
  intervals when the local synced copy is incomplete. A timeout remains a
  visible failed attempt and the existing three-attempt terminal behavior is
  unchanged. Late-sync and never-sync regressions pass. Regenerated the
  embedded `ERP PDF Automation.ps1` installer and built standalone worker
  Update v1.2.1; the superseded handoffs bundle moved to `packages/archive/`.
  An initial test caught the stale generated installer; after regeneration,
  86 document-processor/worker tests pass. Owner must run the worker update,
  restart the scheduled task and confirm live behavior. Existing WorkerFailed
  and corrupted jobs still need controlled recovery; Results deployment and
  the Dubai outcome remain unverified.

### ERR-0007 — Processing Queue PENDING backlog
- Logged: 2026-10-28 14:20 UTC · Status: Investigating
- Component / package: PROC-DISPATCH v1.2.0 (Started, recurrence)
- Stage: Tenant run
- Evidence: DERIVED — 1,175 Processing Queue rows `PENDING` unchanged for
  more than 24 h (oldest 2026-10-22 14:03 UTC); 1 `WAITING_CONTENT` (oldest
  2026-10-23); 5 `UNSUPPORTED`, 1 `FAILED`. OBSERVED earlier: Dispatch run on
  2026-10-21 selected 0 items (README). 54 `STALLED_BEFORE_TARGET_LISTS`
  findings; e.g. 600000 Projects: 939 files referenced, 0 reached a target
  list; 519000: 80/0; 520000: 64/0.
- Symptom: Rows are queued but Dispatch is not advancing them.
- Cause: Suspected — Dispatch selection filter or recurrence not matching
  these rows; or rows are file types with no processor (.dwg/.xlsx/.docx),
  which may be by design. Run history needed.
- Do not repeat: Accepting an empty Dispatch run (`selected: 0`) as healthy
  when PENDING rows exist.
- Fix / next step: At initial logging, request Dispatch run history and a
  queue export to compare the live filter with pending rows. The queue export
  was subsequently supplied; see the 17:12 update below. Do not request it
  again. Only a Dispatch run after backlog accumulation and deployment/
  enabled-state confirmation remain.
- Regression: none yet.
- Update 2026-10-28 17:12 UTC: the existing 10/28 RECORDS inventory and
  10/27 Health Check already provide the row/status evidence. In the 10/28
  inventory, 2,352 Processing Queue rows break down to 1,863 `PENDING`, 282
  `SUPERSEDED`, 186 `REGISTERED`, 8 `WAITING_CONTENT`, 7 `WAITING_WORKER`,
  5 `UNSUPPORTED` and 1 `FAILED`. The same inventory has 3,699 Intake Log
  rows, including `NEEDS_PROCESSOR_BUILD` 1,794 and `NEEDS_MAPPING` 962.
  The 10/27 Health Check independently reported 1,542 `PENDING` of 1,959
  exported queue rows and 54 `STALLED_BEFORE_TARGET_LISTS` findings. This is
  direct evidence that work is not reaching downstream lists; the old
  `selected: 0` run alone does not identify whether the cause is deployment,
  recurrence, selection, or upstream status. The 10/28 Site Contents screenshot
  later shows 2,453 queue items, a count only. Do not ask the owner to resend
  queue exports already in the repository. Remaining evidence is a Dispatch
  run history after the backlog accumulated, plus confirmation whether the
  corrected v1.2.0 package was imported/enabled after the 10/27 Flow Inventory.
- Update 2026-10-28 18:30 UTC: Cause narrowed (Confirmed from the 10/28
  RECORDS export; no run history needed). Rows leaving PENDING per day,
  10/22–10/27: 72, 71, 69, 71, 71, 71. That is exactly the `$top=3` hourly cap,
  so Dispatch is running and selecting. Inflow was 21–581 rows/day (about
  330/day average). All 1,863 PENDING rows are at ProcessorVersion 1.2.0 with
  LastCheckedAt 1900-01-01 (never checked).
  - The 1,863 rows cover only 958 distinct files. 905 are older versions of a
    file that already has a newer PENDING row, so they can only become
    SUPERSEDED. One file has 121 queued versions.
  - 1,681 of the rows are metadata-only families. Only about 38 latest-version
    rows have a business route: 29 PO PDFs, 7 PR XLSX and 2 trackers.
  - Strict FIFO selection (`LastCheckedAt asc, Id asc`) holds those business
    rows behind the metadata and stale backlog.
  - A metadata-only row costs about 32 actions, so the inflow alone is worth
    more than the ~6,000/day allowance. Raising `$top` by itself is not a safe
    fix (Prevention rule 22).
  - Fix in progress: dispatcher revision with business-first selection and a
    low-cost supersede of stale versions, within the current action budget.

### ERR-0008 — Source files changed since intake but not in any ERP list
- Logged: 2026-10-28 14:20 UTC · Status: Investigating
- Component / package: INTAKE-521000 … INTAKE-526000 (v1.2.0)
- Stage: Tenant run
- Evidence: DERIVED — `SOURCE_NOT_INTAKEN` for files modified after the
  first Intake Log record (2026-10-12): 525000 = 14,387; 523000 = 536;
  524000 = 449; 526000 = 401; 522000 = 158; 521000 = 31. Also
  `PROJECT_FOLDER_NOT_IN_ERP`: 53 project-root folders have no ERP Projects
  record (e.g. 519007, 520001, 521002…); 11 Intake Log rows have an empty
  project.
- Symptom: Large gaps between source activity and ERP intake.
- Cause: Suspected — intake trigger scope/filters, bulk metadata changes in
  the source, or the 2026-10-12 start predates some intake flows. Some
  libraries were budget-limited (ERR-0004).
- Do not repeat: Reporting intake coverage without checking it against the
  source roots.
- Fix / next step: Confirm per-library intake trigger configuration and
  intake start dates; check the 525000 spike for a bulk source change.
- Regression: none yet. (Superseded 2026-11-02 16:05 UTC: see the update
  below; `tests.test_diag_health.HealthIntakeWindowTests`.)
- Update 2026-11-02 16:05 UTC (Status stays Investigating; analyzer part fixed
  locally):
  - Triggers, OBSERVED from saved ZIPs: all 13 Intake v1.2.1 ZIPs and all 26
    saved v1.2.0 definitions (13 standalone, 13 in the handoffs bundle) have
    the same trigger. It is "When a file is created or modified (properties
    only)" (`GetOnUpdatedFileItems`), polls every 5 minutes, splits on
    `body/value`, runs with concurrency 3 and has no trigger conditions. Each
    trigger's library GUID matches its root. The deployed definitions can't be
    read (ERR-0005, HTTP 403), and `packages/exports/OneDrive_1_10-21-2026.zip`
    is corrupt. Saved-package settings are therefore ruled out as a
    per-library difference, but the live settings are not proven.
  - Start dates, OBSERVED: the 10/27 Flow Inventory shows all 13 intake flows
    created on 10/21 between 17:42 and 17:56 UTC. In the 10/28 RECORDS export,
    each library's first Intake Log row is at a different time: 600000 10/12
    20:07 (an earlier flow; 1,330 rows before 10/21), 524000 10/21 18:53,
    526000 10/21 19:12, 523000 10/22 00:41, 522000 10/22 06:38, 525000 10/22
    07:21, 521000 10/22 10:13 and 800000 10/23 14:40. 518000, 519000, 520000,
    700000 and 900000 had no Intake Log rows by 10/28.
  - Cause of most of the counts, Confirmed (analyzer defect): the analyzer
    measured every library from the site's first Intake Log row (10/12, from
    600000 only). The counts for 521000–526000 therefore include 9–10 days
    before those flows existed. 27 of the 30 example files in the 10/27 summary
    predate their own library's first row. Of the other 3: one 523000 file was
    modified after the Health export started (the ERP lists are read first),
    and two (523000 10/27 07:40; 525000 `.dwg` 10/26 09:52) are possible real
    misses. Intake does not skip `.dwg` files; they are classified as DRAWING.
  - Fixed locally (`tools/diag/health.py`):
    - Each library's window now starts at its own first Intake Log record,
      matched by file key or by the library token in
      SourceRecordKey/SourcePath/Title. The site start is used only when the
      library has no rows, and the report says so.
    - The window ends when the export started (`modifiedAfterExportStart`).
    - New INFO `SOURCE_CHANGED_BEFORE_LIBRARY_INTAKE` for files outside the
      window, and new INFERRED INFO `SOURCE_BULK_CHANGE_SUSPECTED` when 50 or
      more unreferenced files share one modified minute.
    - The not-intaken findings carry a change profile (per day, top editors,
      top folders, largest same minute).
    - Tests: 5 new and 2 updated in `tests.test_diag_health`. A global window,
      no export cutoff, and a threshold of 49 or 51 each fail a test.
  - Not recomputed: the raw 10/27 Health ZIP is not on this machine, so the
    corrected counts and the 525000 profile (14,387 files) cannot be produced
    offline. The next Health v1.1.2 export analyzed with this analyzer gives
    them.
  - INFERRED, unverified: a polling "created or modified" trigger does not
    replay files changed before the flow was created. If so, files changed
    before each library's start are a reconciliation backfill matter, not an
    intake fault. Also unverified: whether concurrency 3 with splitOn caused
    skipped work on busy polls.
  - Next evidence (owner):
    - the Health v1.1.2 export (Part ALL, plus Part SOURCE if
      `resumeLibraries` is set);
    - the run history for intake 525000 and 523000 for 10/26–10/27;
    - whether 518000, 519000, 520000, 700000 and 900000 had any intake runs
      (they had no Intake Log rows).

### ERR-0009 — Retry states with no consumer (Intake Log)
- Logged: 2026-10-28 14:20 UTC · Status: Open
- Component / package: INTAKE-* / RECON
- Stage: Tenant run
- Evidence: OBSERVED — Intake Log: 15 `IntakeStatus = ERROR`, 16
  `ProcessStatus = ERROR`; DERIVED — 14 `RetryStatus = RETRY_REQUIRED`
  unchanged since 2026-10-12 20:08 UTC; 1 `RETRY_EXHAUSTED` since
  2026-10-13 14:19 UTC. ERP Source Documents: 1 `AttentionStatus = ERROR`.
- Symptom: Errored intake rows are marked for retry but never retried.
- Cause: Suspected — reconciliation is manual-only (recurrence OFF by
  decision), so nothing picks up RETRY_REQUIRED automatically.
- Do not repeat: Writing a retry status without a scheduled or documented
  manual consumer.
- Fix / next step: Read the 15/16 error messages; decide whether a manual
  reconciliation run is the intended path.
- Regression: none yet.
- Update 2026-10-28 14:57 UTC: DERIVED from the 10/26 Intake Log CSV (1,330 rows). There
  were 12 ProcessStatus=ERROR rows. 10 date from 10/12–10/13, the live
  intake column-name failures (ERR-0019). Two are newer: a 10/20
  ReviewComments file and a 10/21 "Draft Invoice Sparta CCTV…". All 12 have
  blank LastError and blank ProjectNumber, and RetryCount is 0 on the 11
  RETRY_REQUIRED rows. New finding: error rows record no reason, which is a
  logging gap. The CSV also shows `Source editor` columns, confirming
  ERR-0027.
- Update 2026-10-28 16:40 UTC: OBSERVED in the complete 10/28 RECORDS export:
  16 distinct Intake Log items have ERROR/retry states; all 16 have an empty
  `SourceError` value (the field's display name is `LastError`). This includes
  item 3134 created 10/27, so the logging gap is not limited to the older
  10/12–10/13 errors. IDs, statuses, retry counts and timestamps are available
  for a scoped trace; no automated retry is implied.
- Update 2026-10-28 16:53 UTC: CONFIRMED from the 10/28 schema baseline and
  v1.2.0 package inspection — `SourceError` is an optional writable Note field,
  but the v1.2.0 intake CATCH omits it from the error update. Prepared
  `ERP_Intake_Error_Logging_v1.2.1.zip` with 13 Update-only watcher revisions
  that preflight this exact field and capture the failed orchestration scope's
  error message. Local tests/package validation pass; no tenant deployment or
  acceptance. Historical error rows remain unchanged, and retry scheduling
  remains a separate unresolved decision.

### ERR-0010 — Fields that writers set are empty everywhere
- Logged: 2026-10-28 14:20 UTC · Status: Open
- Component / package: PROC-DISPATCH / PROC-HANDOFFS; INTAKE-*; FACELIFT,
  PORTAL-*, RESTORE
- Stage: Tenant run
- Evidence: DERIVED — `FIELD_NEVER_FILLED` (18): ERP Invoices (2 items) —
  Currency, DueDate, GrossAmount, InvoiceDate, InvoiceDirection,
  InvoiceNumber, NetAmount, PartyReference, PoNumber, TaxAmount all empty;
  ERP Invoices 2 `ValidationState = UNVERIFIED`; Material Demand Lines —
  Notes, VendorPartNumber; Requisitions — `SupplierNo_x002e_2`; Processing
  Queue — RunOwner empty on all 1,959; Portal Control — RunOwner, StartedAt,
  PreviousSnapshot, SnapshotKey. ERP Document Register: 183 `UNVERIFIED`.
- Symptom: Invoice rows exist but carry no invoice data; audit fields unset.
- Cause: Suspected — extraction produced no values (invoice), or the flows
  write these only on paths not yet exercised. Requisitions'
  `SupplierNo_x002e_2` (encoded "SupplierNo.2") may be a mis-targeted name.
- Do not repeat: Counting a created row as a successful extraction.
- Fix / next step: Check the 2 invoices' source PDFs and the processor's
  extraction output; confirm the Requisitions supplier field mapping.
- Regression: none yet.

### ERR-0011 — Schema drift from the 2026-10-20 baseline
- Logged: 2026-10-28 14:20 UTC · Status: Open
- Component / package: ERP lists (tenant settings); `schema_baseline_20261020.json`
- Stage: Diagnostic export analysis
- Evidence: DERIVED — 6 × `SCHEMA_SHAREPOINT_FIELD_CHANGED`: ERP Intake Log
  and ERP Staging `Modified` Indexed; ERP Material Demand Lines `Title`
  Required, EnforceUniqueValues, Indexed, and `LinkTitle`.
- Symptom: Live list settings differ from the recorded baseline.
- Cause: Suspected — list settings were changed (possibly by Processors
  Setup's schema validation or manually) after the baseline was taken.
- Do not repeat: Trusting schema-audit results against an outdated
  baseline.
- Fix / next step: Identify who/what changed them; if intended, refresh the
  baseline.
- Regression: none yet.
- Update 2026-10-28 15:57 UTC — Status: Resolved (explained; baseline refreshed).
  - OBSERVED: the 10/28 SCHEMA inventory (`…152517Z…CU02`) shows the same
    six changes against the 10/20 baseline. No list was removed, and 22 were
    added.
  - Confirmed (code): Material Demand Lines `Title` gained Required, Indexed
    and EnforceUniqueValues. Processors Setup v1.2.0 does this on purpose in
    `Ensure_Demand_Unique_Key` (`tools/build_document_processors.py`), and
    the step is verified by the `DEMAND_KEY_NOT_UNIQUE` check.
  - OBSERVED, cause unverified: LinkTitle's display name went from
    "Demand Line key" to "Title". "Demand Line key" now appears only in the
    list's content type. Suspected to be SharePoint resetting the computed
    link column when the Title field is updated. Cosmetic only.
  - Cause unverified: `Modified` became Indexed on Intake Log and Staging.
    None of our builders sets this. Suspected SharePoint automatic indexing.
    Harmless to the flows.
  - The new baseline is `tools/diag/registry/schema_baseline_20261028.json`
    and is now the tools' default. The 10/20 file is kept.

### ERR-0012 — Stale, orphaned, renamed and duplicate ERP rows
- Logged: 2026-10-28 14:20 UTC · Status: Open
- Component / package: INTAKE-* / PROC-* (no change handling after intake)
- Stage: Tenant run
- Evidence: DERIVED — `STALE_RECORD`: Processing Queue 1,080 of 1,833;
  Intake Log 637 of 2,550; Document Register 25 of 180. `ORPHAN_RECORD`
  (source path gone): Source Documents 806; Intake Log 239; ERP Projects 22;
  Processing Queue 11. `FILE_NAME_MISMATCH`: Processing Queue 169.
  `DUPLICATE_SOURCE_ROWS`: Processing Queue 292 files, Intake Log 240,
  Document Register 3.
- Symptom: The ERP holds older versions, dead paths and duplicate rows.
- Cause: Suspected — writers capture a file once and do not react to later
  edits, renames, moves or deletions.
- Do not repeat: Designing intake without an update/rename/delete path.
- Fix / next step: Decide the policy for each case (update, mark orphaned,
  de-duplicate) before any ERP clean-up.
- Regression: none yet.

### ERR-0013 — Procurement import data quality
- Logged: 2026-10-28 14:20 UTC · Status: Open
- Component / package: PROC-TRACKER (ERP Procurement Import)
- Stage: Tenant run
- Evidence: OBSERVED — ERP Import Runs: 2 `FAILED`; ERP Import Exceptions:
  1 WARNING (PO Tracker 9-2-26.xlsx line 877 below its block total).
  DERIVED — `VENDOR_NAME_VARIANT` (6): Advanced Graphics/Adv Graphics,
  GDT/Aruba vs GDT, LRC vs LRC Wireless, Mackay Marine vs Mackay, Ralph's vs
  Ralphs, Spectrum Camera vs Spectrum camera. `SUPPLIER_NOT_A_VENDOR` (3):
  "(Leviton)" PO 405002145; "GR" PO 405002307; "Shipped" PO 405002086
  (78,760.00 committed). `IMPORT_REREADS_SAME_FILE`: 13 of 15 imports for
  625003 re-read the same tracker. `TRACKER_NEWER_THAN_IMPORT`: PO Tracker
  Tiber 9-17-26.xlsx changed after the last import. ERP PO Lines: 4 PENDING
  more than 24 h.
- Symptom: Vendor totals split; commitments without a real vendor; "Current"
  import status overstates freshness.
- Cause: Confirmed for variants/non-vendors (values come from tracker cells
  as typed); FAILED runs not yet read.
- Do not repeat: Importing supplier text without normalization/validation.
- Fix / next step: Owner to confirm vendor merges; read the 2 FAILED run
  details.
- Regression: `tests.test_diag_procurement` (detection only).
- Update 2026-10-28 14:57 UTC: The 2 FAILED Import Runs (10/26 CSV) have now been read.
  Both are early 625003 runs. (1) `FLOW3_STOP` because the Office Script
  sent schema PO-TRACKER-IMPORT-1 instead of 2. (2) `Check_Line_Page_Size`
  template error from a wrong function name (`greaterOrEquals`, see the
  Prevention rules). All 14 later runs SUCCEEDED: 106/106 blocks
  reconciled, 654 lines. Both failures are historical and superseded.
- Update 2026-11-02 14:16 UTC: OBSERVED in the W45 Operations Report
  (2026-11-02 13:46 UTC): all six vendor-name variant pairs are still
  present, and "Shipped" (USD 78,760.00), "(Leviton)" (15,096.70) and "GR"
  (6,853.87) still appear as vendors. Import Exceptions: 360 (292 WARNING,
  68 INFO; 258 are DUE_DATE_MISSING). PO Lines unchanged at 654. Still waiting
  for the owner's merge decisions; tracked in `packages/checklist.md` item 6.

### ERR-0014 — Flow estate drift (Flow Inventory)
- Logged: 2026-10-28 14:20 UTC · Status: Open
- Component / package: Deployed flows vs repository components
- Stage: Tenant run
- Evidence: OBSERVED/INFERRED — `COMPONENT_NOT_DEPLOYED`: RECON-R15-PILOT.
  `UNMAPPED_FLOW`: "ERP Intake Setup v1.1.0" matches no repository
  component. Reconciliation is named "manual paired pilot v1.1.1" but its
  fingerprint matches v1.2.0. Stopped: PDF Results, Portal Maintenance,
  Portal Refresh, Site Facelift Restore.
- Symptom: Display names and versions do not reliably identify deployed code.
- Cause: Suspected — flows updated in place without renaming; a setup flow
  built outside the current repository components.
- Do not repeat: Identifying deployed versions by display name.
- Fix / next step: Confirm with portal exports (`flow-diff`); record the
  intended state of each Stopped flow.
- Regression: none yet.

### Source: package release history review, 2026-10-28

Reviewed every package revision recorded in the README (flow sections and
work log), CHAT HISTORY.txt, session checkpoints 001–021, git history, and
the 41 ZIPs in `packages/releases/`. Also ran two offline checks on 2026-10-28:
`python -m tools.diag pipeline` (29 packages, 46 flows) and a scan of
every release ZIP's `definition.json` for known platform rejections (Parse
JSON `pattern`, expressions over 8,192 characters, case-insensitive duplicate
action names). Dates are as recorded; "Resolved" means a later tenant run
was recorded as successful.

### ERR-0015 — Parse JSON `pattern` rejected on import (`ActionSchemaNotSupported`) — repeated 3 times
- Logged: 2026-10-28 14:45 UTC · Status: Fixed locally (current ZIPs clean)
- Component / package: PDF Results v1.0.1; Site Facelift Restore v1.1.3;
  Processors Dispatch v1.2.0 (first import)
- Stage: Import
- Evidence: OBSERVED — tenant import errors recorded in README (PDF Results
  v1.0.2 note; Restore v1.1.3 rebuild note; Dispatch v1.2.0 "first Dispatch
  import exposed a further platform restriction"). 2026-10-28 scan: no
  `pattern`/`patternProperties` in any current release ZIP.
- Symptom: Import rejected; package had to be rebuilt each time.
- Cause: Confirmed — Power Automate Parse JSON does not support `pattern` /
  `patternProperties`, even though a generic JSON Schema validator accepts
  them. The lesson from the first rejection was not applied to later builders.
- Do not repeat: Using `pattern` in any Parse JSON schema; validating
  schemas only with a generic Draft 4 validator.
- Fix / next step: Format checks (hashes, identifiers) moved into explicit
  flow conditions. Guards exist only in some builders' tests (ERR-0029).
- Regression: tests in `test_po_automation.py`,
  `test_erp_facelift_recovery.py`, `test_document_processors.py`.

### ERR-0016 — Expression over the 8,192-character limit; broken ZIP still in releases
- Logged: 2026-10-28 14:45 UTC · Status: Open (stale ZIP)
- Component / package: Site Facelift Restore v1.1.6 (and v1.1.7 before its
  rebuild)
- Stage: Local audit (before import)
- Evidence: OBSERVED — checkpoint 010: `Require_Restore_Page_Unedited` was
  804,842 chars (v1.1.6) and 1,093,586 chars (v1.1.7 as first built).
  2026-10-28 scan: `ERP_Site_Facelift_Restore_v1.1.6.zip` still contains an
  804,843-char expression; current v1.1.7 max is 3,351.
- Symptom: Package cannot save/import.
- Cause: Confirmed — historical page canvases were inlined into a single
  expression.
- Do not repeat: Inlining large data (canvases, lookup tables, reason text)
  into one expression. Flow 2 R15 used per-category lookups for the same
  reason.
- Fix / next step: v1.1.7 rebuilt. Owner to decide whether to remove or
  quarantine the v1.1.6 ZIP so it cannot be imported by mistake (ERR-0028).
- Regression: 8,192 checks in facelift, intake, paired-intake and
  processor tests; not run on every release ZIP (ERR-0029).
- Update 2026-11-02 14:16 UTC — Status: Fixed locally (stale ZIP part).
  The v1.1.6 Restore ZIP was moved to `packages/archive/` on 10/28, so it can
  no longer be imported from `releases/` by mistake. The 2026-11-02 audit
  found no expression over the limit in any current release; the largest is
  7,274 characters (Reconciliation v1.2.0), and Restore v1.1.7's is 3,351.
  Still open: v1.1.7 tenant import (Preflight rerun, ERR-0024) and a standing
  release-wide 8,192 check (ERR-0029).

### ERR-0017 — Substring end index rejected (`Project_Number_From_Folder`)
- Logged: 2026-10-28 14:45 UTC · Status: Resolved
- Component / package: Paired intake / Reconciliation v1.1.0
- Stage: Tenant run (2026-10-21, 600000 intake)
- Evidence: OBSERVED — run resolved `625003 - … BP Kaskida`, then failed at
  `Project_Number_From_Folder`.
- Symptom: Run failed after correctly resolving the project.
- Cause: Confirmed — substring started at the end of a six-character token;
  Power Automate rejects that index, but the Python simulator accepted
  Python's empty end slice (ERR-0026).
- Do not repeat: Any `substring()` whose start can equal the length; trusting
  the simulator for string-index edge cases.
- Fix / next step: v1.1.1 pads input and keeps start below length; owner
  confirmed a successful 600000 hotfix run.
- Regression: strict substring-bound tests with the reported folder, bare
  `625003`, letter suffixes and invalid tokens (`test_paired_intake.py`).

### ERR-0018 — `int()` on a value that is not a number (`Source_Link`)
- Logged: 2026-10-28 14:45 UTC · Status: Resolved
- Component / package: Live Intake v1.0.7A
- Stage: Tenant run (2026-10-12/13, most runs failing)
- Evidence: OBSERVED — "Action 'Source_Link' failed … The template language
  function 'int' was invoked with a parameter that is not valid."
- Cause: Confirmed — long source links had no parsed numeric ID, and the
  flow called `int()` without checking.
- Do not repeat: Calling `int()` on parsed text without a guard; building
  links from the properties page.
- Fix / next step: v1.0.8 resolves the file GUID instead; imported and passed
  a live run, link opened the actual file.
- Regression: incident fixture `tests/fixtures/diagnostics/flow1-source-link/`.

### ERR-0019 — Guessed SharePoint internal field names
- Logged: 2026-10-28 14:45 UTC · Status: Resolved (for the listed fields)
- Component / package: Live Intake (2026-10-13); PDF Results v1.0.0;
  procurement PDF branch v1.0.2
- Stage: Tenant run
- Evidence: OBSERVED — HTTP 400 `Column 'SourceRecordKey' does not exist`
  (ERP Source Documents); similar errors for `FunctionalArea` and
  `ProjectNumber`; PDF Results hash field is `_x0053_ha256`, not `Sha256`;
  a project library has no `File_x0020_Size` (v1.0.3 uses `File/Length`).
- Cause: Confirmed — names assumed from display labels or other libraries.
- Do not repeat: Writing or selecting any field not verified by
  InternalName in a live inventory. SharePoint encodes some leading
  characters (`S` → `_x0053_`).
- Fix / next step: Names verified from live metadata; Processors Setup now
  validates schemas before writes.
- Regression: `schema-audit` / pipeline `FIELD_NOT_IN_SCHEMA` (needs a
  current baseline — ERR-0027).

### ERR-0020 — Date fields rejected ISO text
- Logged: 2026-10-28 14:45 UTC · Status: Resolved (later intake runs succeed)
- Component / package: Live Intake v1.0.7A (ERP Intake Log)
- Stage: Tenant run (2026-10-13)
- Evidence: OBSERVED — `FirstSeen`, `LastSeen`, `LastSourceSync`:
  `HasException: true`, "You must specify a valid date within the range of
  1/1/1900 and 12/31/8900", including after removing fractional seconds.
- Cause: Confirmed — those form-value writes needed site-local
  `M/d/yyyy h:mm:ss tt`. `SourceModified` must stay ISO (ordering uses
  `ticks()`); localizing every date field would have broken it.
- Do not repeat: Assuming ISO is accepted by every date-write path; applying a
  date-format fix to all fields at once.
- Fix / next step: Localize only the affected fields.
- Regression: focused PowerShell helper test (2026-10-13).

### ERR-0021 — Raw `<` in a SharePoint formatter broke XML (Portal Deploy)
- Logged: 2026-10-28 14:45 UTC · Status: Resolved
- Component / package: ERP Portal Deploy (first build)
- Stage: Tenant run (2026-10-20)
- Evidence: OBSERVED — failed in `Apply Dashboard Formatting`;
  `System.Xml.XmlException` beneath connector 502.
- Cause: Confirmed — chart-width expression contained a raw less-than sign.
- Do not repeat: Raw `<` in column/view formatter JSON sent through
  SharePoint; reading a 502 as a transient error without checking the inner
  error.
- Fix / next step: v1.0.2 uses `0 > [$MetricValue]`; Deploy success recorded.
- Regression: formatter XML round-trip tests (20 portal tests).

### ERR-0022 — Power Automate import and editor rules missed
- Logged: 2026-10-28 14:45 UTC · Status: Open (standalone fixes built; old handoffs bundle still contains the blank Tracker value)
- Component / package: Flow 4 Reporting v1.0.0; Flow 3 Procurement Import
  (2026-10-15); PO Tracker Office Script
- Stage: Import / designer save / Excel editor
- Evidence: OBSERVED — v1.0.0 rejected on import for action names that
  differ only in case; designer rejected a blank Set Variable value (Reset
  Stop Reason) and wrong comparison function names (fixed to
  `greaterOrEquals`/`lessOrEquals`); an ambient `ExcelScript` declaration
  block broke the Excel script editor.
- Cause: Confirmed — action names are case-insensitive; the new designer
  treats a literal blank value as missing; only real WDL function names are
  valid; Office Scripts cannot carry ambient type blocks.
- Do not repeat: Any of the above. Keep offline types in
  `tests/harness/excelscript-stub.d.ts`.
- Fix / next step: v1.0.1 / commits 271116d, 7d4cf20, b1f8418.
- Regression: duplicate-name test (`test_flow4_reporting.py`), expression
  function-name test, Office Script guard test.
- Update 2026-11-02 13:26 UTC (offline ZIP audit): the historical fix above
  does not cover every current package. Found 19 literal-empty SetVariable
  occurrences: 17 in Health Check v1.1.0, one in Tracker v1.2.0, and the same
  Tracker action again in the handoffs bundle. These are designer/save risks
  under the previously observed rule, not 19 new tenant failures. Existing
  successful Health Check runs do not establish that these actions can be
  safely edited/saved in the current designer. No packages changed; keep this
  residual risk open for the next revision of those builders.
- Update 2026-11-02 14:37 UTC: Health Check v1.1.1 now gives all 17 blank
  SetVariable actions explicit string expressions; Tracker-Only v1.2.1 fixes
  `Import_Projects/Reset_Stop_Reason` and preserves the existing flow identity
  for Update. Their superseded standalone ZIPs are archived. The v1.2.0
  handoffs bundle still contains the old Tracker copy and remains current
  because it also carries the worker update; do not import that bundle to apply
  the Tracker fix. Local tests pass; no tenant import/save is claimed.

### ERR-0023 — Exact readback comparison failed after writes (facelift partial apply)
- Logged: 2026-10-28 14:45 UTC · Status: Resolved (recovered by Restore r2)
- Component / package: Site Facelift v1.1.2; v1.1.7 header/link checks
- Stage: Tenant run (2026-10-20) — `PARTIAL_APPLY`
- Evidence: OBSERVED — v1.1.2 published Overview and Document Control, then
  failed exact URL readback: SharePoint returned `%20` for spaces. Later
  audit: header logo and workspace-link checks compared URLs case-sensitively.
- Cause: Confirmed — SharePoint normalizes URL encoding and casing on save.
- Do not repeat: Byte-exact comparison of SharePoint-normalized values;
  hard-failing on cosmetic drift (logo) after pages are already written; using
  Portal Deploy as recovery.
- Fix / next step: v1.1.3 encodes spaces; v1.1.7 compares URLs
  case-insensitively and makes the logo check a warning. Restore r2 succeeded
  on 2026-10-23 (`RESTORED_WITH_WARNINGS`).
- Regression: fixture `tests/fixtures/diagnostics/facelift-v112-partial-apply/`.
- Recurrence 2026-11-03 UTC: the same class stopped the v1.1.8 Apply after
  writes, this time on a trailing `;` SharePoint added to an inline style.
  Tracked as ERR-0056.

### ERR-0024 — SharePoint omits or regenerates page metadata (Restore and Preflight)
- Logged: 2026-10-28 14:45 UTC · Status: Fixed locally (v1.1.7 Preflight rerun pending)
- Component / package: Restore v1.1.3, v1.1.3-r1, r2; Facelift v1.1.7
- Stage: Tenant run / Preflight (2026-10-23)
- Evidence: OBSERVED — v1.1.3 stopped at `Restore_Backup`: 25 pages had no
  `Description` and 29 views no `CustomFormatter`, which the schema required.
  r2 restored Overview except its Description (SharePoint regenerated it after
  publish). v1.1.7 Preflight stopped with `Workspace_Ownership_Unverified`
  because an editor save replaced the Description marker (no writes).
- Cause: Confirmed — SharePoint drops null fields from responses and rewrites
  page Description on save/publish.
- Do not repeat: Requiring fields SharePoint may omit; using Description as an
  ownership marker or a hard readback check.
- Fix / next step: r1 removed the two `required` entries; v1.1.7 adds the
  `editor-resaved-legacy-canvas` ownership path. Owner to rerun v1.1.7
  Preflight only.
- Regression: fixture `facelift-v117-ownership-safe-stop/`; the pipeline
  audit still flags Site Pages `Description` as `READONLY_FIELD_WRITE`
  (FACELIFT, PORTAL-Deploy, RESTORE). Tenant behavior is unverified.
- Update 2026-11-02 16:19 UTC (checklist item 10 options; no rebuild):
  - DERIVED, not observed: Restore v1.1.7's Description actions, page write
    (`Write_Restore_Page_Fields`) and `Publish_Restored_Page` have the same
    definitions as r2. r2 restored Overview, whose backup held the marker, so
    it took the MERGE-with-Description branch. Publish runs only after that
    write succeeds, so SharePoint accepted the MERGE; it then replaced the
    Description after publish (the r2 warning). No action output was kept.
  - The later `ValidateUpdateListItem` steps only warn on failure. Their
    readback stops the run (lock kept) only if page content, publish level
    or checkout state changed.
  - Options for the owner: A keep as built (recommended), B drop Description
    from the two page MERGEs (v1.1.8), C remove all four writes (v1.1.8).
    Details are in `packages/checklist.md` item 10. Status unchanged.
- Correction 2026-11-02 16:34 UTC (handoff verification):
  - OBSERVED in both retained r2 and v1.1.7: `Restore_Changed_Page` excludes
    Description from its condition and skips the MERGE and publish when the
    critical page state is already restored. A successful rerun therefore
    does not establish which page-write branch executed.
  - The 16:19 inference that the successful final r2 run necessarily accepted
    the Description MERGE is withdrawn. The recorded recovery and warning
    remain valid, but action-level acceptance remains unverified. Item 10
    now states the residual MERGE-failure risk rather than calling warnings
    unconditionally harmless. Failed critical-state readbacks also stop.
  - No facelift package change or tenant action; owner choice and Preflight
    remain required.

- Update 2026-11-02 17:42 UTC (v1.1.8 source tests, before any release build):
  - Owner selected Description option B at 17:25: omit Description from page
    MERGEs, retain warning-only preservation. Frozen r2 behavior stays unchanged.
  - The first 65-test source run had 19 failures and 5 errors. The added test
    inspected Compose string inputs as connector objects; the adjusted simulator
    also applied a nonempty-summary fixture mode to all blank pages, changing
    historical r2 scenarios unintentionally. Restrict that fixture mode to
    nonempty descriptions and inspect only connector actions. A focused command
    also needed `PYTHONPATH=tests:tools` because these suites use sibling imports.
  - A separate explicit regression then reproduced a real gap: when formerly
    blank pages gain generated descriptions, current Restore preflight rejects
    them solely for Description drift although core content is correct.
    v1.1.8 treats this as a recorded warning, while retaining all critical
    page/ownership/publishing checks. r2 keeps its original checks and hash.
  - Do not repeat: changing a historical fixture's meaning silently, or letting
    optional generated summaries veto recovery after warning-only apply.
    Regression: `test_restore_allows_generated_description_on_previously_blank_pages`;
    complete rerun and new-version package validation still pending.
- Update 2026-11-02 18:07 UTC: six focused recovery follow-ups passed, then
  482 full-source tests ran with no assertion failures and only the two known
  Windows Forms setup errors (ERR-0036). v1.1.8 Facelift/Restore were built
  once under new filenames and pass source/ZIP parity and the release gate.
  Actual ZIPs pass complete, page-publish-failure and activation-failure
  recovery simulations. Only warning-scoped Description updates remain in
  current flows; Description is not in either page MERGE. Frozen r2 hash is
  unchanged. This is local verification, not tenant field-write acceptance.

### ERR-0025 — Locks that block reruns (Restore r1, Reconciliation R13)
- Logged: 2026-10-28 14:45 UTC · Status: Resolved / by design (Recon recurrence OFF)
- Component / package: Site Facelift Restore v1.1.3-r1; Flow 2
  Reconciliation R13 v0.3.0
- Stage: Tenant run
- Evidence: OBSERVED — R13: hourly 200-file pages (about 9,000–10,600
  actions each) exceeded the ~6,000 requests/day allowance; a throttled run
  was cancelled after 23h45m while holding the lock, and every later run
  stopped at `CONTROL_CHECKPOINT_INVALID_OR_LOCKED`. Restore r1 (scenario
  matrix): after a mid-write failure the lock owner did not match the backup
  run, blocking reruns.
- Cause: Confirmed — locks with no safe release path; batch sizes not
  modelled against the request allowance.
- Do not repeat: Scheduling backfills without a per-run request estimate;
  clearing `RunOwner` by hand; re-enabling the historical R14/R15 automatic
  expiry policy (R16 removed it by decision).
- Fix / next step: R14 cut to 50 files nightly; r2 sets lock owner to the
  backup run (r2 succeeded live). R16 paired-ownership fix is not yet
  tenant-validated.
- Regression: r2 scenario matrix; Flow 2 backfill tests.

### ERR-0026 — Local simulator or test diverged from Power Automate
- Logged: 2026-10-28 14:45 UTC · Status: Accepted (ongoing risk)
- Component / package: `tests/harness/` simulators; builder self-checks;
  diagnostic tools
- Stage: Local test
- Evidence: OBSERVED — simulator accepted an empty Python slice that Power
  Automate rejects (ERR-0017); simulator decoded UTF-8 PDF bodies correctly,
  hiding the corruption (ERR-0030); a Live Intake builder assertion expected
  the wrong action name (missing `_Body`), a false failure; the facelift audit
  flagged plain text `" only ="` as script; the health analyzer flagged lookup
  `XId` writes (ERR-0001); generic Draft 4 validation accepted `pattern`
  (ERR-0015).
- Cause: Confirmed — local tools model the platform imperfectly.
- Do not repeat: Treating a local pass as tenant acceptance. When a tenant
  failure is found, first make the simulator reproduce it, then fix.
- Fix / next step: Applied per case (the PDF simulator now reproduces the old
  corruption).
- Regression: per case.

### ERR-0027 — Static audit flags fields that the live site has (stale baseline)
- Logged: 2026-10-28 14:45 UTC · Status: Open
- Component / package: `tools/diag/registry/schema_baseline_20261020.json`;
  `python -m tools.diag pipeline`
- Stage: Local audit (2026-10-28)
- Evidence: OBSERVED — pipeline reports 6 × `FAIL FIELD_NOT_IN_SCHEMA` on ERP
  Intake Log `SourceEditorBasis/Email/Id/Modified/Name/ObservedAt` (13
  intakes, PROC-HANDOFFS, RECON) and 9 × `LIST_NOT_IN_BASELINE` (ERP
  Processing Queue, Document Register, Invoices, five Portal lists and one
  list by GUID). The 2026-10-27 live export shows all six SourceEditor
  fields present and 60% filled.
- Cause: Confirmed — the baseline predates Intake Setup v1.1.0 and the
  processor/portal lists.
- Do not repeat: Acting on `FIELD_NOT_IN_SCHEMA` without checking the latest
  live export.
- Fix / next step: Generate a new baseline from a COMPLETE live inventory
  (`schema-baseline`), with owner approval; then recheck ERR-0011.
- Regression: none yet.
- Update 2026-10-28 15:57 UTC — Status: Fixed.
  - The owner ran Site Inventory v1.1.0 in SCHEMA mode for this purpose.
  - The default baseline (`tools/diag/__main__.py`, `pipeline.py`) is now
    `schema_baseline_20261028.json`.
  - OBSERVED, pipeline with the 10/20 baseline: 6 FAIL `FIELD_NOT_IN_SCHEMA`
    and 9 WARN `LIST_NOT_IN_BASELINE`.
  - OBSERVED, with the 10/28 baseline: 0 FAIL, and the only WARN is the known
    `READONLY_FIELD_WRITE`.
  - Diagnostic test modules: 87 OK.

### ERR-0028 — Superseded and broken ZIPs kept beside current releases
- Logged: 2026-10-28 14:45 UTC · Status: Open
- Component / package: `packages/releases/`
- Stage: Release housekeeping
- Evidence: OBSERVED — 41 ZIPs, including Facelift v1.1.3–v1.1.6, Restore
  v1.1.3, r1, v1.1.4–v1.1.6 (v1.1.6 cannot import — ERR-0016), PDF Results
  v1.0.6 next to v1.2.0, and Reconciliation v0.3.1 REPAIR_PILOT (R14
  expiry policy not to be re-enabled). Earlier, a previously downloaded
  v1.1.3 Restore ZIP had to be replaced after an in-place rebuild, and v1.1.0
  intake had to be explicitly withdrawn in favour of v1.1.1.
- Cause: Confirmed — old builds remain beside current ones, and rebuilds
  sometimes reused the same version number.
- Do not repeat: Rebuilding under an existing version number; leaving
  known-bad ZIPs where they can be imported.
- Fix / next step: Owner decision: move superseded ZIPs to an archive folder
  (keep r2 as recovery evidence). Always bump the version or add `-rN` on any
  rebuild.
- Regression: none yet.
- Update 2026-11-02 14:16 UTC — Status: Fixed locally (archive and guard
  test; standing rule).
  - Done 10/28: 28 superseded ZIPs moved to `packages/archive/`; builders and
    tests that use them as donors now read from there (README work log).
  - Owner rule, 11/02: "after a release version is superseded by its fix,
    move it into archive". Prevention rule 25 clarified.
  - Added `packages/checklist.md` (fixes owed on each current release, the
    archive log and the exact release file list) and
    `tests/test_release_folder.py`. It checks one revision per package in
    `releases/`, no file in both folders, archived revisions older than
    current ones, and the checklist list equal to `releases/`. 7 tests pass;
    OBSERVED failing on a superseded file left in `releases/`, a file in both
    folders and a newer archived revision.
  - DERIVED (code read, not run): a full run of
    `tools/build_document_processors.py` (without `--dispatch-only`) writes
    every `build_release()` output straight into `releases/`. That puts the 13
    Intake v1.2.0 ZIPs back (rebuilt from archive donors) and rewrites Setup,
    Reconciliation, Tracker-Only, PDF Results and the bundle under their
    existing v1.2.0 names. Reconciliation and PDF Results are re-patched from
    the current files in `releases/`. It also writes a create-new
    `ERP_Processors_Dispatch_v1.2.2.zip` (no `update=True`) over the
    standalone Update ZIP of the same name. The new test catches only the
    Intake duplicates. Do not run the full handoffs build for a small fix;
    bump the version first.
  - Regression: `tests.test_release_folder`.
  - Update 2026-11-02 14:37 UTC: built Health Check v1.1.1, Flow Inventory
    v1.0.1 and Tracker-Only v1.2.1, and moved their standalone predecessors to
    `packages/archive/`. Added a tracker-only build path because the full
    handoffs build would rewrite unrelated packages. The first post-archive
    test found the new Tracker builder still pointing at its old donor in
    `releases/`; changed the builder and fixture to use the archived donor.
    Before the worker revision, 82 tests passed, including the 7 release-folder tests.
  - Update 2026-11-02 14:49 UTC: built the worker's bounded local-sync retry
    and standalone v1.2.1 package; archived the v1.2.0 handoffs bundle because
    its nested packages are superseded or ship as current standalone releases.
    Repointed the flow-inventory bundle regression to the archive after the
    bundle moved. One initial run found the generated PDF installer stale and
    another found the old flow-inventory fixture path; both were corrected.
    The final focused run passes all 120 release, processor, worker, health,
    inventory and diagnostic tests.

### ERR-0029 — Platform-limit checks are per-builder, not a release gate
- Logged: 2026-10-28 14:45 UTC · Status: Fixed locally (2026-11-02 release gate; see update)
- Component / package: All builders / `tests/`
- Stage: Local test
- Evidence: OBSERVED — `pattern`, 8,192-char, case-insensitive duplicate-name
  and substring-bound checks each exist only in some builders' tests (see
  ERR-0015/16/22/17). Health Check, Flow Inventory, Portal and Site Inventory
  have none of the `pattern`/8,192 tests. The 2026-10-28 one-off scan across
  every ZIP found the v1.1.6 over-limit package.
- Cause: Confirmed — each lesson was fixed only in the builder that failed.
- Do not repeat: Fixing a platform rejection in one builder only.
- Fix / next step: Add one shared release-gate test that scans every
  `definition.json` in `packages/releases/` for all known import rejections
  in this log. Owner approval pending.
- Regression: none yet.
- Update 2026-11-02 15:11 UTC — Status: Fixed locally. Owner approved the
  gate. `tools/diag/release_gate.py` (CLI `python -m tools.diag release-gate`)
  checks every flow, including flows nested in bundles, for rules 12, 13, 15
  (case-duplicate names, blank Set variable, function names not in Microsoft's
  expression reference), 16 (raw `<` in formatter JSON), 35 (zero-argument
  `createArray()`) and nesting over 8. OBSERVED: 28 current release flow ZIPs,
  0 findings; on `packages/archive/` it reports the 26 known failures
  (Dispatch v1.2.1 initializer, Restore v1.1.6 804,843-character expression,
  Health Check v1.1.0 17 blank + 2 `createArray()`, Flow Inventory v1.0.0 3
  `createArray()`, Tracker v1.2.0 blank reset in the standalone and bundled
  copies) and nothing else. Not covered statically: `substring()` bounds and
  `int()` on non-numbers (rule 14), field names (rule 17). A pass is not
  import acceptance.
- Regression: `tests/test_release_gate.py` (synthetic rule cases, every
  current release, archived known failures, CLI exit codes).
- Update 2026-11-02 16:34 UTC (handoff verification; Fixed locally):
  - Stage: Local test. OBSERVED: a temporary ZIP with malformed
    `Microsoft.Flow/flows/test/definition.json` produced zero checked ZIPs,
    zero findings and CLI exit 0. The new regression also failed for a
    malformed manifest.
  - Cause: Confirmed -- the folder and CLI scans caught every `ValueError`,
    including `JSONDecodeError`, as if the archive contained no flow.
  - Fix: the shared package reader now raises `NoFlowDefinitionsError` for
    the no-flow case only; both scans catch only that subtype. Malformed
    JSON propagates as an explicit failure. Readable worker/mockup bundles
    remain excluded. No release ZIP was rebuilt.
  - Do not repeat: treating a parse failure as a successful skipped package.
    Added Prevention rule 40.
  - Regression: `tests.test_release_gate.PackageReadTests` covers non-flow
    bundles, malformed manifests/definitions and malformed nested flows.
  - Verification 2026-11-02 16:42 UTC: 61 focused gate/package-reader tests
    passed. The actual malformed-flow CLI exits 1 with JSONDecodeError, not a
    successful scan summary. All 28 current flow ZIPs still pass the gate;
    all 30 release ZIP hashes are unchanged.

### ERR-0030 — PDF bytes corrupted by text upload; "success" runs hid it
- Logged: 2026-10-28 14:45 UTC · Status: Fixed locally (v1.0.6; deployment and recovery pending)
- Component / package: Procurement PDF branch v1.0.0–v1.0.5; PDF Results
- Stage: Output verification (2026-10-20 export)
- Evidence: OBSERVED — all 51 staged PDFs had wrong byte counts and
  binary-to-text corruption, despite successful cloud runs; worker correctly
  rejected them. Earlier hourly Results "successes" had zero reviews/lines.
- Cause: Confirmed — PDFs were uploaded as an HTTP string body, so bytes were
  re-encoded as UTF-8.
- Do not repeat: Uploading binary files via a string body; treating run
  success as output validity.
- Fix / next step: v1.0.6 uses binary CreateFile/UpdateFile with a
  stored-length check. Damaged jobs need controlled recovery (ERR-0006).
- Regression: fixture `pdf-corruption-20261020/`; simulator reproduces the
  corruption; 82 PO-related tests.

### ERR-0031 — Timestamp mismatch between SharePoint endpoints
- Logged: 2026-10-28 14:45 UTC · Status: Resolved
- Component / package: Procurement PDF branch v1.0.4
- Stage: Tenant run (2026-10-19)
- Evidence: OBSERVED — file vs item timestamps differed, then a three-hour
  difference between item endpoints; v1.0.4 did not fix it.
- Cause: Confirmed — different endpoints return different time bases.
- Do not repeat: Comparing timestamps from different endpoints, or guessing
  an offset.
- Fix / next step: v1.0.5 uses one list-items collection for discovery and
  both checks; procurement run succeeded (~20:26 UTC).
- Regression: PO automation tests.

### ERR-0032 — Save Conflict updating an existing ERP Projects row
- Logged: 2026-10-28 14:45 UTC · Status: Fixed locally (tenant import pending)
- Component / package: Live Intake v1.2.0 (processor handoffs)
- Stage: Tenant run (2026-10-22)
- Evidence: OBSERVED — two watcher runs failed with HTTP 400 `Save Conflict`
  at `Update_ERP_Project_Index` on an existing ERP Projects item.
- Cause: Confirmed — concurrent per-file runs patched the same project row.
- Do not repeat: Per-file updates to a shared parent row under concurrency.
- Fix / next step: Patches removed from both existing-project paths; 13
  intakes regenerated. Needs import and a live run.
- Regression: focused handoff tests.
- Update 2026-11-02 13:38 UTC: owner supplied a 600000 Projects v1.2.0
  run screenshot and HTTP 400 output at Update_ERP_Project_Index, targeting
  ERP Projects item 5 (response Date 2026-10-29 13:02:55 UTC). This is
  additional evidence for this failing action, not a duplicate incident entry.
  The new body says "Cannot complete this action. Please try again.", NOT
  "Save Conflict"; the exact cause of this occurrence remains unconfirmed.
  OBSERVED locally: the current standalone Intake_600000_v1.2.1 package has
  no Update_ERP_Project_Index action. The screenshot therefore shows behavior
  absent from that package; a successful rollout is not established by its
  existence in releases. Preserve deployed identity and use the corrected
  Update package after the deployment check; do not assume retry alone fixes
  the old write path.
- Update 2026-11-02 14:16 UTC: OBSERVED locally: the archived
  `ERP_Intake_600000_v1.2.0.zip` also has no `Update_ERP_Project_Index`
  action, so neither saved 600000 package can produce the 10/29 failure.
  The 10/22 correction regenerated the 13 intakes under the same v1.2.0 label
  (Prevention rule 25). INFERRED: the live 600000 flow is most likely the
  first, pre-correction v1.2.0 build; its label cannot tell the builds apart.
  Export the live flow and compare it (`flow-diff`) before updating. Then
  update 600000 first with v1.2.1 (`packages/checklist.md` item 2).

### ERR-0033 — Built is not deployed: scope and version assumptions
- Logged: 2026-10-28 14:45 UTC · Status: Open (Dubai gap)
- Component / package: Flow 3 standalone v1.3.0; Connected PDF automation
  v1.0.0; Portal Refresh
- Stage: Tenant run / export review
- Evidence: OBSERVED — 2026-10-19 live exports showed only the older
  configured tracker was deployed, not standalone v1.3.0. The PDF
  naming filter excludes `900000 Projects Dubai`. The first Portal Refresh
  stopped because Deploy had not created Portal Control.
- Cause: Confirmed — repository builds were described before deployment
  was checked; filter written before the Dubai root was supplied; run order
  not enforced.
- Do not repeat: Calling a repository build "live" without an export;
  replacing the configured live tracker branch with the standalone builder;
  running dependent flows before their setup flow.
- Fix / next step: Include Dubai explicitly in PDF coverage (README Next 3).
- Regression: none yet.

### ERR-0034 — Builder and generator process failures
- Logged: 2026-10-28 14:45 UTC · Status: Resolved
- Component / package: Live Intake Windows builder v1.0.6 Rev A; Flow 3
  PowerShell builder; mockup generator / facelift preview (v1.1.5–v1.1.7)
- Stage: Local build / owner review
- Evidence: OBSERVED — Windows builder stopped because the selected ZIP name
  did not match the required pattern; Flow 3 builder copied the starter's
  read-only attribute and mis-resolved relative output paths; mockup
  generator left referencing a removed task helper after edits (not run);
  owner rejected a preview that borrowed mockup sprites, palette and suite bar.
- Cause: Confirmed.
- Do not repeat: Leaving a generator unrun after edits; letting the preview
  use anything but package code.
- Fix / next step: Fixed (commit a7d30c9; v1.1.7 preview).
- Regression: facelift preview tests.

### ERR-0035 — Shared helper changed; Portal installer not regenerated; full suite failing unnoticed
- Logged: 2026-10-28 14:50 UTC · Status: Fixed locally (2026-11-02; installer
  regenerated, no package change)
- Component / package: `powershell/ERP Portal.ps1` (Portal v1.0.2 installer);
  `tools/build_site_inventory_flow.py` `build_package`
- Stage: Local test (full suite run 2026-10-28: 405 tests, 1 failure,
  2 errors, 634 s)
- Evidence: OBSERVED — `test_erp_portal …test_generated_contracts_and_prepared_packages`
  fails: the installer embeds `build_package(starter, output, contract)`,
  while the builder now emits `build_package(…, *, name=None,
  description=None)`. The helper changed in commit a306486 (2026-10-26) so
  Health Check could reuse it.
- Symptom: Committed installer differs from builder output. Defaults are
  identical, so the Portal package produced is the same (DERIVED from the
  diff); the risk is drift, not a broken Portal.
- Cause: Confirmed — a shared helper changed without regenerating every
  installer that embeds it, and only focused tests were run.
- Do not repeat: Changing a shared builder helper without running the full
  suite and regenerating the dependent `powershell/` installers.
- Fix / next step: Regenerate `ERP Portal.ps1` from the builder and rerun
  the portal tests (owner approval).
- Regression: the failing test itself (already guards this).
- Update 2026-11-02 13:45 UTC: reproduced in the complete-input isolated
  full suite (426 tests, 602.098 s). This remains the sole assertion failure:
  Portal installer bytes differ from builder output. No installer was
  regenerated or replaced in the working repository during the audit.
- Update 2026-11-02 16:14 UTC: **Fixed locally** (checklist Task 5; owner
  approved the task string).
  - Regenerated only `powershell/ERP Portal.ps1` from
    `build_erp_portal.installer()`; the change is the 12-line `build_package`
    signature. `main()` was not run, because it rewrites the v1.0.2 release ZIPs
    in place (rule 25).
  - No v1.0.3 is needed (OBSERVED). The Python embedded in the old installer
    and in the regenerated one was run on the same starter
    (`ERPProcurement_20261019182717.zip`). After masking the per-run flow
    identity, the Deploy, Refresh and Maintenance ZIPs from both are identical
    to each other and to the shipped v1.0.2 files. Raw ZIP bytes always
    differ, because each build makes a new flow identity.
  - Second drift, hidden by the first: the same test then failed on the
    missing `mockups/ERP_Portal_Preview.html`. Commit a306486 (10/26) deleted
    the root copy and pointed the builder at `mockups/`, but never added it.
    Restored from `build_erp_portal.preview()`; the result is byte-identical to
    the deleted root copy.
  - Tests: `tests.test_erp_portal` 20/20 pass, including the `pwsh`
    self-contained Windows builder test. All six suites that compare an
    installer with its builder pass (108 tests). Rule 28 got a dated note.
  - The readiness-label work (README Next 7) is not part of this fix; it needs
    an owner decision (checklist item 9).

### ERR-0036 — Flow 1 legacy builder test cannot run on Linux
- Logged: 2026-10-28 14:50 UTC · Status: Accepted (environment limit)
- Component / package: `tests/test_flow1_intake.py` (v1.0.7A Windows builder)
- Stage: Local test
- Evidence: OBSERVED — `setUpClass` error: builder needs
  `System.Windows.Forms.OpenFileDialog` (`Add-Type` cannot find
  `System.Windows.Forms.dll`). Reported as 2 errors in the full run.
- Cause: Confirmed — the test runs the Windows file-picker builder.
- Do not repeat: Reading these errors as a product regression, or as proof
  the legacy builder works; it is untested in this environment.
- Fix / next step: Skip with a reason when Windows Forms is absent, or run on
  Windows. Owner decision.
- Regression: n/a.
- Update 2026-10-28 16:55 UTC: Reproduced while attempting the paired intake
  integration suite. The failure occurs in Flow 1 test setup because Linux
  PowerShell lacks Windows Forms; the separate intake package and preflight
  tests pass. This remains an environment limitation, not evidence of a v1.2.1
  package regression or a successful test of the legacy builder.
- Update 2026-11-02 13:45 UTC: full-suite setup errors again occur in
  test_flow1_intake and test_paired_intake because Linux PowerShell cannot
  load System.Windows.Forms. The final 426-test run has exactly these two
  setup errors and ERR-0035's one failure, matching the recorded pre-archive
  failure set. This is not a completely passing suite.
- Update 2026-11-02 18:07 UTC: Facelift v1.1.8's full pre-release source run
  ran 482 tests in 597.361 seconds with no assertion failures, but class setup
  still failed for `test_flow1_intake.LiveIntakeTests` and
  `test_paired_intake.PairedIntakeTests` because System.Windows.Forms is absent.
  No legacy tests were changed or silently skipped to hide this limitation.
  The two new-ZIP parity tests were explicitly deferred until packaging; both
  subsequently passed with the four preview tests.
- Update 2026-11-02 18:25 UTC: the full post-build/post-archive suite ran
  485 tests in 615.829 seconds, again with no assertion failures and exactly
  those two System.Windows.Forms setup errors. All seven release-folder tests
  passed. Old/new package hashes and bundle/output parity remained unchanged.
  This remains an environment-limited run, not a clean full-suite pass.

---

### Source: full chat-history coverage pass, 2026-10-28

The first release-history pass read CHAT HISTORY.txt only partly. This pass
covers lines 880–4112. Failures found there that ERR-0001 to ERR-0036 already
cover were left in those entries; for example, the Intake
`Column 'ProjectNumber' does not exist` error is in ERR-0019.

### ERR-0037 — Duplicate PortalRunLock: retained lock blocked the next run
- Logged: 2026-10-28 14:56 UTC · Status: Resolved (lock removed; rerun succeeded)
- Component / package: ERP Portal v1.0.2 deploy; Site Facelift v1.1.x run lock
- Stage: Tenant run (2026-10-20 16:25 UTC; again 21:40–21:57 UTC)
- Evidence: OBSERVED — POST to ERP Portal Control creating
  `Title=PortalRunLock` returned connector 502 wrapping
  `SPDuplicateValuesFoundException` on the unique Title field. The owner
  said nothing else was running. Later, a lock left by a stopped facelift
  run was deleted before the warning had been read (OWNER-REPORTED).
- Cause: Confirmed — an earlier run stopped without releasing its lock,
  and the error did not say "lock already held".
- Do not repeat: Stop paths that skip lock release; showing a raw
  duplicate-value error in place of a clear "lock held by run X since T";
  telling the owner to delete a lock without first checking it is inactive.
- Fix / next step: Confirm in each new lock-using flow that every stop path
  releases the lock (Prevention rule 29).
- Regression: facelift/portal lock tests (structural only).

### ERR-0038 — AADSTS650056: PnP/Graph app sign-in blocked
- Logged: 2026-10-28 14:56 UTC · Status: Accepted (route abandoned)
- Component / package: PnP/Toolkit installer route for the facelift
- Stage: Tenant sign-in (2026-10-20)
- Evidence: OBSERVED — sign-in redirect returned `AADSTS650056 Misconfigured
  application`. The client app registration listed no Microsoft Graph
  permissions, and admin consent was not available to the owner.
- Cause: Confirmed — the app registration lacked permissions or consent.
  It was not a password problem.
- Do not repeat: Building a delivery route that needs an app registration
  or admin consent the owner does not have. Use the SharePoint connector in
  Power Automate.
- Fix / next step: Moved to SharePoint connector flows. IT would be needed
  to reopen this route.
- Regression: n/a.

### ERR-0039 — Instructions handed over with a placeholder left in the URL
- Logged: 2026-10-28 14:56 UTC · Status: Resolved
- Component / package: Field-inventory instructions (2026-10-13)
- Stage: Owner step
- Evidence: OBSERVED — the owner opened
  `…/_api/web/lists(guid'<LIST GUID>')/fields…`. SharePoint rejected
  `<` as unsafe. It was a harmless error page.
- Cause: Confirmed — the instruction left the placeholder unfilled and did
  not say clearly that it must be replaced.
- Do not repeat: Placeholders in copy-and-paste steps (Prevention rule 30).
- Fix / next step: Real list GUIDs were supplied in the follow-up.
- Regression: n/a (process).
- Update 2026-10-28 16:40 UTC: Resolved for the current findings by the
  owner-run Site Inventory RECORDS export, which includes item IDs and system
  timestamps. Keep the CSV guidance for future targeted exports.

### ERR-0040 — README failure code did not match the built flow
- Logged: 2026-10-28 14:56 UTC · Status: Resolved (README no longer has `PROJECT_IMPORT_FAILED`)
- Component / package: Project PO ingestion / site inventory docs
- Stage: Audit
- Evidence: OBSERVED — the audit found the README said
  `PROJECT_IMPORT_FAILED`, but the generated flow emitted
  `PROJECT_PO_INGESTION_FAILED`. The same audit found that documents with no
  UniqueId were silently filtered out, and that the file count was written
  into `LineCount` (display name "Lines").
- Cause: Confirmed — the documentation was written separately from the
  generator.
- Do not repeat: Hand-typed failure codes in the docs (Prevention rule 31);
  silent filters that make an incomplete inventory look complete.
- Fix / next step: Code text fixed. The other two audit findings need
  checking against the current build before this entry can close.
- Regression: `error-codes` registry.

### ERR-0041 — Lost transcripts: some failure history cannot be recovered
- Logged: 2026-10-28 14:56 UTC · Status: Accepted (evidence gap)
- Component / package: Session records
- Stage: Record keeping
- Evidence: OBSERVED — CHAT HISTORY lists archived sessions whose
  transcripts came back empty. These include "PowerShell not found error"
  (2026-10-13 13:17–13:21 UTC) and "SharePoint duplicate value error"
  (2026-10-20 18:27–22:13 UTC). Only their titles are known.
- Cause: Confirmed — the session store did not keep their content.
- Do not repeat: Relying on chat memory. Log each failure here when it
  happens.
- Fix / next step: If the owner remembers the PowerShell-not-found cause,
  add it here. Do not guess.
- Regression: n/a.

### ERR-0042 — Site Inventory v1.0.0 likely cannot complete on today's site
- Logged: 2026-10-28 14:56 UTC · Status: Open (owner decision 15:01 UTC:
  update Site Inventory before running it)
- Component / package: `ERP_Site_Inventory_v1.0.0.zip`
- Stage: Pre-run review
- Evidence: DERIVED — v1.0.0 exports every record of every visible list as
  well as the schema, under a 1,000-request budget. On 10/20 the site had
  33 lists. The 10/27 Health Check lists 42 visible lists holding 12,137
  items (at least 97 record pages of 200), and that Health Check itself
  stopped at its budget after 995 requests. INFERRED: a v1.0.0 run now
  would likely stop on the budget without `COMPLETE.json`, so it could not
  refresh the baseline.
- Do not repeat: Running a collector that worked on a smaller site without
  re-estimating its request use against the current item counts.
- Fix / next step: Owner decision: a schema-only Site Inventory version
  (lists, fields, views, content types; no records) to refresh the baseline
  (ERR-0011/0027).
- Regression: request-count estimate test for the new version.
- Update 2026-10-28 15:12 UTC — correction and local fix:
  - Status: Fixed locally (v1.1.0 built; tenant import and run pending).
  - Correction: the "likely cannot complete" inference above was
    overstated.
  - DERIVED: a request-cost model rebuilt from the 10/20 export reproduces
    its measured `connectorRequestsWithoutRetries=402` exactly. The model is:
    - 4 initial requests and 12 for site resources;
    - 6 per list for schema, plus 2 per view;
    - 2 per page of 200 records.
  - Applied to the 10/27 counts, the model puts a full v1.0.0 run at about
    730–790 of 996 requests. So v1.0.0 would probably complete today, with
    little headroom left as the site grows.
  - Also, the Health Check's 995-request stop does not carry over to this
    collector, because the two make different reads.
  - Fix: `ERP_Site_Inventory_v1.1.0.zip` adds SCHEMA, PAGES and RECORDS
    modes. Its RECORDS mode can name lists. Before reading any record it
    estimates the record requests and stops if they won't fit the budget.
  - Regressions in `tests/test_site_inventory.py`: budget refusal before any
    record read; mode and list validation; the oversize-list stop; RECORDS
    filtering.
  - Regressions in `tests/test_diag_tools.py`: a RECORDS export cannot
    become a schema baseline (`NO_SCHEMA`).
- Lesson (rule 31 stands): estimate request use from measured cost and
  current counts. Do not reason from another flow's budget stop.
- Update 2026-10-28 15:55 UTC — tenant runs: Status Fixed (tenant-verified).
  - OBSERVED: SCHEMA run 20261028T152517Z, COMPLETE.json present: version
    1.1.0, 55 lists, 566 requests.
  - OBSERVED: RECORDS run 20261028T154303Z, COMPLETE.json present: 42 lists,
    estimate 218, actual 234. 234 = 218 + 16 fixed requests, so the cost model
    matched exactly.
  - The text_1 trigger input works in the tenant.

### ERR-0043 — List CSV exports omit the item ID, so rows cannot be matched to findings
- Logged: 2026-10-28 14:57 UTC · Status: Open (process)
- Component / package: Owner-supplied list CSVs
- Stage: Evidence collection
- Evidence: OBSERVED — none of the 16 CSVs in the repo has an `ID` column.
  The Health findings name rows by ID (Processing Queue 785–787; ERP
  Projects 3–4). Lookup columns export the display value, not the ID.
- Cause: Confirmed — SharePoint "Export to CSV" includes only the columns in
  the current view, and default views hide ID.
- Do not repeat: Requesting list CSVs without saying to show ID (and
  Created, Modified, Created By, Modified By) and to clear filters first.
- Fix / next step: The owner adds those columns to the view before
  exporting. The CSVs go in `diagnostics/records/` with the export date.
- Regression: n/a (process).

### ERR-0044 — Moving the Windows worker modules into a subfolder broke the PO review CLI
- Logged: 2026-10-28 15:53 UTC · Status: Fixed (move reverted before any
  release)
- Component / package: `review_po_pdfs.py` (and the two other root worker
  modules) during the repository file reorganization
- Stage: Local test (full suite)
- Evidence: OBSERVED — after `git mv` into `workers/`, the full suite raised
  a new error,
  `test_po_pdf_review…test_cli_saves_private_report_and_refuses_overwrite`:
  "Store the private JSON report inside the gitignored samples directory."
  `review_po_pdfs.py` line 563 resolves `samples` as
  `Path(__file__).resolve().parent / "samples"`, so in `workers/` it looked
  for `workers/samples`.
- Cause: Confirmed — the module finds `samples/` relative to its own
  location. Its source is also embedded verbatim in the Windows installers
  (`ERP PDF Automation.ps1`, `ERP PO Review.ps1`) and hashed as the deployed
  worker. Fixing the path would have changed deployed worker code only to
  tidy files.
- Do not repeat: Moving a file that locates neighbors relative to itself, or
  whose source is embedded in shipped installers, without checking first.
- Fix / next step: The three worker modules were moved back to the root, and
  their path edits were reverted. The other moves (`flows/`, `schema/`, the
  CSVs to `samples/erp-exports/`, and `reference/`) stand.
- Final layout suite: 417 tests, 1 failure and 2 errors, all known
  (ERR-0035, ERR-0036).
- Regression: the existing `test_po_pdf_review` CLI test caught it.

### ERR-0045 — Intake package preflight assumed manifest and flow IDs match
- Logged: 2026-10-28 16:51 UTC · Status: Resolved locally; v1.2.1 emitted,
  not tenant deployed
- Component / package: `tools/build_intake_error_logging.py`, targeting
  Update-only `ERP_Intake_600000_v1.2.0.zip`
- Stage: Local package build
- Evidence: OBSERVED — the first local v1.2.1 build stopped before emitting
  any release because the 600000 package's manifest resource ID differed
  from the flow definition's `name`/`id`.
- Cause: Confirmed — this existing Update package intentionally retains a
  different package resource path ID and deployed flow identity. The builder
  had incorrectly required equality.
- Do not repeat: Assuming manifest resource IDs and embedded flow definition
  IDs are equal when validating an Update package.
- Fix / next step: Keep the manifest/resource path relationship check and
  preserve the original embedded flow `name`/`id`; rerun focused package tests
  and build all 13 revisions into a new version.
- Regression: `tests.test_intake_error_logging` verifies Update-only metadata
  and identity-preserving package transformation.
- Update 2026-10-28 16:55 UTC: Built all 13 Update-only v1.2.1 packages and the
  bundle after the correction. Focused package tests and archive/checksum
  validation pass. Tenant import and live acceptance remain pending.

### ERR-0046 — Existing processor diagnostics were not surfaced before requesting them again
- Logged: 2026-10-28 17:12 UTC · Status: Corrected in project record
- Component / package: Assistant evidence review; processor/dispatcher diagnosis
- Stage: Diagnostic interpretation / owner communication
- Evidence: OBSERVED — the repo already contained the 10/27 Health Check,
  10/27 Flow Inventory, 10/28 full RECORDS inventory, PDF Queue CSV and prior
  run/screenshot notes. Those establish a large `PENDING` backlog, intake rows
  marked `NEEDS_PROCESSOR_BUILD`/`NEEDS_MAPPING`, 50 exact PDF worker mismatch
  messages, and PDF Results `Stopped` at v1.0.6. The assistant nevertheless
  stated that the causes were not yet visible and requested queue/result/worker
  evidence, including data already present.
- Cause: Confirmed — evidence was not reconciled across repository exports and
  diagnostic reports before asking the owner to supply it again.
- Do not repeat: Requesting duplicate health/inventory/worker evidence before
  searching existing diagnostics, screenshots and history.
- Fix / next step: Corrected ERR-0006/0007, README Work log and CHAT HISTORY
  with the existing evidence and its limits. Only a post-10/27 Dispatch run
  history and confirmation of later package import/enabled state remain
  necessary to isolate the current dispatch blocker. No full Health Check
  rerun or duplicate worker error capture is needed.
- Regression: Prevention rule 34; manual evidence-source cross-check.
- Update 2026-10-28 18:30 UTC: The 10/28 RECORDS export also settles the
  Dispatch question without a run history: about 71 rows/day leave PENDING
  (10/22–10/27), exactly the 3-per-hour cap. Dispatch is running; throughput
  and ordering are the blocker (see ERR-0007 update).

### ERR-0047 — Reconciliation advanced only 519000 (and partly 526000/600000); 10 libraries never started
- Logged: 2026-10-28 18:30 UTC · Status: Fixed locally (2026-11-02; v1.2.2 built, not deployed; see update)
- Component / package: Flow 2 ERP Reconciliation, paired v1.1.1/v1.2.0
  (`tools/build_paired_intake.py`, manual trigger with a `library` selector)
- Stage: Tenant run / operating procedure
- Evidence: OBSERVED — ERP Reconciliation Control in the 10/28 RECORDS export
  (`diagnostics/health/ERP-Inventory-20261028T154303Z-...zip`):
  `SI_PROJECTS_519000` LastItemID 2242 (modified 10/21 18:58),
  `SI_PROJECTS_526000` 53 (10/21 18:46), `SI_PROJECTS_600000` 1039 (unchanged
  since 10/19), `SI_PROJECTS_518000` 0 (row modified 10/21 18:55, never
  advanced). The other 9 rows (520000–525000, 700000, 800000, 900000) are still
  0 and were never modified after Setup created them on 10/21 17:14. No row has
  changed since 10/21 18:58. Owner report 2026-10-28: "reconciliation control
  only targeted 519000 projects and never continued to the others." The same
  pattern was recorded in CHAT HISTORY on 10/26 but never logged as an error.
- Cause: Confirmed (design/procedure) — the flow is manual-only and processes
  one owner-selected library per run, 50 items per run. Nothing rotates to the
  next library or resumes on a schedule; recurrence is deliberately OFF
  (ERR-0025 budget). The deployment instructions never set out a run plan
  for all 13 libraries. Suspected (unverified): 518000's 10/21 run ended without
  advancing (empty library page or a stop). Its run history has not been seen.
- Do not repeat: Treating one successful manual reconciliation run as coverage
  of all libraries; recording a stalled cursor only as an observation instead
  of an error; enabling a recurring all-library sweep without a request
  estimate (one new file is about 44 actions, so 50 files is about 2,200).
  Every reconciled file also adds Processing Queue rows the dispatcher must
  absorb (ERR-0007).
- Fix / next step: After the dispatcher throughput fix (ERR-0007), design a
  budgeted rotation: one library per run, choosing the least-recently-advanced
  control row, with a per-run action estimate. Until then, give the owner a
  written manual run plan that lists every library, run order and a stop
  condition. Ask for the 518000 run history only if 518000 again ends without
  advancing.
- Regression: pending — a rotation test proving every control row is selected
  in turn and that a non-advancing library cannot block the others.
  *(2026-11-02: in place; see the update below.)*
- Update 2026-10-28 18:35 UTC: Owner screenshot of ERP Reconciliation Control
  (All Items, 10/28 1:19 PM local) shows the same values as the export:
  600000 1,039; 518000 0; 519000 2,242; 520000–525000 0; 526000 53; 700000 0
  (800000/900000 are below the visible area). Run Owner is blank on every
  visible row, so no reconciliation run lock is held. The rows are idle; they
  are not stuck behind a lock. Evidence: OBSERVED (live screenshot). Status
  unchanged: Open.
- Update 2026-11-02 15:30 UTC — Status: Fixed locally (v1.2.2 built; not
  imported). Owner approved the rotation build. *(Version and SHA corrected
  2026-11-02 15:35 UTC; see "Version number corrected" below.)*
  - Change: `ERP_Reconciliation_v1.2.2.zip`, an Update of v1.2.0 built with
    `python tools/build_document_processors.py --reconciliation-only`.
    v1.2.0 moved to `packages/archive/` and is the Update donor. The library
    choice gains **AUTO**, now the default. AUTO reads the control rows,
    oldest `Modified` first, and takes the first row that names a known
    library, has no `RunOwner`, has a whole-number cursor of 0 or more, and
    is the only row with that name (ignoring case, like the `Title eq`
    lookup). With no such row it stops before any write at
    `PAIRED INTAKE: NO_ELIGIBLE_RECONCILIATION_LIBRARY`. Naming a library
    works as before.
  - Design change from the plan above: the rotation picks the least recently
    *attempted* row, not the least recently *advanced* one. Claim and release
    write the row on every run, so `Modified` moves even when the cursor does
    not (OBSERVED: 518000 on 10/21). An empty page keeps the cursor and still
    releases the lock (from the built definition, `Backfill_Next_Cursor` and
    `Commit_Backfill_Checkpoint`). Picking the least recently advanced row
    would choose a library with no new files forever.
  - 518000: the 10/27 Health Check counted 0 files in 518000. Its source
    resource was not among the reads cut short by the request budget, so this
    fits its 10/21 run not moving the cursor. DERIVED, not confirmed in the
    tenant; the run history is still unseen.
  - Regression: `tests.test_document_processors.ReconciliationRotationTests`
    (6 tests, using the 10/28 control-row snapshot). They cover every row
    getting a turn over 26 runs, 518000 never advancing, a 523000 lock left
    held, a fractional cursor, exact and case-variant duplicate rows, explicit
    choice, a missing input defaulting to AUTO, unusable or foreign rows, the
    empty-candidate stop, and Update identity with a clean release gate. Four
    deliberate code breaks (removing the lock, cursor-format or duplicate-name
    filter, or the `Modified` ordering) each made a test fail.
  - Evidence: local build, tests, `release-gate` (0 findings on all 28
    release flow ZIPs) and `flow-diff` against v1.2.0 (only the 5 rotation
    actions, `Backfill_Summary`, `Select_Source_Contract` and the trigger's
    library choice change). Release SHA-256
    `557c4a6c05503eb197d1e9783351b9293ec7586dc37dfae08bb733f1c3db0b4b`. Not
    tenant acceptance.
  - Run plan: README "Reconciliation v1.2.2". One AUTO run per day at most,
    and only after Dispatch v1.2.2 is accepted. Owner decision still needed:
    about 490,000 files (lower bound) at 50 items per run means at least about
    9,800 runs. The rotation gives fairness, not full coverage.
  - Still open: tenant import and the first AUTO run (send its
    `Backfill_Summary` and action count), plus the coverage decision.
  - Caught before handover (local): the first v1.2.1 build (SHA-256
    `fe70db1b…6e436`, 15:19 UTC) filtered only locks and negative or missing
    cursors. A fractional cursor or a duplicate row title would still have
    passed, and then stopped every AUTO run at
    `CONTROL_CHECKPOINT_INVALID_OR_LOCKED` or
    `CONTROL_ROW_MISSING_OR_DUPLICATE`. Those stops come before the claim and
    write nothing, so `Modified` never moves and the same row is chosen
    again: ERR-0047 in a new form. No such row existed on 10/28. The filter
    now mirrors every pre-claim check. Neither build had been handed over or
    imported.
  - Version number corrected (2026-11-02 15:35 UTC): the fix above was first
    applied by rebuilding v1.2.1 in place (SHA-256 `28d22f56…b91a`). That
    breaks Prevention rule 25 (never rebuild under an existing version
    number). Corrected by building the same change as **v1.2.2**; v1.2.1
    (the in-place rebuild) is archived and must never be imported. The
    original `fe70db1b…` bytes no longer exist. `flow-diff` shows the
    archived v1.2.1 and v1.2.2 have the same actions. `--reconciliation-only`
    now builds in a staging folder, refuses if the target exists in releases
    or archive, and refuses on a second run, so it cannot repeat this.
    Evidence: local only.
  - Do not repeat: a selector that orders by a timestamp the run writes must
    skip every row that a later write-free stop would reject (Prevention
    rule 37). Bump the version before any rebuild, even before handover
    (rule 25).

### ERR-0048 — Dispatch v1.2.1 failed at Initialize_RetiredRequestIds (`createArray()` with no parameters)
- Logged: 2026-10-28 19:05 UTC · Status: Fix built (v1.2.2), not deployed
- Status update 2026-11-02 17:16 UTC: Resolved for the owner-reported
  v1.2.2 successful run. The supplied screenshot identifies **ERP Processors
  Dispatch v1.2.2**, not Reconciliation, and shows a successful flow run.
  This closes the reported run failure, not full business acceptance:
  Dispatch_Summary, actual selected/completed counts and destination rows
  are not visible. No fresh deployed-definition fingerprint was supplied.
  Do not rerun just to obtain evidence already available in that run.
- Component / package: ERP Processors Dispatch v1.2.1
  (`tools/build_document_processors.py`, `prioritize_and_supersede`)
- Stage: Tenant run (first manual run after the Update import, 10/28 ~1:36 PM local)
- Evidence: OBSERVED — owner screenshots and Read_Pending_Requests output.
  Read_Priority_Requests and Read_Pending_Requests succeeded (200; 4 PENDING
  OTHER/TRANSMITTAL_SUPPORT rows). Initialize_RetiredRequestIds failed:
  "InvalidTemplate ... The template language function 'createArray' expects a
  comma separated list of parameters. The function was invoked with no
  parameters." Retire_Stale_Requests, Select_Unretired_Requests and
  Process_Requests were skipped, so **no queue row was written** (safe stop).
- Correction 2026-11-02 13:26 UTC: the preceding no-write conclusion is
  withdrawn. The screenshots prove the later loops were skipped, not that
  the whole run was read-only. `Sync_Waiting_Requests` precedes the failed
  initializer and can write queue timestamps and terminal states. See
  ERR-0049. The actual earlier writes in the owner's run remain unverified.
- Cause: Confirmed — the variable was initialized with `@createArray()`. The
  platform rejects a zero-argument call when it is evaluated. Local simulator
  `createArray` accepted zero arguments, so the 46 local tests passed. Existing
  `coalesce(...,createArray())` fallbacks in Health Check/Flow Inventory have
  run live because they are never evaluated when the first value is present.
- Do not repeat: Using `@createArray()` to create an empty array. Treating a
  simulator pass as proof that an expression is valid on the platform.
- Fix / next step: v1.2.2 initializes `RetiredRequestIds` with a literal `[]`
  and bumps DISPATCHER_VERSION to 1.2.2 (Prevention rule 25). Package
  `ERP_Processors_Dispatch_v1.2.2.zip`; `flow-diff` against v1.2.1 shows only
  that variable and the version strings. Owner imports it as Update over the
  same Dispatch flow and runs it once. Until then, each hourly v1.2.1 run
  makes two reads and stops before any write.
- Regression: `test_no_argument_free_create_array` (static guard in
  `tests/test_document_processors.py`). A simulator-level rejection was tried
  and reverted because it broke Health Check tests that rely on the unreached
  fallback.
- Update 2026-11-02 13:26 UTC (offline release audit): the actual v1.2.2 ZIP
  matches `dispatcher_definition()` exactly, initializes RetiredRequestIds
  as literal `[]`, retains hourly recurrence/concurrency 1, and preserves
  v1.2.0 donor identity and connections. `flow-diff` against the archived
  v1.2.1 ZIP shows only the initializer and three version-bearing actions.
  This comparison is against a saved release, not a fresh deployed export.
  No tenant acceptance is claimed. Turn off failed v1.2.1 before updating;
  the earlier "two reads and stops before any write" instruction is withdrawn.
  Five zero-argument createArray calls remain in diagnostic packages (three
  Flow Inventory v1.0.0, two Health Check v1.1.0), all inside coalesce
  fallbacks. They remain latent failure paths if the input is absent/null;
  do not regard them as safe merely because prior runs passed.
- Update 2026-11-02 13:38 UTC: another owner screenshot shows the same
  v1.2.1 Initialize_RetiredRequestIds failure. Added to this existing entry,
  not logged as a new cause. The activity page also shows an aggregate of
  successful Dispatch runs; that does not prove this failed run succeeded,
  that a corrected definition is deployed, or that business rows were written.

### ERR-0049 — Dispatch failure was incorrectly described as a read-only stop
- Logged: 2026-11-02 13:26 UTC · Status: Open (guidance corrected; tenant writes unknown)
- Component / package: Dispatch v1.2.1; deployment instructions and ERR-0048
- Stage: Offline code audit / synthetic reproduction
- Evidence: OBSERVED in archived v1.2.1 definition: Read_Priority_Requests
  follows Sync_Waiting_Requests, which can run Rotate_Before_Outcome_Read and
  Save_Worker_Outcome before Initialize_RetiredRequestIds. Synthetic execution
  with the tenant's zero-argument createArray rejection reproduced a waiting
  request changing to FAILED and its LastCheckedAt advancing, followed by the
  initializer failing and Process_Requests not executing. Result:
  `diagnostics/audit-20261102/dispatch-write-boundary.json`.
- Symptom: prior advice said no queue rows changed and v1.2.1 was safe to
  leave enabled because each failed run made only two reads. That is not
  supported. The screenshot does not show whether earlier polling wrote.
- Cause: Confirmed (analysis error) — the failure boundary was assessed from
  the visible failed action without tracing its predecessors.
- Do not repeat: Equating skipped downstream write actions with a read-only
  run. Do not reset or rerun potentially modified rows blindly.
- Fix / next step: README guidance corrected. Owner turns off v1.2.1 and
  waits for active runs before the v1.2.2 Update. Check earlier waiting-stage
  actions if determining what the failed run changed; do not demand another
  whole-site export just to repeat existing evidence.
- Regression: offline synthetic reproduction above; no new permanent
  simulator test added during this diagnostics-only task.

### ERR-0050 — 526000 intake cannot read source item 24157's file identity
- Logged: 2026-11-02 13:38 UTC · Status: Open
- Component / package: INTAKE-526000, displayed v1.2.0
- Stage: Tenant run, response Date 2026-10-28 11:56:22 UTC
- Evidence: OBSERVED — owner screenshot and pasted HTTP 400 from
  Read_Source_File_Identity. SharePoint reports
  `-2147024809, System.ArgumentException`: "Item does not exist. It may have
  been deleted by another user." The read is
  `lists(guid'0c9c8559-17f6-47c1-ab34-0a334e5bceac')/items(24157)/File?$select=UniqueId`.
- Symptom: Resolve_Source_File_Identity fails and the downstream source-GUID
  action is skipped for this event.
- Cause: Suspected — a stale event/item reference, source move/deletion, or
  another identity/access problem. The server message does not prove who
  deleted anything, or that deletion rather than another cause occurred.
  This is a new specific runtime incident, related to but not established as
  the same cause as ERR-0012's stale/orphaned records.
- Do not repeat: Treating every missing-item read as a transient outage;
  blind resubmission; changing, recreating or moving source files to make
  intake pass. Source libraries remain read-only.
- Fix / next step: First reconcile the deployed definition with the release.
  Then inspect this run's trigger item ID/library/path and the read-only
  source/history evidence for item 24157. Current Intake v1.2.1 still has
  this read; error logging is not a fix for a missing source identity.
- Regression: none yet; identifying the exact cause requires the affected
  event's input/history, not another whole-site diagnostic sweep.

### ERR-0051 — 525000 intake stops on a Processing Request identity mismatch
- Logged: 2026-11-02 13:38 UTC · Status: Open
- Component / package: INTAKE-525000, displayed v1.2.0
- Stage: Tenant run (activity view: October 27, 10:11am local; UTC unknown)
- Evidence: OBSERVED — owner screenshots show Processing_Request_Identity's
  false branch executing Stop_Processing_Request_COLLISION:
  `@int('PAIRED INTAKE: Processing_Request_COLLISION')`.
- Symptom: The guard deliberately fails with an int conversion error.
  This is not an accidental attempt to parse a business number. The returned
  queue row failed one or more identity comparisons; the mismatching field
  is not visible in the supplied screenshots.
- Cause: Confirmed guard rejection; underlying mismatch Suspected/unknown.
  The current builder compares Title, SourceRecordKey, ProjectNumber,
  DocumentFamily, SourceLibraryId/Root, SourceItemId/UniqueId,
  SourceModified/Version, SourceName/Path and SourceDocumentURL. Do not infer
  a duplicate, malicious collision, or corrupt row solely from the stop name.
- Do not repeat: Removing the guard, replacing its deliberate int() failure
  with a successful action, deleting the queue row, resetting statuses or
  retrying blindly. Earlier queue creation/read steps may have run; this
  screenshot does not establish a wholly read-only stop.
- Fix / next step: Reconcile deployed version first. Compare
  Processing_Request_Read's returned row with the same run's Source_Event_Key,
  Source_Record_Key, Project Number Candidate, Document Family and source
  identity outputs to name the first mismatching field. Current Intake
  v1.2.1 retains this guard; no correction for this mismatch is yet proven.
- Regression: none specific to this incident yet.
- Manual capture for ERR-0032/0048/0050/0051:
  `diagnostics/inbox/manual-intake-errors-20261102/evidence.json`
  (`provenance: MANUAL`, unnecessary headers/cookies omitted). Analyzed with
  `python3 -m tools.diag analyze`; summary and ai-analysis are under
  `diagnostics/audit-20261102/manual-intake-analysis/`. Drift is
  SOURCE_RUNTIME_MISMATCH for all four components based on observed labels
  versus local versions; full deployed definition fingerprints are absent.
  Earlier writes remain unknown. Generic analyzer requests for every list
  are not a requirement to repeat the whole-site exports.

### ERR-0052 — Facelift companion List web parts bind to the primary page list
- Logged: 2026-11-02 17:16 UTC · Status: Fixed locally in v1.1.8 (18:07 UTC); tenant acceptance pending
- Component / package: FACELIFT v1.1.7; shared Portal List helper and Restore
  canvas reconstruction
- Stage: Local test of the actual shipped ZIP
- Evidence: OBSERVED — FaceliftSimulator executed the unmodified release
  definition successfully and activated ERP-Overview.aspx, but the resulting
  CanvasContent1 contains four incorrect companion bindings:
  Procurement / ERP Import Exceptions -> ERP PO Lines;
  Receiving / ERP Receipts -> ERP PO Lines;
  Requisitions / ERP Material Demand Lines -> ERP Requisitions;
  Documents / ERP Document Register -> ERP Source Documents.
  Each also receives the primary list's view and root, not the companion's.
- Symptom: a successful apply can show the wrong records under the intended
  companion heading. No tenant occurrence is claimed.
- Cause: Confirmed — `tools/build_erp_portal.py:list_control` uses the same
  three `__PORTAL_*__` placeholders for every list. Facelift `canvas` adds
  companions with that helper, but `New_Workspace_Canvas` globally substitutes
  only the page's primary list/view/root. Preflight saves one binding per
  page; `resolved_canvas`, used by Restore, repeats the same substitution.
  The native preview renders list labels without querying or validating IDs.
- Do not repeat: Treating label checks, absence of unresolved tokens,
  generated-canvas readback equality or exact preview parity as independent
  proof of correct business-list targets. Do not apply v1.1.7.
- Fix / next step: prepare a new Facelift v1.1.8 and compatible Restore after
  owner authorization. Resolve every referenced list/view independently,
  keep backup and legacy-version reconstruction consistent, and verify actual
  list/view/root values. Archive v1.1.7 only when its replacement is built.
  Description policy remains a separate owner choice; choosing A no longer
  avoids a new version. No package/source fix was made in this review.
- Regression: session-only `ship_binding_regression.py` ran two tests against
  the shipped ZIP: all 26 saved preview pages match, but the independent
  binding test fails for all four companions. The existing nine-suite run
  passed 163 tests, demonstrating the missing semantic assertion. Promote
  this regression into the repository as part of the authorized correction.
- Update 2026-11-02 18:07 UTC: owner authorized v1.1.8. Separate companion
  tokens and read-only metadata/view capture now feed Apply, saved backups and
  Restore. New backup contracts and IDs are checked against independently
  captured view metadata; historical backups retain their original canvas
  reconstruction. Preflight workspace iteration is serial so the optional
  binding cannot leak between pages. The native renderer rejects inconsistent
  token/list/view combinations instead of trusting headings.
  `test_every_list_part_binds_its_own_list_view_and_root` and invalid
  companion prerequisite/backup tests are now in `tests/test_erp_facelift_flow.py`.
  The actual released ZIP also passed every list/view/root assertion, default
  read-only Preflight and complete/partial recovery; all 26 saved native pages
  match actual-ZIP generation. v1.1.7 Facelift/Restore moved to archive with
  original bytes preserved. No tenant Apply or acceptance is claimed.
- Update 2026-11-03 14:01 UTC: OWNER-REPORTED, the v1.1.8 Preflight-only run
  passed in the tenant on 2026-11-02 (26 pages, 57 views, no site change).
  The Apply then stopped on the first page (ERR-0056). The four companion
  pages' readbacks were not supplied, so tenant acceptance of this fix is
  still pending. v1.1.9 keeps the same binding logic.

### ERR-0053 — Health mockup shows Processing Queue data under a PDF Queue heading
- Logged: 2026-11-02 17:16 UTC · Status: Fixed locally (18:07 UTC)
- Component / package: `tools/build_erp_mockups.mjs`,
  `mockups/ERP_Health_Mockup.html`, ERP Mockup Review bundle
- Stage: Local browser inspection / code audit
- Evidence: OBSERVED — the shipped Health page binds ERP PDF Queue /
  ERP Portal - PDF Jobs (Title, ProjectNumber, SourceName, JobState,
  ResultMessage). The mockup labels its part ERP PDF Queue but shows
  Project Number, Document Family, Source Name, Status, Last Error.
- Cause: Confirmed — the Health workspace sample specification reads ERP
  Processing Queue, while the final renderer labels that body with the
  different `page.list` from the package contract. This is a mockup defect,
  not evidence that the shipped Health page reads Processing Queue.
- Do not repeat: Presenting that sample table as the output of the shipped
  PDF Jobs view, or silently changing the live page's data scope to match it.
- Fix / next step: align mockup samples/columns with the actual declared view,
  or separately approve a new Health-page contract. Portal readiness/queue
  metrics remain deferred under the owner's option A, not authorized here.
- Regression: session `ship_visual_review.py` captured the DOM from all 26
  page pairs with HTTP(S) blocked; repository semantic-view test not added yet.
- Update 2026-11-02 18:07 UTC: generator now reads ERP PDF Queue samples and
  declares their source list alongside the body; mismatched package/data
  bindings fail explicitly. Final generated Health DOM has Title, Project
  Number, Source Name, Job State and Result Message, with ERP Portal - PDF Jobs.
  The actual v1.1.8 review ZIP matches saved outputs. Confirmed by the
  session's `facelift_118_final_check.py`; no Processing Queue scope added to
  the deployed Health page and no live data query.

### ERR-0054 — Command Center mockup overflows a phone-width viewport
- Logged: 2026-11-02 17:16 UTC · Status: Fixed locally (18:07 UTC)
- Component / package: `mockups/ERP_Command_Center_Mockup_v2.html`,
  ERP Mockup Review bundle; local HTML only
- Stage: Local browser inspection
- Evidence: OBSERVED — Chromium at a 390 x 844 viewport reports document
  scrollWidth 468. The Portfolio monitor table is about 450 px wide and its
  containing grid items extend to x=468.48. The package-derived Overview
  preview does not overflow at the same viewport, but has no runtime rows.
- Cause: Confirmed — the sample table's nonwrapping headers/min-content
  width expands the grid items; the List wrapper has overflow: visible.
- Do not repeat: Calling the hand-written mockup a pixel-perfect mobile
  rendering of native SharePoint, or fixing this by injecting custom CSS into
  the deployed native pages.
- Fix / next step: constrain the local mockup's grid/table viewport in its
  source template and refresh the review bundle, then check narrow widths.
  Native SharePoint table responsiveness still requires tenant acceptance.
- Regression: session browser measurement/screenshots retained; repository
  responsive-layout regression not added during this read-only code review.
- Update 2026-11-02 18:07 UTC: local grid children can shrink and the List
  wrapper scrolls horizontally rather than expanding the document. All 52
  saved native/design pages pass 208 browser cases at 320/390/768/1440 px,
  including open menus. `tests.test_erp_facelift_preview` now checks both
  Overview shells across ten widths. Review bundle refreshed; no CSS is
  injected into SharePoint and no tenant responsiveness claim is made.

### ERR-0055 — Local preview navigation expands beyond narrow viewports
- Logged: 2026-11-02 17:58 UTC · Status: Fixed locally; verified 18:07 UTC
- Component / package: `tools/build_erp_facelift_preview.py` and the
  Command Center mockup shell; local HTML only
- Stage: Local browser test during v1.1.8 preparation
- Evidence: OBSERVED — opening the native preview's navigation with keyboard
  focus expanded document width to 391 at both 320 and 390 px viewports.
  The expanded regression also found the mockup menu extending to 794 px at
  a 768 px viewport. Closed-menu checks had missed both. No tenant behavior
  is inferred.
- Cause: Confirmed — a 240 px dropdown was left-aligned to a right-hand
  navigation item, without a phone-width boundary.
- Do not repeat: Testing only a closed menu when checking responsive navigation,
  or injecting the local preview's CSS into native SharePoint pages.
- Fix / next step: right-align and constrain the local dropdown at phone
  widths; verify 320/390/768/1440 with the menu open. Native SharePoint still
  controls the deployed menu's rendering.
- Regression: `tests.test_erp_facelift_preview.NativePreviewTests.test_mobile_overflow_with_menu_open`;
  HTTP(S) is blocked. It skips explicitly when local Playwright/Chromium is absent.
- Update 2026-11-02 18:07 UTC: an intermediate global right-alignment fix
  put the mockup menu's left edge at -10.4375 px on 320/390 px phones.
  Final CSS uses phone-specific left alignment for that shell, right alignment
  at larger widths, and removes its clipping navigation scroller. The native
  shell uses bounded right alignment at phone widths. Four preview tests pass
  without skips, including ten widths and a hit test on the last menu link;
  all 52 final saved pages also pass at four widths. Do not weaken geometry
  checks to accommodate a menu outside the viewport.

### ERR-0056 — Facelift v1.1.8 Apply stopped: SharePoint added `;` to the Overview hero image style
- Logged: 2026-11-03 14:01 UTC · Status: Fixed locally in v1.1.10 (2026-11-03 15:05 UTC; first fixed in v1.1.9, which was archived before any tenant run because of the apostrophe risk below); tenant recovery and acceptance pending (closes as Resolved when the close criteria at the end of this entry are met)
- Component / package: FACELIFT `ERP_Site_Facelift_v1.1.8.zip` (Apply).
  Fixed in `ERP_Site_Facelift_v1.1.9.zip` and
  `ERP_Site_Facelift_Restore_v1.1.9.zip`. Superseded 2026-11-03 15:05 UTC
  by `ERP_Site_Facelift_v1.1.10.zip` and
  `ERP_Site_Facelift_Restore_v1.1.10.zip`; the v1.1.9 pair is in
  `packages/archive/` and must not be imported.
- Stage: Tenant run, 2026-11-02 about 19:22 UTC, run
  `08584079600920279319170262862CU20`. Outcome `PARTIAL_APPLY`.
- Evidence: OWNER-REPORTED stop text and screenshot, plus the OBSERVED raw
  `Read_Migrated_Canvas` output.
  - Readable stop `Migrated_Canvas_Mismatch`: "PORTAL STOP:
    ERP-Overview.aspx - SharePoint did not retain the expected title,
    canvas, layout or published state. Compare Read_Migrated_Canvas with the
    backup." The InvalidTemplate `json()` error in the screenshot is how a
    readable stop appears.
  - Readback: HTTP 200, Title `ERP Command Center`, PageLayoutType `Home`,
    File Level 1 (published), CheckOutType 2, ETag version 25.
  - DERIVED: after the v1.1.8 normalization, the only difference in the
    whole canvas is the hero `<img>` style. Live:
    `display&#58;block;width&#58;100%;height&#58;auto;max-height&#58;420px;`.
    Written: `display:block;width:100%;height:auto;max-height:420px`.
    With a trailing-`;` rule, the full canvas matches.
  - Diagnostic Engine, MANUAL package
    `diagnostics/inbox/20261102-facelift-apply`: PARTIAL_APPLY,
    READBACK_MISMATCH, last good CP-100, first bad CP-110.
- Symptom:
  - The Apply wrote the site header (`Apply_Site_Header` must succeed before
    the page loop runs), published the new Overview, then stopped.
  - DERIVED from runAfter: view styling, the workspace menu, header
    verification, the homepage switch and the lock release did not run.
    PortalRunLock is still held by this run.
  - The page loop runs one page at a time and continues after a failed
    page. The other 25 pages were most likely written and verified
    (INFERRED; their results were not supplied).
- Cause: Confirmed.
  - SharePoint ends every inline `style` value with `;` on publish.
  - v1.1.8 allowed that only for the two portal colour styles. Overview is
    the only page with another inline style, the hero image.
  - The local simulator re-spelled only those two colour styles, so the
    local tests passed.
  - Same class as ERR-0023: SharePoint re-spells a value on save.
  - Why nothing caught it before the write (added 2026-11-03 14:40 UTC):
    the Preflight writes nothing, so it never sees how SharePoint stores
    new markup. The first real test of a new canvas is the Apply's own
    readback, after the page is already written and published. Only an
    earlier tenant readback of the same markup, or a whole-class rule in
    both the normalizer and the simulator, protects that check
    (Prevention rule 43).
- Do not repeat:
  - Allowing re-spellings value by value. Normalize the whole class (every
    inline style value) and make the simulator re-spell the whole class.
  - Rerunning v1.1.8 over this partial apply, or clearing the lock.
  - Treating a passed Preflight as proof that the Apply's readback checks
    will pass.
  - Shipping page text with a character that no live readback shows (the
    v1.1.8/v1.1.9 apostrophe) without a whole-class rule for it (added
    2026-11-03 15:05 UTC).
- Fix / next step:
  - v1.1.9 adds a general `;"` → `"` rule to every normalized canvas
    comparison in Facelift and Restore: migrated page, Description repair
    readback, backup ownership, prepared canvases and workspace ownership.
    The rule stays last in the chain, after `%20`, because the Restore
    hardening finds chains by the colour pair followed by `%20`.
  - Restore v1.1.9 accepts v1.1.8 backups. It recognizes the published
    Overview through the normalized expected canvas, whatever its version
    number.
  - Added as a precaution, not observed live: `&amp;` tolerance when
    matching navigation titles.
  - Owner:
    1. Import Restore v1.1.9 and turn it on.
    2. Run it with
       `/sites/HoustonOperationsERP/SiteAssets/ERP-Facelift-08584079600920279319170262862CU20`.
    3. After it reports RESTORED, update the Facelift flow to v1.1.9.
    4. Run Preflight, then Apply.
    (2026-11-03 15:05 UTC: superseded. Use the v1.1.10 steps in the
    "Open risk resolved locally" note below.)
  - Also found: the error-code scanner skipped readable stops whose message
    is built with `concat()`, including this one. Logged separately as
    ERR-0057 (2026-11-03 14:40 UTC), because it has a different cause.
- Regression:
  - `tests/test_erp_facelift_recovery.py`:
    `test_v118_overview_style_semicolon_partial_apply_restores_then_current_release_applies`
    and `test_row_format_has_no_characters_sharepoint_reencodes_in_view_formatters`.
  - The simulator in `tests/test_erp_facelift_flow.py` now re-spells every
    inline style.
  - Fixture
    `tests/fixtures/diagnostics/facelift-v118-overview-style-partial-apply/`.
  - Checked against the live data, 2026-11-03 14:40 UTC (DERIVED from the
    owner's OBSERVED `Read_Migrated_Canvas` output, with the run-time list,
    view, site, web and library values taken from it): the v1.1.8 rules
    reject the full live Overview canvas; the v1.1.9 rules accept it.
  - Results, 2026-11-03 (LOCAL only, not tenant acceptance): 83 focused
    Facelift tests, 55 diagnostic tests and 7 release-folder tests pass;
    release gate 0 findings across 28 flow ZIPs. Full suite: 488 tests in
    792.272 s, no assertion failures, plus the two known setup errors in
    LiveIntakeTests/PairedIntakeTests (ERR-0036; Linux lacks
    System.Windows.Forms).
  - Added 2026-11-03 15:05 UTC for v1.1.10 (the apostrophe class):
    - `tests/test_erp_facelift_recovery.py`:
      `test_library_title_apostrophe_applies_and_restores_in_any_sharepoint_spelling`
      (a library titled "Owner's Files": all four spellings apply and
      restore; the same site stops v1.1.9 on 7 pages) and
      `test_packaged_page_text_uses_only_spellings_seen_in_live_readbacks`
      (rule 43 guard).
    - `tests/test_erp_facelift_flow.py`:
      `test_every_canvas_comparison_treats_apostrophe_spellings_as_one`
      (every chain in both flows carries the three apostrophe pairs).
    - The v1.1.8 replay also runs with SharePoint re-spelling `'` as `&#39;`
      or `&#x27;`. The four privacy pages then stop too, and recovery still
      works.
  - Results, 2026-11-03 15:05 UTC, v1.1.10 (LOCAL only, not tenant
    acceptance): 86 focused Facelift tests pass (the 83 above plus the 3
    new ones); 62 release-folder, release-gate and diagnostic tests pass;
    release gate 0 findings across 28 flow ZIPs. Full suite: 491 tests in
    750.775 s, no assertion failures, plus the same two known setup errors
    in LiveIntakeTests/PairedIntakeTests (ERR-0036), so not a clean
    full-suite pass.
- Tenant note 2026-11-03 15:55 UTC (operator order; SAFE_STOP, not a defect):
  - OBSERVED (owner screenshot, run `08584078861048257605002712164CU29`):
    the Facelift Preflight (Preflight only = Yes; version v1.1.10 per the
    owner's steps, not shown in the screenshot) stopped at
    `Require_Verified_Workspace_Ownership` with `Workspace_Ownership_Unverified`.
    Owner-reported: Restore v1.1.10 had not been run yet.
  - Cause: Confirmed as run order. The November 2 v1.1.8 Apply wrote all 26
    pages without a Description marker, so no page matches its original ERP
    canvas until Restore puts the backup back. The Preflight correctly
    refuses those pages.
  - DERIVED (simulator, archived v1.1.8 ZIP then v1.1.10): the same stop
    before Restore, 112 requests, all GET (no writes); after Restore,
    "READ-ONLY PREFLIGHT PASSED. Pages: 26".
  - Correction: the assistant had said a Preflight before Restore would
    stop at `Another_Portal_Run_Owns_Lock`. Wrong: page ownership is checked
    first; the lock check runs only after all 26 pages pass.
  - Do not repeat: running the Facelift (even Preflight) before Restore
    reports RESTORED. A Preflight stop here says nothing about v1.1.10.
- Evidence still needed:
  - `Failure_Recovery_Details`.
  - Whether any page other than Overview failed. `Failure_Recovery_Details`
    has no per-page list, so this must come from the failed run's
    `Migrate_Workspaces` loop: every failed iteration shows its own PORTAL
    STOP with the page name. The loop runs all 26 pages, even after one
    fails.
  - The backup Overview's version.
  - `Read_Site_Presentation` (the live types of the header fields).
  - Which Restore version is imported, and whether it is on.
- Open risk found 2026-11-03 14:40 UTC (INFERRED; check before the v1.1.9
  Apply):
  - Four pages write a plain apostrophe in their text ("This page inherits
    the site's access"): ERP-Financial-Transactions, ERP-Employee-Directory,
    ERP-Employee-Expenses and ERP-Time-Off. No other construct on the 26
    pages is missing from the observed Overview readback (DERIVED,
    compared against the v1.1.9 ZIP).
  - None of the 57 saved live page readbacks (three owner pastes and the
    October 20 and 28 inventories) has an apostrophe in page text, so how
    SharePoint stores one is unknown. SharePoint already turns text
    colons into `&#58;`. If it turns `'` into `&#39;`, those pages fail the
    same check: the comparison maps `&#39;` to `&#x27;`, not to `'`, and
    no simulator re-spells apostrophes.
  - Decision rule: if those four iterations passed on November 2, they pass
    in v1.1.9, because v1.1.9's comparison is v1.1.8's plus one more
    replacement applied to both sides (DERIVED). If any of them failed, do
    not run the v1.1.9 Apply; a fix version must first treat `'`, `&#39;`
    and `&#x27;` as one spelling (the whole class) and the simulator must
    re-spell it. The same goes for any other page that failed on November
    2: v1.1.9 only adds the trailing-`;` rule, and Overview is the only page
    with such a style, so another failed page would most likely fail again
    (INFERRED). Run the v1.1.9 Apply only if Overview was the only failed
    page. Restore v1.1.9 is not affected: it accepts a page within
    two versions of the backup even if SharePoint re-spelled it, and its
    page checks stop before any write.
- Open risk resolved locally 2026-11-03 15:05 UTC in v1.1.10 (DERIVED and
  LOCAL; how SharePoint stores an apostrophe is still not OBSERVED):
  - The four pages now say "This page inherits access from the site; it
    does not enforce separate restrictions." No packaged page text has an
    apostrophe. Every character in it appears in a saved live readback
    (OBSERVED in the 2026-10-20/28 inventories and the 2026-11-02 Overview
    readback: letters, digits, space, `,` `-` `.` `/` `;` `|`, plus `:`
    stored as `&#58;`, `&amp;` and `&gt;`).
  - Every normalized canvas comparison in Facelift and Restore now maps
    `&#39;`, `&#x27;` and `&apos;` to `'` on both sides (the whole class).
    v1.1.9 mapped `&#39;` to `&#x27;` and left `'` alone. The new pairs sit
    before the colour pair, so the Restore hardening still finds each
    chain, and the `;"` rule stays last.
  - Why both: a library title is written into page text at run time (the
    library directory on Overview, Documents and Readiness). The live
    library titles have no apostrophe (inventories 2026-10-20/28), but a
    library can be renamed.
  - The simulator can now re-spell `'` in each of the four ways
    (`publish_respells_apostrophes`).
  - Decision rule now: Restore v1.1.10 and then the v1.1.10 Apply recover
    whether or not the four privacy pages stopped on November 2. Before the
    Apply, still check the November 2 `Migrate_Workspaces` loop (go
    through its iterations; a failed one is marked red and its PORTAL STOP
    names the page). If a page other than Overview and those four
    stopped, send its PORTAL STOP and do not run the Apply: no known cause
    explains it, so it would most likely stop again (INFERRED).
  - Owner steps (replace the v1.1.9 steps above):
    1. Import Restore v1.1.10 as **Update** to the existing Restore flow and
       turn it on.
    2. Run it with
       `/sites/HoustonOperationsERP/SiteAssets/ERP-Facelift-08584079600920279319170262862CU20`.
    3. After it reports RESTORED, update the Facelift flow to v1.1.10.
    4. Run Preflight, then Apply.
    Never rerun v1.1.8 or v1.1.9, and never clear the lock by hand.
- Close (mark Resolved) when all of these are true; add a dated note with
  the run IDs. (2026-11-03 15:05 UTC: versions moved from v1.1.9 to
  v1.1.10, because v1.1.9 was archived before any tenant run; criterion 2
  now names the pages v1.1.10 covers.)
  1. Restore v1.1.10 run with the v1.1.8 backup succeeds:
     `restore-complete-<run>.json` says RESTORED, or RESTORED_WITH_WARNINGS
     for Description only, and the run releases `PortalRunLock`.
  2. The November 2 run's loop shows that only Overview and/or the four
     privacy pages failed, or a fix version covers every other failed page.
  3. Facelift v1.1.10 Preflight passes, then the Apply run succeeds: no
     PORTAL STOP on any of the 26 pages, `activation-observed.json` says
     HOMEPAGE_VERIFIED, or HOMEPAGE_VERIFIED_WITH_WARNINGS with only
     Description or site-logo warnings (the only warnings v1.1.10 can
     raise), the audit row `facelift-complete|1.1.10` says COMPLETE, and
     the lock is released.
  Visual and access acceptance is a separate go-live item in
  `packages/checklist.md`; it does not hold this entry open.
- Tenant progress 2026-11-03 18:31 UTC (OWNER-REPORTED screenshots, about
  17:18 UTC):
  - Restore run `08584078856599843521618504180CU26` Succeeded at 9:59 AM
    local; Restore_Presentation took 2m56s; the failure path was skipped.
  - Facelift run `08584078852619131962696092516CU25` Succeeded at 10:03 AM;
    Apply_Or_Preflight took 8s, so this is most likely the Preflight
    (INFERRED from the duration). The owner checked that no run lock was
    held, then ran the Apply. The Apply run ID and its status were not
    shown.
  - The live site (11:00–11:04 AM) shows the facelift: ERP-Overview is the
    homepage, published 11/3/26, and the "ERP Workspaces" menu exists with
    its 6 children.
  - DERIVED: the menu is created only after `Migrate_Workspaces` and
    `Style_Library_Views`, so every page passed its readback in the Apply.
    Criteria 1 and 2 are met in substance (Restore succeeded and the later
    Preflight found the lock free). Criterion 3 still needs the Apply run's
    status, `activation-observed.json` and the
    `facelift-complete|1.1.10` audit row.
  - The live site has new visual and content defects; they are logged
    separately (ERR-0058 to ERR-0061) and do not hold this entry open.

### ERR-0057 — Error-code scanner missed readable stops whose message names the page
- Logged: 2026-11-03 14:40 UTC (first noted inside ERR-0056 at 14:01 UTC;
  split out because the cause is different) · Status: Fixed locally
- Component / package: Diagnostic Engine Release 0, `tools/diag/flowpkg.py`
  (`extract_stops`) and `tools/diag/registry/error_codes.json`.
- Stage: Diagnostic export (a false negative in our own tool).
- Evidence: OBSERVED — `Migrated_Canvas_Mismatch` fired live on 2026-11-02
  (ERR-0056) but was not in the registry, so the stop had no recorded
  meaning or operator action when it was needed.
- Symptom: four readable stops were missing from the registry:
  - `ERP_Site_Facelift`: `Migrated_Canvas_Mismatch` and
    `Keep_Workspace_Description_Page_State_Failed`.
  - `ERP_Site_Facelift_Restore`: `Restore_Page_Readback_Failed` and
    `Restore_Page_Description_Page_State_Failed`.
- Cause: Confirmed. `extract_stops` registered a readable stop only when its
  `<Name>_Details` Compose held fixed text. Stops inside a page loop build
  their message with `concat()` so it names the page, and the scanner
  skipped them. Rule 31's README check uses this scanner, so it could not
  see them either.
- Do not repeat: trusting the scanner to be complete without a test for each
  way a builder writes a stop (fixed text, `concat()` with the item name,
  Terminate `runError`, `int()` literal). A builder change that adds a new
  stop pattern needs a scanner test in the same change.
- Fix / next step: `extract_stops` now also registers a
  `json(outputs('<Name>_Details'))` stop when the `_Details` expression
  contains a known stop prefix (`PORTAL STOP:`, `INVENTORY STOP:`,
  `ERP PDF STOP:`, `PAIRED INTAKE:`). The message is recorded as null
  because it is built at run time. Registry refreshed (265 → 269 codes), with a
  meaning and operator action for `Migrated_Canvas_Mismatch` and
  `Restore_Page_Readback_Failed`.
  - Checked 2026-11-03 14:45 UTC (LOCAL): `error-codes` over
    `packages/releases/*.zip` rewrites the registry byte-for-byte, so it is
    current; `analyze` on the November 2 MANUAL package
    (`diagnostics/inbox/20261102-facelift-apply`) now quotes the registry
    meaning for `Migrated_Canvas_Mismatch`.
  - Close (mark Resolved) when the owner confirms that Facelift v1.1.10 and
    Restore v1.1.10 are the imported versions. (2026-11-03 15:05 UTC: was
    v1.1.9, superseded the same day. The registry was rebuilt from the
    v1.1.10 ZIPs: still 269 codes, and the v1.1.9 and v1.1.10 ZIPs have the
    same 33 Facelift and 31 Restore stop codes and messages.) No tenant
    change is involved.
- Regression: `tests/test_diag_tools.py`:
  `test_readable_stop_with_per_item_message_is_extracted`. It also checks
  that a `json()` over other built text, with no stop prefix, is not
  registered as a stop.

### ERR-0058 — Facelift Quick Links show icons with no names or links on the live site
- Logged: 2026-11-03 18:31 UTC · Status: Open
- Component / package: FACELIFT, Site Facelift v1.1.10
  (`tools/build_erp_facelift_flow.py`, `quick_links_control`); the same
  markup has been in every version since Quick Links were added (v1.1.7).
- Stage: Tenant run (after a successful Apply)
- Evidence: OWNER-REPORTED screenshots 2026-11-03 (11:00–11:04 AM local).
  OBSERVED in the 2026-10-28 inventory
  (`ERP-Inventory-20261028T154303Z-…CU09.zip`, Site Pages item "Home"):
  a Quick Links web part saved by SharePoint itself.
- Symptom:
  - Command Center: none of the tile buttons opens anything (owner names
    Portfolio coverage, Project risks, Operations reports, Projects,
    Requisitions & demand, Engineering).
  - Procurement and Document Control: the "Related workspaces" column shows
    only icons (home, folder, inbox, document, plug), with no text and no
    link.
  - Whether the Command Center tiles show their names is not confirmed
    (asked 2026-11-03).
  - 2026-11-03 18:45 UTC, OWNER-REPORTED (form): the tile names showed only
    after the owner typed them in by hand in the page editor. So the names
    were missing live, as well as the links.
- Cause: Suspected (strong):
  - Our markup puts each tile's name and URL only in the
    `serverProcessedContent` JSON inside `data-sp-webpartdata`. Its
    `data-sp-htmlproperties` block holds just the heading (`title`).
  - SharePoint's own saved Quick Links (the stock Home page) repeats every
    value there as well: one
    `<div data-sp-prop-name="items[N].title" data-sp-searchableplaintext="true">`
    per name and one `<a data-sp-prop-name="items[N].sourceItem.url" href="…">`
    per link.
  - The icons come from `properties.items[].fabricReactIcon`, which we do
    write, so they show. Names and links show nowhere. This fits SharePoint
    rebuilding names and links from the HTML properties block (INFERRED;
    not proven by a Microsoft source).
  - The Apply readback could not catch it: it checks that SharePoint kept
    what we wrote, and it did.
  - The native preview could not catch it either:
    `tools/build_erp_facelift_preview.py` reads names and links from the
    JSON, not from the HTML properties block.
- Do not repeat: writing a web part from its JSON alone, without a saved
  tenant readback of the same web-part type made by SharePoint; and a
  preview that reads a source SharePoint may not render from.
- Fix / next step (assistant, next Facelift version):
  - Write every `searchablePlainTexts` value as a `data-sp-prop-name` div
    and every `links` value as a `data-sp-prop-name` anchor, in SharePoint's
    order, as in the saved stock Home page.
  - Make the preview read names and links only from the HTML properties
    block, so a missing one shows as a blank tile.
  - The readback comparison and simulator must cover the new anchors (for
    example `:` in an `href` stored as `&#58;`, as seen in the stock page).
  - Best proof before the Apply: an owner-saved page with a Quick Links web
    part made in the SharePoint editor, exported read-only (also needed for
    the template question, ERR-0061). 2026-11-03 18:45 UTC: the owner's
    hand-edited tiles are such a sample; a Site Inventory PAGES export will
    capture them (ERR-0062).
  - 2026-11-03 18:45 UTC, owner decision: no v1.1.11 fix-only version; fix
    this in the template-style redesign (next Facelift version).
- Regression: none yet.

### ERR-0059 — "ERP Workspaces" menu lands in the top-bar "…" overflow
- Logged: 2026-11-03 18:31 UTC · Status: Open
- Component / package: FACELIFT, Site Facelift v1.1.10 (`Create_Workspaces_Menu`)
- Stage: Tenant run (after a successful Apply)
- Evidence: OWNER-REPORTED screenshot 2026-11-03. Top bar: Home,
  Conversations, Documents, Notebook, Pages, ERP Projects, ERP Requisitions,
  ERP Material Demand Lines, ERP Source Documents, ERP Staging, ERP Reports,
  ERP PO Lines, Houston ERP Portal, then ERP Workspaces, Site contents and
  Recycle bin. "ERP Workspaces" is reachable only through "…".
- Symptom: getting to the workspaces is hard; the owner calls it convoluted.
- Cause: Confirmed in code. `Create_Workspaces_Menu` POSTs a new node to
  `_api/web/Navigation/QuickLaunch`, which adds it after the existing nodes,
  and the facelift also turns on `HorizontalQuickLaunch`. With 13 nodes
  before it, the menu falls past the bar's width. The preview drew the menu
  apart from the existing links, so it never showed the order or the
  overflow.
- Do not repeat: adding a navigation node without planning its position
  against the live node list and the bar width; a preview that does not
  draw the real node order.
- Fix / next step: owner decision on the layout (menu first, the six
  workspaces as top-level links, or the left-hand menu). Moving a node
  needs a verified REST method or an owner drag in "Edit" navigation;
  neither is proven yet. Restore finds the menu by title and ID, not by
  position (OBSERVED in `build_erp_facelift_restore.py`), so a move does
  not by itself block Restore (to be confirmed in the simulator).
  - 2026-11-03 18:45 UTC, owner decision: the six workspaces become their
    own top-level links at the front of the bar, and the eight old list
    links (ERP Projects, ERP Requisitions, ERP Material Demand Lines, ERP
    Source Documents, ERP Staging, ERP Reports, ERP PO Lines, Houston ERP
    Portal) are removed from it. Restore must put those eight back. Build
    from the post-template navigation in the PAGES export (ERR-0062).
- Regression: none yet.

### ERR-0060 — Command Center "Portfolio monitor" is empty: no snapshot was ever published
- Logged: 2026-11-03 18:31 UTC · Status: Open (owner decision)
- Component / package: PORTAL, Portal Refresh v1.0.2 (not the facelift)
- Stage: Tenant run
- Evidence: OWNER-REPORTED screenshot 2026-11-03: ERP Portal Metrics, view
  "ERP Portal - Dashboard", "No items to show", with an "UNPUBLISHED" chip
  in the filter bar.
- Symptom: the Command Center shows no portal metrics.
- Cause: Confirmed in code. Portal Deploy creates the Dashboard view with
  the filter `SnapshotKey = UNPUBLISHED` (`build_erp_portal.py`,
  `view_contracts`). Only a Portal Refresh run changes it, by publishing a
  snapshot (`Publish_Snapshot`). Refresh is Stopped (ERR-0014), and Portal
  Control's snapshot fields were empty on 10/27 (ERR-0010), so no snapshot
  has been published. The facelift only shows this view.
- Do not repeat: shipping a home page whose main panel depends on a flow
  that is stopped, without saying so on the page or in the go-live steps.
- Fix / next step: owner decision. Turning Refresh on and running it fills
  the panel, but two v1.0.2 metric texts are out of date (checklist
  section 9, option A). Before that run, check in the simulator that
  Refresh and the facelift do not collide (shared lock, the Dashboard view).
  - 2026-11-03 18:45 UTC, owner decision: keep waiting (option A). The
    panel stays empty until Portal v1.0.3 and a Refresh run; the redesign
    must say so on the page.
- Regression: none yet.

### ERR-0061 — Facelift workspace content does not match what users need (Projects, Receiving)
- Logged: 2026-11-03 18:31 UTC · Status: Open (owner decision)
- Component / package: FACELIFT v1.1.10 page contract, which reuses the
  Portal v1.0.x list/view bindings (`build_erp_portal.py`, `pages()` and
  `view_contracts()`).
- Stage: Tenant run (owner review after a successful Apply)
- Evidence: OWNER-REPORTED screenshots 2026-11-03. OBSERVED in the
  2026-10-28 inventory: all 34 ERP Projects rows have `SourceProjectURL`
  set to the project's folder in Systems Integration Projects.
- Symptom:
  - Projects shows Title, Project Number, Project Status and Last Source
    Sync. The owner wants the link to the project folder.
  - Receiving & Logistics looks like a copy of Procurement.
- Cause: Confirmed in code. "ERP Portal - Projects" lists only
  `ProjectNumber`, `ProjectStatus` and `LastSourceSync`, not
  `SourceProjectURL`. Receiving is bound to the same list as Procurement (ERP
  PO Lines), only filtered to open material lines with fewer columns; its
  second panel (ERP Receipts) has no importer. The facelift restyled
  these pages without a content review with the owner.
- Do not repeat: restyling a page without confirming with the owner what
  each workspace must show.
- Fix / next step: owner decides the Projects columns and what Receiving &
  Logistics shows. Note: the folder link's text is the full URL (the
  Description equals the URL), so a short "Open folder" label needs column
  formatting, which is a field change that Restore must also undo. The
  owner is also weighing a layout based on Microsoft's "Project
  management" site template; build it only from a real page exported from
  a test site, never by applying the template to HOU ERP.
  - 2026-11-03 18:45 UTC, owner decisions: Projects shows Project number,
    name (Title), the folder link labelled "Open folder" (column
    formatting on `SourceProjectURL`; Restore must undo it) and Project
    status. Receiving & Logistics shows expected deliveries (open PO lines
    by due date), ERP Receipts and ERP Shipments. The owner reports the
    template was already applied to HOU ERP (ERR-0062).
- Regression: none yet.

### ERR-0062 — Microsoft "Project management" site template applied to HOU ERP after the facelift
- Logged: 2026-11-03 18:45 UTC · Status: Investigating
- Component / package: HOU ERP site state; affects FACELIFT v1.1.10 and its
  Restore, and the next Facelift version.
- Stage: Tenant change by the owner (not a package run)
- Evidence: OWNER-REPORTED (form, 2026-11-03 18:45 UTC): the template was
  applied to Houston Operations ERP itself. Screenshot: an orange-themed
  "Houston Operations ERP" page with "Progress tracker", "Documents [Sample
  content]", a countdown, "Milestones" and "ERP Command Center". The owner
  also typed in the Quick Links tile names by hand (ERR-0058).
- Symptom: not a failure yet. The live site no longer matches what the
  v1.1.10 Apply wrote, or its backup.
- Cause: Confirmed (owner action). Microsoft's support page "Apply and
  customize SharePoint site templates" (fetched 2026-11-03) says applying a
  template to an existing site creates a new default home page and other
  new content, keeps existing pages, libraries and lists in Site contents,
  uses the template's theme, and has no automatic undo.
- Risks (INFERRED until the export is read):
  - The homepage, theme and navigation may now differ from both the
    facelift and its backup, so Restore and the next Facelift Preflight
    may stop safely, or Restore may undo only part of the site.
  - Facelift Restore cannot remove template pages, lists or sample content.
  - The hand-edited pages have newer versions than the Apply wrote.
- Do not repeat: applying a site template or other bulk site change to HOU
  ERP without a read-only Site Inventory before and after, and without
  checking what Restore can undo. Try templates on a separate test site.
- Fix / next step:
  1. Owner: run nothing in Restore or the Facelift (Preflight included)
     until the export is reviewed. Do not delete template content yet.
  2. Owner: run ERP Site Inventory v1.1.0 with Mode = `PAGES` (list titles
     blank). It only reads the site and writes JSON files to a new
     `ERP Staging/ERP-Inventory-…` folder. Send that folder as a ZIP.
     PAGES mode itself is not yet proven in the tenant (SCHEMA and RECORDS
     were, on 2026-10-28).
  3. Assistant: list exactly what the template changed (homepage, theme,
     navigation, new lists and pages); decide with the owner what to keep;
     build the template-style redesign from the saved web parts; and give
     Restore a plan for the new state.
- Regression: none yet.
- 2026-11-03 19:30 UTC — what the template changed, from the partial PAGES
  export (ERR-0063). OBSERVED in run `08584078739303334828266193270CU15`, compared with the
  10/28 SCHEMA export (`ERP-Inventory-20261028T152517Z-…CU02`):
  - Homepage: now `SitePages/ProjectHome.aspx`. It was `CollabHome.aspx` on
    10/28, and the v1.1.10 Apply sets `ERP-Overview.aspx`. The template replaced
    the facelift's home page.
  - Theme: "Gray-80% with White and Teal" (10/28: "White with Gray-80% and
    Dark Blue"). Neither the Facelift nor its Restore sets a theme, so this
    came from the template or a later hand change. The Theme Gallery last
    changed at 18:20:05 UTC.
  - Template content was created between 17:13:04 and 17:13:26 UTC: the lists Events,
    Issue tracker list and Progress tracker list (0 items each); Site Assets
    went from 9 to 29 items, Web Template Extensions from 94 to 143, and Site
    Pages from 28 to 31 items (last changed 17:17:44 UTC).
  - Navigation (QuickLaunch, horizontal; top navigation empty on both dates):
    added the facelift's ERP Workspaces (2054, six children) and the
    template's Calendar (2061), "Project tracker list" (2062, URL `Progress
    tracker list`), Issue tracker list (2063) and Documents (2064). Gone since
    10/28: Documents (2003), Pages (2005) and Site contents (1034). The
    Facelift never deletes nodes and Restore deletes only its own menu, so
    these went with the template or by hand. The seven old ERP list links,
    ERP Staging (2019) among them, are still there, only pushed into the "…"
    overflow. That is why the owner had to search for ERP Staging.
  - Restore impact (DERIVED, simulated with the v1.1.10 Restore definition):
    Restore's first site check (`Require_Unedited_Restore_Chrome`) needs the
    homepage to be the backup's or `ERP-Overview.aspx`. With
    `SitePages/ProjectHome.aspx` it stops with "PORTAL STOP: Site settings
    changed since deployment; owner reconciliation required." after 5 reads
    and 0 writes. This is the existing "home" case of
    `test_restore_preserves_later_human_edits_and_navigation_additions`. So a
    Restore run is safe but undoes nothing until the homepage is decided.
    Header layout and emphasis are not in an inventory, so they are still unknown.
  - ERP Projects now has 43 rows (34 on 10/28; last changed 19:10:41 UTC by
    the intake). The ERR-0061 Projects folder link must not assume 34.
  - Still unknown: the three new pages and their web parts. The export
    stopped before the Site Pages records (ERR-0063).

### ERR-0063 — Site Inventory v1.1.0 PAGES export incomplete: no COMPLETE.json, stopped before Site Pages
- Logged: 2026-11-03 19:30 UTC · Status: Investigating
- Component / package: INVENTORY ERP Site Inventory v1.1.0 (release ZIP
  unchanged, SHA-256 `861ae15f…8021`)
- Stage: Tenant run (owner) / Diagnostic export
- Evidence: OBSERVED — folder
  `ERP-Inventory-20261103T190915Z-08584078739303334828266193270CU15`,
  downloaded as a ZIP (SHA-256 `15b2650d…6a68`, 83 files, in
  `diagnostics/inbox/`). START.json shows version 1.1.0, mode `PAGES`, started
  19:09:16 UTC. Present:
  - site, theme, root folder and navigation files, and the 58-list catalog;
  - schema for the first 16 lists in catalog order (`appdata` through ERP
    Intake Log), each with its fields, views, content types and every view's
    fields.

  Missing: everything from list 17 (ERP Invoices) onward, the Site Pages
  records and `COMPLETE.json`. OWNER-REPORTED: he found ERP Staging through
  site search and downloaded the folder at about 19:24 UTC.
- Symptom: a partial export. 83 saves is about 170 counted requests, far
  under the 1,000 budget, so this was not a budget stop.
- Cause: Suspected, one of two:
  - (a) The run was still running when the folder was downloaded, about 15
    minutes in. The 10/28 SCHEMA run took 16.7 minutes for 55 lists (283
    files, 566 requests); this one had saved 83 files in about the same time,
    so it was about three times slower.
  - (b) The run failed on its first ERP Invoices read.

  The folder alone cannot tell these apart; the run status is needed.
- Do not repeat: downloading or accepting an inventory folder before the run
  shows Succeeded and the folder holds `COMPLETE.json`. The installer text
  already says this.
- Fix / next step: Owner: open My flows → ERP Site Inventory → run
  `08584078739303334828266193270CU15`. Then, depending on its status:
  - Running: wait for it to finish.
  - Succeeded: download the same folder again. It should now hold
    `COMPLETE.json` and the Site Pages records.
  - Failed: send the failed action's name and its error.

  Do not start another run meanwhile; the trigger allows one run at a time,
  so a new run only queues.
- Regression: none yet (no package change).

## Offline current-release audit — 2026-11-02 13:45 UTC

Scope: existing release ZIPs and saved 10/27–10/28 evidence, plus the owner's
new run screenshots. No tenant actions, package rebuilds, installer updates
or source-code fixes were performed. Outputs are local/git-ignored under
`diagnostics/audit-20261102/`.

- **ZIP/identity checks (OBSERVED):** 30 top-level ZIPs, 58 flow occurrences
  including nested bundles. ZIP integrity and manifest resource/dependency
  checks passed. All 14 tested Update donors (Dispatch and 13 intakes)
  preserve their saved definition identities, API maps and connections.
  Maximum expression length 7,274; maximum action depth 8; no case-duplicate
  action names or unsupported Parse JSON pattern keys found. No source-site
  write found in inspected literal connector targets; the Tracker copy reads
  the source and writes to ERP Staging, not back to the source site.
- **Manifests:** generated for 29 flow-containing archives; Mockup Review
  correctly skipped as a non-flow ZIP. Stop-code scan finds 188 package
  codes, all present in the 260-code registry.
- **Schema audit:** latest SCHEMA inventory against baseline 20261028 gives
  WARN, not FAIL: zero missing-field errors; five Site Pages.Description
  read-only write warnings in Portal Deploy/Facelift/Restore (ERR-0024).
  The inventory and baseline are the same capture, so this is not evidence
  of today's live schema or a comparison with a newer tenant capture.
- **Pipeline:** 28 selected packages / 45 flows / 61 list targets / 568
  handoffs; 1,233 of 1,475 data operations resolved to a list. One
  READONLY_FIELD_WRITE warning (Description), nine CONSUMED_NOT_PRODUCED and
  31 SHARED_FIELD_WRITERS information findings. Dynamic writes/Office Scripts
  are not fully visible to the extractor; information findings alone do not
  prove a missing processor or a broken handoff.
- **Residual package risks:** five zero-argument createArray fallbacks
  (ERR-0048) and 19 blank SetVariable occurrences including one repeated
  bundled copy (ERR-0022). Neither was silently fixed or described as a new
  confirmed tenant failure. The handoffs v1.2.0 bundle still contains older
  Intake v1.2.0 and Dispatch v1.2.0; do not import that bundle wholesale over
  the standalone Intake v1.2.1 / Dispatch v1.2.2 releases.
- **Saved records rechecked:** Processing Queue 2,352 rows, 1,863 PENDING
  representing 958 files; PDF Queue 580 (526 Queued, 50 WorkerFailed,
  4 Rejected), last non-Queued modification 10/24 22:24:41 UTC. Four Demand
  Lines and four Requisitions still reference missing Project IDs 3/4 in
  the 10/28 snapshot (ERR-0002). Reconciliation has 13 rows, only three
  nonzero cursors, all RunOwner values blank in that capture (ERR-0047).
  These are snapshot facts, not present-day live counts.
- **Saved health reports:** reviewed the existing Health/Flow Inventory
  summaries. Raw START/COMPLETE inputs for those two reports were not located;
  no new Health report replay is claimed. The current schema audit no longer
  reports the three old lookup-name false positives (ERR-0001); old reports
  remain historical evidence, not newly generated findings.
- **Tests:** complete-input isolated full suite: 426 tests in 602.098 s,
  one assertion failure (ERR-0035) and two Windows Forms setup errors
  (ERR-0036), matching the pre-archive failure set. Archive-path and bundle
  mapping fixes already in the workspace are covered by this run. The first
  isolated attempt omitted office-scripts and produced 423 tests / two
  failures / 16 errors; supplying that existing folder removed the audit-copy
  errors. Do not treat that incomplete-input run as release breakage.
- **Evidence preservation:** SHA-256 comparison of 78 original ZIP/installer
  files found no changes. Tests ran in a separate disposable copy because
  several existing tests regenerate packages/installers.
- **Deployment decision:** not a clean global release gate. Dispatch v1.2.2
  passes source/ZIP parity and the specific initializer check, but live
  acceptance remains pending. Earlier no-write advice is corrected in
  ERR-0049. New owner evidence adds ERR-0050/0051 and updates ERR-0032/0048;
  source/runtime versions must be reconciled before speculative code changes.
