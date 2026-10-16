# Nessco ERP Hub

## Purpose

Build a controlled, SharePoint- and Microsoft 365-based ERP hub for Nessco
project information and operations. The design uses SharePoint and Power
Automate because local software, middleware, connectors, and workstation
changes may be restricted by the IT provider.

This README is the working architecture and scope document. It records known
design intent and evidence, not unverified configuration. Do not build a flow,
invent a schema, or claim a system is operational when required access,
business rules, source data, or live validation are missing. Pause that work
and identify what must be supplied or verified.

## Design principles

- **Evidence before automation.** Only add or modify flows using confirmed
  requirements, permissions, source data, and schemas. If access or facts
  needed to build safely are unavailable, pause; do not guess.
- **Keep boundaries clear.** Intake and maintenance are separate from
  production processing. Flows should have a defined owner, source of truth,
  target, and failure path.
- **Treat source systems as read-only — absolute rule.** Project sites
  (Systems Integration Projects, SIA Bids, and any other project library) are
  live working areas. No flow, script, or process may create, modify, rename,
  move, delete, check out, re-tag, or restructure anything in them, including
  library columns and metadata. Only ERP-owned data in Houston Operations ERP
  may be created, changed, or deleted. See "Source protection guarantees".
- **Do not guess SharePoint internal names.** Verify list GUIDs, field internal
  names, types, required settings, choices, and uniqueness in the live site
  before building or importing.
- **Prefer idempotent, auditable writes.** Use stable identities, duplicate
  handling, explicit field validation, and traceable failure states.
- **Protect production data.** Houston Operations production writes require a
  separately approved and tested design; they are not enabled by Flow 1.
- **Keep scope honest.** A successful template build or static regression
  audit is not proof of successful runtime behavior.

## Sites and responsibility boundaries

| Surface | Intended responsibility | Current boundary |
|---|---|---|
| **Houston Operations ERP (HOU ERP)** | Maintenance/control layer: staging, mappings, project and source-document indexes, intake logging, exceptions, and reconciliation support. | This is the target for the currently described Flow 1 maintenance writes. |
| **Houston Operations (HOU OPS)** | Production ERP and operational system of record. | Flow 1 must not write to this site. Any future production writer needs its own approved scope and validation. |
| **Upstream source sites** | Existing project and operational documents. | Read-only to these automations. |
| **Dubai and UK/Aberdeen email sources** | Future ticket intake, if authorized and technically accessible. | Mailbox ownership, permissions, retention, and routing remain to be confirmed. |

The user's access to HOU ERP does not imply access to HOU OPS, employee data,
financial systems, or regional mailboxes. Confirm permissions for every
proposed source and destination before implementation.

## Target architecture

```text
Confirmed source systems
        |
        +-- Flow 1: live file intake (fast path)
        +-- Flow 2: reconciliation / inventory / backfill (required for completeness)
        |
        v
HOU ERP maintenance and control layer
        |
        +-- Projects, source documents, intake log, and approved operational indexes
        +-- Review, mapping, reconciliation, and audit states
        |
        v
Future family-specific processing (Flow 3, only when requirements and data are available)
        |
        v
HOU OPS production system
```

Intake may identify, classify, log, index, or flag a document for review even
if no production processor exists for its family. Do not make maintenance
ingestion depend on a future production processor.

## Flow 1 — SI Projects live intake

### Intended scope

- Source: Systems Integration Projects, `600000 Projects` library/tree.
- Trigger: SharePoint file created or modified (properties only).
- Trigger concurrency: one run at a time, to reduce find/create races.
- Destination for maintenance: HOU ERP.
- Source files remain read-only.

### Intended behavior

1. Capture file identity and context, including library item ID, filename,
   path, version/modified information, and navigable source URLs.
2. Ignore folders and known temporary/system noise.
3. Build a stable source-record key from the source library item ID, and a
   distinct event key from the record key plus version/modified information.
4. Derive project identity from the project folder first; use the filename
   only as a fallback. Do not casually overwrite manager-entered project
   names.
5. Classify from verified filename/path rules. Unknown families are valid
   maintenance records and should be routed for mapping, not fabricated into
   a known family.
6. Persist the event and source-document maintenance state with duplicate,
   retry, collision, and error handling.
7. Create/update a requisition index row only when the requisition identity
   is conservative and unambiguous. Do not parse requisition lines into
   material demand in this flow.
8. Keep document attention/review state separate from processing disposition.
   For example, successful intake can still have a `NEEDS_PROCESSOR_BUILD`
   disposition.

### HOU ERP lists currently in the Flow 1 design

The v1.0.7A builder references these lists:

- **ERP Projects** — find/create/update by project number; preserve existing
  manager-entered project names; persist source-project URL and sync time.
- **ERP Requisitions** — optional skeleton/index records when the PR identity
  and project relationship are unambiguous.
- **ERP Source Documents** — generic source-document registry, review state,
  classification, source URLs, and source identity. The business concept
  `SourceRecordKey` maps to internal field `Title` (display name Source Record
  Key), which must enforce unique values; the file name is not stored in Title.
- **ERP Intake Log** — event/replay tracking. The business concept
  `SourceEventKey` maps to internal field `Title` in the schema documented
  for this build.

Prior project notes provide GUIDs and some field names, but these are not a
substitute for checking the live SharePoint schema at deployment time. The
builder's operator attestations are confirmations by the operator, not
automatic live schema discovery.

### Safety and idempotency

- No HOU OPS production writes.
- No Material Demand reads/writes in Flow 1.
- No delete actions.
- No source-file mutations.
- Maintenance writes must be validated for SharePoint field-level errors.
- Stable keys and required unique constraints must be checked against the live
  lists; a builder assertion alone does not prove that SharePoint enforces
  uniqueness.
- Exact replays must not overwrite the original event outcome.
- Retry count means retries after the initial attempt; retries are bounded.
- Active, non-stale `PROCESSING` events must not be stolen. Stale recovery
  must use an actual time threshold.

### Current implementation and verification status

The available builder is labeled **ERP Intake - SI Projects v1.0.7A**. It
includes schema preflight, flow-generation checks, date formatting, and
staged package output. These are builder-level controls.

The reported Power Automate run reached SharePoint but failed validation on
date fields formatted with seconds. The builder was then changed to emit
minute-precision local date/time strings. A subsequent request exposed a
different blocker: a 287-character source URL was rejected by a Hyperlink
column, with SharePoint's "Invalid URL value" error wrapped as connector
`502 BadGateway`. The user verified that a short, GUID-based `Doc.aspx` link
opens the same document. The builder now preserves short source links and
uses this route for overlength links containing a validated document GUID.
The current builder also validates the trigger's SharePoint file `UniqueId`
and uses it when a long sharing link does not expose a parseable GUID.
Live runs showed long path-style links with no GUID at all, so those now
fall back to a short library item link (`.../600000%20Projects/Forms/DispForm.aspx?ID=<item ID>`);
this link shape still needs to be opened and confirmed. Links are never
truncated. This changes navigation only, not source-record or event identity.
The latest builder change addresses the reported `Source_Link` failure where
the explicit unsupported-link guard surfaced as an `int()` conversion error;
the rebuilt package still needs a controlled persistence test. Flow 1's
runtime status remains **pending confirmation**. Do not interpret a completed
build or green static audit as runtime success.

Before broad live use:

1. Confirm the current HOU ERP list schemas and required unique constraints.
2. Rebuild and import the latest script version.
3. Test on a controlled known document (the project notes identify a
   Kaskida PR, project 625003, as a candidate).
4. Confirm the expected Intake Log, Source Documents, and applicable Project
   or Requisition records in SharePoint.
5. Inspect failures and verify no writes occurred outside the intended HOU
   ERP lists.

## Flow 2 — reconciliation and inventory

Flow 2 is a required part of the target architecture, not implemented by the
Flow 1 builder. It is intended to provide completeness through manual or
scheduled inventory, historical backfill, missed-change detection, repair,
and audit.

### File separation rule

Each flow has its own builder file. They are separately owned, separately
versioned, and separately deployed.

| Flow | Builder file |
|---|---|
| Flow 1 — live intake | [`LIve intake flow`](./LIve%20intake%20flow) |
| Flow 2 — reconciliation | [`Reconciliation flow`](./Reconciliation%20flow) |

Do not add Flow 2 logic to the Flow 1 builder, and do not add live-intake
logic to the Flow 2 builder. Shared contracts are duplicated deliberately and
guarded by self-checks in each file, so a change to one flow cannot silently
alter the other. If a shared contract changes, update both files and re-verify
both.

Flow 2 uses staged deployment. R8 `DISCOVERY` is the proven read-only baseline.
R14 (v0.3.1) is the current SI Projects resumable backfill increment. It reads up to
50 files after a durable ID checkpoint and processes eligible records
sequentially, with create-missing-only access to the four HOU ERP maintenance
lists. Validation-only mode (`$backfillValidationOnly = $true`: no business
writes and no cursor advancement) passed live on 2026-10-15 with a full
200-ID ordered page, so the builder now ships with writes enabled
(`$backfillValidationOnly = $false`).
The dedicated control list is the sole exception to the no-update rule:
its checkpoint and run owner must be updated. The first live write run moved
the cursor from 0 to 268, and the second started at ID 269. R13 then ran
hourly with 200-file pages, which exceeded the owner's daily Power Platform
request allowance; see **R14 action budget and lock expiry** below. The R14
package runs **once nightly at 02:00 Central** with 50 files per run, and its
lock expires so an abandoned run no longer blocks the flow.
**R14 is imported but kept turned off** until the intake cleanup and sorters
are built and tested, so the backfill does not use up the shared allowance.
Trigger concurrency remains off because Power Automate skips manually requested
recurrence runs when that control is active; the control-row lock is the overlap
guard. Full multi-source `REPAIR` and Modified-time catch-up remain deferred.
See the R13 setup and the R14 recovery instructions below.

### Approved first-release scope

- Start with one manually initiated, read-only discovery run and observe it
  through completion before enabling any recurring schedule.
- Keep repair and resumable backfill disabled until discovery proves connector
  output, scope, volume, and permissions.
- Provide a resumable, manually initiated all-history backfill in the later
  repair phase.
- Read from these source scopes:
  - Systems Integration Projects, `600000 Projects`.
  - SI&A Bids, `SIA Projects`, limited to the approved `SI&A` tree.
  - SI&A Bids, `AMS`, limited to the approved `After Market Sales / US-AMS`
    tree.
- Treat every source as read-only.
- Discovery performs no HOU ERP writes.
- The later repair phase may create missing HOU ERP maintenance records only.
  It must not update an existing Project, Requisition, Source Document, or
  Intake Log record, and must never delete a record.
- Do not write to HOU OPS or Material Demand.

The approved source roots are recorded from browser evidence. In Power
Automate, select each site and library by display name. If the selector shows
the library and a controlled `Get files (properties only)` action succeeds,
the member connection is sufficient for discovery; the user does not need to
know the library GUID. Connector output, inventory volume, throttling
behavior, restricted-path access, and repair ownership still require runtime
verification.

### Building the Flow 2 package

Flow 1's builder remodels a known-good legacy export rather than generating a
package from nothing. Flow 2 uses the same mechanism, but it has no export of
its own, so a **starter package** must be produced once by hand.

Create the starter in Power Automate:

1. Create a **scheduled cloud flow** with a `Recurrence` trigger of 1 week.
2. Add three SharePoint **Get files (properties only)** actions, selected from
   the designer dropdowns:

   | Order | Site | Library |
   | --- | --- | --- |
   | 1 | `SystemsIntegrationProjects` | `600000 Projects` |
   | 2 | `SIABids` | `SIA Projects` — folder `SI&A` |
   | 3 | `SIABids` | `AMS` — folder `After Market Sales/US-AMS` |

3. Save the flow, then **Export > Package (.zip)**.

If a site or library does not appear in the dropdown, the member connection
cannot reach it. Record that gap instead of substituting a GUID.

The builder uses the verified starter
`ERPReconciliationStarter_20261013183727.zip` and emits
`ERP_Reconciliation_SI_Projects_v0.3.1_REPAIR_PILOT.zip` next to it for import
through **Power Automate > Import > Import Package (Legacy)**. The last known
good R8 read-only package,
`ERP_Reconciliation_SI_Projects_v0.2.0_DISCOVERY.zip`, remains unchanged and
available for rollback.

The starter is the authority for values this builder must never fabricate.
The build harvests the resolved library identifiers, the connection
reference, and the `$connections`/`$authentication` parameters. It replaces
the starter cadence with the weekly safety recurrence and removes trigger
concurrency throttling, while retaining the generated source scope,
pagination, filters, and processing chain. The build fails rather than
guessing when the starter's trigger is not a `Recurrence` — which blocks
reusing the Flow 1 package — or when it does not contain exactly three
`GetFileItems` actions. It also identifies the two SIABids reads by their
exported library IDs, so Power Automate action order cannot swap the SI&A and
AMS source labels.

Power Automate currently rejects `GetFileItems` pagination thresholds above
5,000. Discovery therefore uses the platform maximum of 5,000 items per
approved source-root read. A successful discovery run does not prove complete
coverage when a root contains more than 5,000 matching files; inventory volume
must be measured before the repair/backfill phase, which will require verified
partitioning or continuation handling for larger roots.

Each `GetFileItems` action queries the root of its selected SharePoint library.
Do not put a different library's display name into **Limit entries to folder**:
the `AMS` source is its own library, so a path such as
`SIA Projects/After Market Sales/US-AMS` returns `Folder Not Found`. Approved
source identity is attached after the read, and DISCOVERY remains read-only.
Because the `SIA Projects` action must query the library root, tagged items
are additionally checked for an `SI&A` path segment and out-of-scope items
are removed before classification. The `600000 Projects` and `AMS` selectors
already resolve directly to their approved libraries.

Power Automate's **Filter array** action exposes the matched array through its
`body`. The eligible-file loop and discovery summary therefore consume
`body('Filter_Eligible_Source_Files')`; using `outputs(...)` passes the entire
action wrapper object and causes `ExpressionEvaluationFailed`.

The three source reads can return up to 15,000 files in total (5,000 per
library). The first imported implementation classified every file through 34
actions inside nested **Apply to each** loops. Even with 20-way concurrency,
the observed inventory required roughly 360,000 orchestrated action
executions and did not complete its first 5,000-file batch within 90 minutes.

Release R8 removes both loops. Six staged **Select** data operations transform
the complete eligible array: base identity, project context, project identity,
derived transaction context, classification, and the final 24-field discovery
record. The same record/event keys and 24 ordered classifier rules are
retained, but Power Automate now orchestrates six bulk transformations instead
of 34 actions per file. The observed run found 10,612 candidates, filtered
286, and produced 10,326 discovery records in approximately six minutes. A
source library with more than 5,000 returned files still requires a future
partitioning or continuation strategy because each
SharePoint read retains the verified 5,000-item threshold. The builder audits
global action-name uniqueness and rejects any discovery `Foreach` action.

### Controlled discovery run

Before importing the rebuilt package, cancel all old Flow 2 runs and turn the
old flow off. Import the rebuilt package as a new flow and leave it off until
its definition has been inspected.

For the first controlled run:

1. Confirm the recurrence is weekly and trigger concurrency is off.
2. Turn the rebuilt flow on, select **Run**, and start exactly one run.
3. Turn the recurrence flow off after the run has started; turning the flow
   off does not cancel the active run.
4. Confirm the six `Select Discovery ...` actions complete and
   `Discovery Summary` reports equal eligible and discovery-record counts.
5. Do not restore a recurring schedule until the source counts, runtime, and
   sample classifications have been reviewed.
6. When scheduling is approved, use weekly by default. Use daily only when
   there is a demonstrated business need; do not restore hourly full scans.

Without a starter package the builder still writes
`Flow2_Discovery.definition.json` and skips packaging.

### R14 action budget and lock expiry (v0.3.1, current)

`V2-RECON-RESUMABLE-BACKFILL-20261016-R14` fixes the R13 failures seen on
2026-10-15 and 2026-10-16:

- **Cause.** The owner's licence is Power Automate for Office 365 (standard
  connectors only). It allows about **6,000 Power Platform requests per 24
  hours**, shared by every flow the owner runs. One new SI Projects file costs
  about 44 actions (about 53 when it also creates a requisition), an already
  recorded file about 9, and each run about 17 fixed actions. An hourly 200-file
  page cost about 8,800-10,600 actions, more than the whole daily allowance.
  Power Automate throttled the flow; the 1:29 PM run on 2026-10-15 crawled for
  23h45m and was cancelled while it held the control-row lock. R13 locks never
  expired, so every later run stopped at `CONTROL_CHECKPOINT_INVALID_OR_LOCKED`
  within seconds. Flows throttled for 14 days in a row are turned off by the
  platform.
- **Cadence.** One run nightly at 02:00 Central Standard Time
  (`$backfillRecurrenceFrequency = "Day"`, `$backfillRunHourLocal = 2`) with
  `$backfillBatchSize = 50`: about 2,300-2,800 actions per night, leaving about
  half the allowance for Live Intake, Procurement Import, and Reporting.
- **Lock expiry.** `RunOwner` now stores `<run name>|<claimed UTC>` (the
  **Backfill Lock Token** action). A lock older than
  `$backfillLockExpiryHours = 12` is treated as abandoned, and the next run
  takes it over with the same ETag compare-and-swap claim. An R13 lock holding
  only a run name has no claim time and is treated as abandoned, so the stuck
  R13 lock clears itself on the first R14 run. **Do not clear RunOwner by
  hand.** `Backfill Summary` reports `expiredLockTakenOver` and
  `previousLockOwner`.
- **Run deadline.** Each file starts with **Check Backfill Run Deadline**.
  After `$backfillRunDeadlineMinutes = 180` from the claim, every remaining file
  fails immediately without writing; the page fails, the cursor stays, and the
  lock is released normally. The deadline is limited to half the expiry, so a
  throttled run stops writing long before another run could take over its lock.
  Writes stay safe to repeat (find before create), so the next night
  redoes the page from the same cursor.

**Deployment (keep it off).** Import
`ERP_Reconciliation_SI_Projects_v0.3.1_REPAIR_PILOT.zip` through Import Package
(Legacy) as an **Update** of the existing reconciliation flow, select the
existing SharePoint connection, and leave the flow **turned off**. Turn it on
only after the intake cleanup and sorters are live and their daily action use is
known. When it is turned on, the first nightly run takes over the old lock and
continues from the saved `LastItemID`. Check the owner's Power Platform request
usage after the first few nights before raising the batch size.

### R13 resumable SI Projects backfill

R13 (`V2-RECON-RESUMABLE-BACKFILL-20261015-R13`) adds ordered ID paging and a
durable control row to the proven write stage. Only SI Projects is read in
this mode; SI&A and AMS writes remain disabled. The three-library starter
export is still required to verify the source selectors and connection.
Set `$resumableBackfillEnabled = $false` only to return to the older bounded
pilot behavior; that mode does not acquire this lock and must never run
alongside the resumable flow.

#### SharePoint setup (Houston Operations ERP maintenance site only)

1. Create a **blank list** named exactly **ERP Reconciliation Control**.
   Do not reuse a business list or create this list on a source site.
2. On its existing **Title** column, set **Enforce unique values = Yes**.
   Confirm Title is indexed.
3. Add **LastItemID** as a **Number** column, **0 decimal places**, default
   **0**, minimum **0**, required **Yes**. Use this exact name when creating it
   so the internal name is `LastItemID`.
4. Add **RunOwner** as **Single line of text**, not required, no default.
   Use this exact name when creating it so the internal name is `RunOwner`.
5. Create exactly one item:

   | Title | LastItemID | RunOwner |
   |---|---:|---|
   | `SI_PROJECTS_600000` | `0` | leave blank |

6. The flow's existing SharePoint connection account needs read/edit access
   to this control list, the existing source read access, and the existing
   ERP create permissions. No new application credentials are needed.
   Limit control-list editing to operators; do not allow casual bookmark
   changes. Version history on this list is recommended for recovery.

The flow verifies the three fields' internal names/types, Title uniqueness
and indexing, integer checkpoint, one matching row, and a blank owner before
claiming it. A missing list, malformed row, or held lock fails explicitly
before reading source files or writing business records.

#### First deployment: validate paging, then enable writes

1. Finish or cancel all old Flow 2 runs and turn the old pilot off. An older
   pilot does not honor this new lock. Keep Flow 1 unchanged.
2. For a validation-only run on a new environment, set
   `$resumableBackfillEnabled = $true`, `$backfillValidationOnly = $true`,
   and `$backfillBatchSize = 200`.
   Rebuild using the existing starter and import the R13 package into Flow 2.
3. Start one manual run. Turn the recurrence flow off after it starts, as
   with previous controlled runs. This does not cancel the active run.
4. Inspect **Backfill Summary** and **Backfill Work**:
   - `validationOnly = true`, `workStatus = Succeeded`;
   - page has at most 200 files; **Backfill Page IDs** are strictly increasing
     and above `previousCursor`;
   - `committedCursor = previousCursor = 0`;
   - business-created counters are all zero;
   - control row `RunOwner` is blank again;
   - review `skippedNoise`; `unresolvedRecords` must be empty.
   The default validation mode does briefly claim/release the control row.
   It does not create or modify business rows.
5. For an additional paging check while still in validation-only mode, set
   the idle control row's `LastItemID` to the last ID from the previous test
   page and run again. Confirm every returned ID is greater than that cursor.
   A test at ID 5000 can check access beyond that ID if such files exist;
   ID 5000 is not the same as the 5,000th file.
   **Restore LastItemID to 0 after these validation tests**, before enabling
   writes. Do not advance a live bookmark manually to bypass files.
6. Set `$backfillValidationOnly = $false`, rebuild, and update the same
   Flow 2. Start one run. The summary must show `validationOnly = false`,
   successful work, and a cursor advanced to the last raw source ID in the
   page. Existing completion events are skipped; the existing 100 or 1,000
   pilot files do not need to be removed or re-created.
7. Run again. `previousCursor` must equal the prior `committedCursor`, and
   the next source page must contain only greater IDs. This proves forward
   progress, not merely a replay of the first page. Review new ERP rows,
   especially the still-unproven requisition-create path.

One run processes **one page**, not the whole library. From R14 the recurrence
is one 50-file page per night (see the R14 section); about 10,000 remaining
files would need about 200 nights at that rate. Raise `$backfillBatchSize` only
after the owner's daily request usage shows room. If a run is still active when
the next one starts, the new run fails at `CONTROL_CHECKPOINT_INVALID_OR_LOCKED`
before it writes anything and leaves the other run's lock alone, unless the lock
is older than the 12-hour expiry.
An empty successful page reports `atEndOfLibraryAtRead = true`, leaves the
cursor unchanged, and releases the lock. A partial page is not treated as
proof of completion; the next empty read confirms the end at that time.
The connector's old 5,000-item pagination setting is not used by this reader.
Each query uses `ID gt <saved ID>`, `ID asc`, and a bounded Top Count.
Filter/order failures, duplicate/out-of-range IDs, missing Modified/ID, or
unresolved record identities prevent advancement. Sparse or deleted IDs are
normal. Noise excluded by the existing filter is listed in run diagnostics
and passed over when the page commits.

#### Checkpoint integrity and recovery

The checkpoint commits only when the **entire page** succeeds. Page order is
not changed to prefer requisitions. An existing event must have exact
`SUCCESS` status and the matching SourceRecordKey to count as complete.
Unresolved records stop progress rather than silently disappearing.

The flow claims the control row with its run ID using the row's exact ETag
(`If-Match`), then verifies ownership. Competing claims cannot both succeed.
At the end it rereads the row, verifies the owner and original cursor, then
conditionally saves the new cursor and clears the owner with another exact
ETag. Only the control list uses MERGE; business rows are never updated.
Claim and commit requests do not automatically retry ambiguous outcomes.

- **Normal page failure:** the cursor remains unchanged and the lock is
  released if cleanup succeeds. Review the failed action and fix the cause,
  then run again. Files already completed in that page are recognized by
  their existing Intake events.
- **Cancellation, interrupted cleanup, failed claim verification, or failed
  commit:** `RunOwner` may remain populated. From R14 it expires after 12
  hours and the next scheduled run takes it over; do not clear it by hand or
  reset LastItemID. If a commit response was lost, the saved row is
  authoritative: rerun from its current cursor.
- **Held lock:** a second run inside the 12-hour window fails without taking
  ownership or releasing the other run's lock. The 180-minute run deadline
  stops the owning run's writes long before the lock can expire.
- **Rechecking an already processed range:** only with every Flow 2 run
  stopped, move the cursor backward, not forward. Existing event keys make
  unchanged completed files safe to revisit. Inspect the prior failure first.

This is ID-based inventory/backfill, not Modified-time reconciliation.
Edits to IDs behind the bookmark, restored files, or files becoming eligible
later require a future Modified-time overlap pass or an explicitly approved
rescan. Flow 1 remains the live fast path, but this backfill is not a guarantee
that every historical modification has been reconciled. No durable retry
queue or automatic failure bypass is included.

Build and local regression checks:

```sh
pwsh -NoLogo -NoProfile -File 'Reconciliation flow'
python3 -m unittest discover -s tests -p 'test_flow2_backfill.py'
```

The local checks validate generated structure and checkpoint expressions;
they cannot prove live SharePoint paging, permissions, or HTTP responses.

### R12 controlled repair pilot (previous bounded mode)

R12 (`V2-RECON-REPAIR-PILOT-20261015-R12`) raises the R11 cap from 100 to 1,000
after the live 100-record pilot and its replay succeeded. The expanded run
recognized the original 25 events and created 75 Source Documents and 75 Intake
events. Its replay recognized all 100 events, reported zero non-success events,
and created zero rows.
All other write behavior, source scope, and sequential processing remain unchanged.
The requisition-create path has not yet been proven by a live pilot.

R10 replaced the R9 pilot package, which
must not be imported: its record filter read `sourceScopeToken`, a field the
final discovery record exposes as `sourceScope`, so it would have selected zero
records while reporting success. R10 keeps the R8 discovery pipeline and adds a
deliberately narrow write stage modelled on Live Intake v1.0.7A:

1. Read and classify all three existing source scopes exactly as R8 does.
2. Before any write, query the live SharePoint field definitions and require:
   - `InternalName` match plus unique values on ERP Projects `ProjectNumber`
     and on `Title` in ERP Requisitions, Source Documents, and Intake Log; and
   - an `IngestionMode` field on Source Documents and Intake Log that is either
     Text, or a Choice whose choices contain exactly `RECONCILIATION` (or that
     allows fill-in values).
3. Abort before all writes when any preflight condition fails, emitting
   `Repair_Pilot_Preflight_Diagnostics` with the raw field definitions.
4. Select records from `SI_PROJECTS_600000` with complete stable identities.
   Up to 5 records carrying a requisition number are placed first to prefer
   Requisitions candidates when available; the total is capped at 1,000.
5. Process the selected records sequentially.
6. Look up the Intake Log event first. If it already exists, the record is
   skipped with `EVENT_ALREADY_RECORDED` and **no** list is touched; events
   whose `ProcessStatus` is not `SUCCESS` are counted separately.
7. Otherwise find before every create. Existing Projects, Requisitions, and
   Source Documents are never updated. Create a Project first, then a Source
   Document, then an unambiguous Requisition when one exists, and create the
   Intake Log event last as the completion marker. If any step fails, no event
   is written and the next run retries; rows created earlier are then found
   and reported `EXISTING`.
8. Refetch every identity after a create attempt and classify it as
   `EXISTING`, `CREATED`, `COLLISION_RESOLVED`, or `UNRESOLVED`. A REST create
   (Source Document, Intake Log) counts as `CREATED` only with a successful
   200/201 response and zero field errors; it counts as a collision only with
   Live Intake's evidence rule (a non-success request with zero field errors,
   or exactly one field error on `Title`). Any other field error is
   `UNRESOLVED`, even if a row with the key exists.
9. Validate the refetched identity. The Intake Log check also requires a
   matching `SourceRecordKey` and a non-empty `ProcessStatus`. Unresolved
   outcomes emit a `Pilot_<Entity>_Resolution_Diagnostics` Compose and fail the
   iteration.
10. `Repair_Pilot_Summary` always runs and reports preflight status, eligible
    and selected counts, loop status, and counters: records processed, events
    already recorded (and not-`SUCCESS`), Projects / Source Documents /
    Requisitions / Intake events created, and collisions resolved.
11. `Enforce_Repair_Pilot_Outcome` fails the run when any iteration failed or
    zero records were selected, so problems cannot look like a quiet success.
12. Never delete records, write to source sites, write to HOU OPS, or touch
    Material Demand.

Deploy the R12 package with only one write-capable Flow 2 enabled. If importing
as a **new** flow, turn the previous pilot off first. Leave R8 available as the read-only
rollback. Run it once manually and review `Repair_Pilot_Summary` plus any
diagnostics. Then run the same flow a second time: every selected record should
report `EVENT_ALREADY_RECORDED`, `PilotEventsAlreadyRecorded` should equal
`PilotRecordsProcessed`, and every `*Created` counter should be zero, provided
the selected source events have not changed. Do not expand beyond 1,000 records
until the new rows have been reviewed and the replay proves zero duplicate creates.

The cap selects up to 1,000 records total, not 1,000 additional missing records.
With unchanged selection order, the first expanded run includes the original
100 and up to 900 additional records. Allow roughly 1-2 hours based on the prior
runs, potentially longer with throttling; do not start overlapping runs.
The unchanged source pagination threshold is 5,000 per library, so an eligible
count of exactly 5,000 is not proof that the whole library was inventoried.
Repeated runs do not advance a checkpoint
or automatically drain all eligible records. Larger-scale backfill requires
the deferred durable queue/checkpoint work; do not simply remove the cap.

### Identity compatibility

Flow 2 must generate the same canonical identities as Flow 1. Existing SI
Projects identity must not change:

```text
SI_PROJECTS|600000_PROJECTS|<SharePoint library item ID>
```

SI&A Bids uses a separate namespace for each resolved SharePoint library, so
identical list item IDs from `SIA Projects` and `AMS` cannot collide:

```text
SIA_BIDS|SIA_PROJECTS|<SharePoint library item ID>
SIA_BIDS|AMS|<SharePoint library item ID>
```

The verified starter export resolves `SIA Projects` and `AMS` to different
library IDs. They must not share a record-key namespace.

For both sources, event identity remains:

```text
<SourceRecordKey>|v=<version-or-NA>|m=<modified timestamp>
```

Flow 2 must reuse Flow 1's exact timestamp normalization, project-context,
classification, safety/noise, short-link, and conservative requisition rules.
It must not introduce a second interpretation of the same source item.

### Reconciliation control queue — repair phase only

Read-only discovery does not create, read, or require a queue list. Before
enabling repair or resumable backfill, add an approved durable checkpoint
mechanism. The current proposed contract is a HOU ERP maintenance list named
**ERP Reconciliation Queue**; an authorized owner must create or approve it
if the flow owner lacks list-design permissions.

| Field | Compatible type | Required behavior |
|---|---|---|
| `Title` | Single line text | Unique work-unit key; enforce unique values. |
| `SourceScope` | Single line text or compatible Choice | `SI_PROJECTS_600000`, `SIA_BIDS_SIA_PROJECTS`, or `SIA_BIDS_AMS`. |
| `Mode` | Single line text or compatible Choice | `HOURLY` or `BACKFILL`. |
| `RootPath` | Single line or multiple lines of text | Verified library-relative root included in the work unit. |
| `Status` | Single line text or compatible Choice | `PENDING`, `PROCESSING`, `COMPLETE`, or `FAILED`. |
| `WindowStartUTC` | Date and Time | Lower modified-time bound for hourly work; optional for backfill. |
| `WindowEndUTC` | Date and Time | Fixed upper bound captured when hourly work is queued. |
| `LastItemID` | Number | Last successfully examined SharePoint item ID; starts at zero. |
| `AttemptCount` | Number | Number of worker attempts. |
| `NextAttemptUTC` | Date and Time | Earliest retry time after throttling or transient failure. |
| `StartedUTC` | Date and Time | Current attempt start time. |
| `CompletedUTC` | Date and Time | Successful completion time. |
| `LastError` | Multiple lines of text | Explicit terminal or retryable error detail. |

Queue items must be claimed with an optimistic concurrency check, not a blind
`Get items` followed by `Update item`. Only stale `PROCESSING` work may be
reclaimed, using a documented time threshold. Attempts must be bounded and
terminal failures must remain visible.

### Hourly coordinator — repair phase only

For each verified source root, the recurrence creates one immutable work unit
covering a fixed interval:

```text
[last successful watermark minus overlap, recurrence start time]
```

Use an overlap of at least two hours so delayed SharePoint indexing or a
failed prior recurrence cannot create a gap. Reprocessing the overlap is
safe because Source Record Key, Source Event Key, queue work-unit keys, and
target unique constraints make discovery idempotent.

The work-unit key must deterministically include mode, source scope, root,
window start, and window end. A duplicate queue create is a safe no-op after
the existing row is re-fetched and validated.

### All-history backfill — repair phase only

Backfill is enabled by inserting approved `BACKFILL` work units into the
queue. It must not be implemented as an unbounded branch inside every hourly
run.

Process each source/root in ascending SharePoint item-ID batches. Store the
last successfully examined item ID after each batch and resume with
`ID gt LastItemID`. Capture a fixed maximum item ID when the work unit starts;
items created later belong to hourly reconciliation. This prevents an active
library from extending a backfill indefinitely.

Start with a conservative batch size, such as 200 items, and adjust only from
observed runtime and throttling evidence. A throttled batch must preserve its
checkpoint and retry later; it must not be marked complete.

### Discovery decision contract

For each eligible non-folder, non-noise source item, discovery:

1. Tags the item with an explicit source scope and source root before results
   from different libraries are merged.
2. Applies Flow 1's complete source-noise exclusions and requires item ID and
   Modified before constructing an identity.
3. Derives Source Record Key and Source Event Key using Flow 1's canonical
   version/modified contract.
4. Derives project folder, project number/name, procurement context, PO/PR
   context, and conservative requisition candidate.
5. Applies Flow 1's file-type and functional-area expressions.
6. Applies all 24 Flow 1 document-family classifier rules in the same order,
   with the same family names and classification reasons.
7. Captures source identity, raw link, project context, transaction context,
   and classification in Power Automate run output only.
8. Summarizes discovered, eligible, invalid/noise, and source-read status.

Discovery must contain no SharePoint create, update, delete, or HTTP write
action. It initially runs once under manual observation; the packaged weekly
recurrence is only a safety default for later scheduling. A library GUID is
not required when the Power Automate selector resolves the site and library.

Each source read is isolated so one failed/inaccessible source is represented
as an empty result with an explicit failed status instead of stopping results
from every other source. Pagination uses the verified Power Automate limit of
5,000 items per source action. Inventory beyond that limit requires the later
checkpointed backfill design.

### Repair decision contract

For each eligible non-folder, non-noise source item:

1. Validate the source item ID, version/modified value, path, and source
   scope before constructing a key.
2. Derive Source Record Key and Source Event Key using the contracts above.
3. Look up the exact Intake Log event and Source Document record.
4. If the exact Intake Log event exists, record the item as already covered
   and perform no HOU ERP business-data write.
5. Create each missing maintenance artifact using the same conservative
   order and payload rules as Flow 1. Never update an artifact that already
   exists.
6. If a unique-key create collides with Flow 1 or another Flow 2 worker,
   re-fetch the row, validate that its key matches, and treat the collision as
   another run winning the claim. Do not overwrite it.
7. Create missing Project and Requisition indexes only when Flow 1's existing
   project and requisition identity rules produce an unambiguous key.
8. Persist `IngestionMode` as `RECONCILIATION` for hourly work and `BACKFILL`
   for historical work, subject to verification that the live field type or
   Choice values accept them.
9. Mark the queue checkpoint only after all required create-only decisions
   for the item have completed successfully.

If an existing record differs from current source-derived values, Flow 2 must
log a discrepancy for review and leave the record unchanged. A discrepancy
must not be represented as a successful repair.

### Coordination and deployment gates

Flow 1 concurrency of one does not serialize Flow 2. Flow 2 keeps trigger
concurrency off because enabling it prevents controlled manual recurrence
tests. Do not manually start another discovery while one is active. Safe
coexistence additionally depends on the live SharePoint unique constraints
already required by Flow 1:

- ERP Projects `ProjectNumber`.
- ERP Requisitions `Title`.
- ERP Source Documents `Title` (Source Record Key).
- ERP Intake Log `Title` (Source Event Key).
- ERP Reconciliation Queue `Title` (work-unit key).

Before the first controlled discovery run:

1. Confirm the member's SharePoint connection can select each source site and
   library by display name.
2. Confirm one controlled `Get files (properties only)` sample from each
   source returns item ID, path, filename, Modified, folder flag, and version
   or an approved equivalent.
3. Confirm the flow contains no source or target write action.
4. Confirm one controlled item from each source produces the expected record
   and event keys.
5. Record inaccessible or restricted paths explicitly; do not treat them as
   empty.

Before enabling repair:

1. Verify the target list schemas, create permissions, lookup targets, Choice
   values, and unique constraints.
2. Create or approve the durable reconciliation queue/checkpoint mechanism.
3. Confirm source filtering and ordering by item ID and Modified.
4. Confirm inventory volumes and throttling behavior.
5. Run one small backfill batch and one overlapping hourly window.
6. Confirm repeated runs create no duplicate business records and make no
   updates to existing records.
7. Confirm create collisions are re-fetched and safely classified.
8. Confirm throttling/failure preserves checkpoints and produces a visible
   retry or terminal state.

**Status: first-release design recorded in
[`Reconciliation flow`](./Reconciliation%20flow). Member-safe discovery is
the active phase and does not require source GUIDs. The read-only discovery
definition is generated as `Flow2_Discovery.definition.json`. Static parity
verification confirms Flow 1-compatible identity, safety, project,
transaction, file-type, functional-area, and 24-rule classification
contracts; three paginated source reads; source-failure isolation; and zero
write operations. The first imported package exposed hourly overlapping runs,
and the second controlled run proved that 34 per-file actions remained too
slow even at 20-way concurrency. Release R8 keeps the weekly safety cadence,
manual-test-compatible trigger, approved-path filtering, and distinct source
namespaces, while replacing all per-file loops with six bulk `Select`
transformations. A new controlled runtime validation is still required.
Replay/collision handling and create-missing maintenance writes remain
intentionally disabled until the repair phase.**

## Flow 3 — family processing and production

Flow 3 is the future home for real, family-specific processing, such as a
verified PR/material-demand processor. It may only mark a processor
available when that processor actually exists, has confirmed inputs and
business rules, and has been tested. Production writes to HOU OPS require
separate approval, schema/access verification, and controlled testing.

**Status: future scope; do not implement based on assumptions.**

## Post-ingestion ERP roadmap — forward planning

Ingestion (Flow 1 live intake and the Flow 2 resumable backfill) produces an
index of source documents and intake events. The next stage turns those
documents into structured planning data. The core business need is forward
visibility: what is required, ordered, late, received, and ready for build.

Target planning chain:

**Material demand → purchasing → receiving → build readiness → shipping →
customer milestones**

### Kaskida (625003) sample findings

Real project exports are kept locally under `samples/` (gitignored, never
committed) for offline parser design.

| Source | Location pattern | Planning value | Known issues |
|---|---|---|---|
| **PO Tracker** workbook | `Procurement/PO Tracker/PO Tracker <date>.xlsx` (dated snapshots in `Archives`) | Primary candidate: 654 PO lines across 109 POs (9-2-26 snapshot) with qty, received, backordered, unit/total price, due date, received date, GR number, system, supplier, HS/ECCN/COO | Manually maintained; PO header fields appear only on each PO's first line; inconsistent status text; due date populated on only about 80 lines and is often free text; non-breaking-space fillers and text in numeric columns |
| Purchase requisitions | `Procurement/PR Requests all systems/PR <project>-NNN <desc>.xlsx` and copies inside PO folders | Demand lines, requester, required-by date, budget | Two form versions; required date often blank or wrong year; PR numbers reused |
| Purchase orders | `Procurement/Open/PO<number> <vendor> (<desc>)/` PDFs | Ordered price and promised delivery date | Text extraction is imperfect; revisions exist |
| Goods receipts | `Procurement/Goods Received/` and PO folders | Receipt evidence and receipt date | Many are scanned images; descriptive file names |
| Workpacks | `Workpacks/<cabinet>/` Word workpacks and drawings | Cabinet build scope, drawing lists, QC and route cards | Completion/sign-off data not yet confirmed |
| Commercial | `Commercial/` contract, variations, invoicing | Customer milestones, variations, billing | Separate from supplier spend; access must be restricted appropriately |

The project schedule and required-by dates are not yet confirmed from a
current source. Bid-stage schedules exist but must not be treated as the live
plan.

### Source protection guarantees

Project files are in active use. Every current and future flow must satisfy
all of the following before it is imported:

1. **Read-only source operations only.** Actions against project sites are
   limited to reading (list/get file items, get file content/metadata, and
   HTTP `GET`). Builders fail the build if any write operation targets a
   project site.
2. **All writes target Houston Operations ERP.** Create/update operations are
   restricted to ERP-owned lists and libraries on that site.
3. **Office Scripts never run on project files.** Flow 3 first copies a source
   workbook into an ERP-owned staging library (reading the source only), then
   runs the script on the copy. Scripts are read-only by design and never
   call workbook mutation APIs, even on copies.
4. **No source-side shortcuts.** No metadata/column updates, approvals, check
   outs, sharing changes, or file moves on project sites, even when that would
   simplify automation.
5. **Offline-first testing.** Importers are developed against local copies in
   `samples/` (gitignored) before touching SharePoint.

Verified on 2026-10-15 from the definitions in this repository:

- Flow 1 (`LIve intake flow`): every create/update targets
  `sites/HoustonOperationsERP`; project-site URLs are only used to build
  links. `DeleteItem` is blocked by a build-time safety check.
- Flow 2 (`Flow2_RepairPilot.definition.json`): the only action on
  `sites/SystemsIntegrationProjects` is a read (`GetFileItems`); all `PostItem`
  and HTTP `POST` calls target `sites/HoustonOperationsERP`.

### Target Houston ERP capabilities

ERP Intake (Flow 1) and Reconciliation (Flow 2) are the raw data feed. Flow 3
and later processors turn that feed into large, sortable Houston ERP lists with
views, subtotals, and charts.

Constraint: no paid AI Builder is assumed. Data is obtained from structured
sources (Excel workbooks via Office Scripts, SharePoint list data, and folder
and file naming conventions). Scanned or free-form PDFs are indexed and linked
as evidence, not parsed. Where no structured source exists, a simple entry
form at the point of work is preferred over guessing.

| Capability | Likely source (from samples) | No-AI approach | Readiness |
|---|---|---|---|
| RFQs | `Bid Files/<bid no> - <customer> <project>/` | Index from folder/file names; bid register fields entered or read from bid workbooks | Needs bid-register rules |
| Received POs (customer) | `Commercial/Contract/Purchase Order - <customer>` | Index documents; key values entered once per contract | Needs entry form |
| Parts requisitions | PR workbooks (`PRQ` sheet) | Office Script reads both PR form versions | Strong — structured Excel |
| Labor requisitions | PR lines with labor/service items; workpacks | Classify PR lines by UoM/model/description rules | Needs classification rules |
| Issued POs to vendors | PO Tracker; `PO<number> <vendor> (<desc>)` folders | Office Script reads tracker; folder names give PO and vendor | Strong — first importer |
| Work orders and scopes of work | `Workpacks/<cabinet>/` Word workpacks | Index workpacks and drawing lists; status entered or tracked in a list | Needs status source |
| Project milestone tracker | `Commercial/Invoicing/<invoice> Milestone N - P%` | Parse milestone and percentage from folder names; dates entered | Partial — names are structured |
| Invoicing with subtotals and totals | Invoicing folders and workbooks | Invoice index plus amounts from structured files or entry; list views group by project with totals | Needs amount source |
| Expenditures with subtotals and totals | PO Tracker line totals (committed spend) | Group by project/system/vendor; actual paid cost needs a finance export | Committed: strong; actual: needs finance source |
| Assigned personnel | PR requester/approver, tracker "Raised By" | Project team list maintained by owners; names alone do not create employee records | Needs owner-maintained list |
| Project KPIs and due dates | Derived from the lists above | Calculated views: late/open POs, missing dates, % received, milestone status | After source lists exist |

Additional candidates identified from samples: backorder and late-delivery
tracking, vendor delivery performance, receiving calendar from confirmed due
dates, change orders/variations (VORs), document transmittal and approval
status (IFR/IFA), shipping and crating records, and export compliance data
(HS/ECCN/COO) already present in the PO Tracker.

Reporting: SharePoint list views provide grouping, subtotals, and totals at no
extra cost. Power BI dashboards are optional and depend on licensing for
sharing.

### Phased plan

1. **Profile the ingested ERP data.** Review exports of the current ERP lists
   (Projects, Requisitions, Source Documents, Intake Log, Material Demand
   Lines) to confirm what ingestion has produced, field coverage, and gaps.
2. **PO Tracker importer (offline first).** Normalize tracker lines into PO
   line records with source traceability, validated against the archived
   snapshots. Produce exception reports (missing due dates, inconsistent
   statuses, unparseable values) rather than guessing.
3. **Planning views.** Open and backordered lines by project, supplier, and
   system; receipts; spend by system; missing-date work list.
4. **Requisition and PO document parsing.** Fill gaps and cross-check the
   tracker against PR workbooks, PO PDFs, and goods receipts.
5. **Build readiness and milestones.** Link material status to workpacks and
   customer milestones once schedule sources are confirmed.
6. **Live operation.** Decide where parsing runs and integrate with intake
   only after the offline importers are proven. Flow 1 is not modified
   without separate approval.

Each phase passes the change-control gates below before writing to any
SharePoint list.

**Status:** phase 2 importer built and validated offline (below). No SharePoint
list has been created and nothing is deployed.

### PO Tracker importer (Office Script)

[`office-scripts/PO-Tracker-Import.ts`](office-scripts/PO-Tracker-Import.ts) is a
**read-only** Office Script: `main(workbook, projectNumber, sourceName)` reads cell
values and returns JSON (`schemaVersion` `PO-TRACKER-IMPORT-1`) with `lines`,
`exceptions`, and a `summary`. It never calls a set/add/delete/insert/clear API,
and it is designed to run only on an **ERP-owned staging copy** of the tracker,
never on the project-site file.

How it reads the tracker:

- Finds every header row (contains `Status` and `PO Number`) and maps columns
  **by header name**, so variants (`Part Number`/`Item`, `REC`/`Rec`, extra blank
  or duplicate columns) are handled.
- Carries PO header fields (status, raised by, date, currency, supplier) down to
  following lines of the same PO.
- Treats a row with no item, description, or qty as a footer: its `PO Value` is
  the previous block's total (reconciled against the line sum) and its `Status`
  cell is the next block's title.
- Line key: `project|PO|normalized part (or description)|occurrence`; lines with
  no PO yet use `NO-PO` and get a new key once the PO is raised.
- Line status: `CHARGE` (no qty), `BACKORDERED`, `RECEIVED`,
  `PARTIALLY_RECEIVED`, `CANCELLED`, `CLOSED`, `NOT_ORDERED` (no PO yet), `OPEN`.
- Never guesses: unreadable values are left blank and reported. `ERROR`
  exceptions make a line non-importable (unreadable PO number, missing
  header/project); `WARNING`s (missing due date, total mismatches, possible
  duplicates, footer totals without lines, unparsed dates/numbers) and `INFO`s
  (extracted PO numbers, multiple receipt dates, GR references in date cells)
  are review items.

Validation against all 27 Kaskida snapshots (Feb–Sep 2026):

| Check | Result |
| --- | --- |
| Current tracker (9-2-26) | 654 lines, 109 POs, 654 importable, 0 errors, 106/106 block totals reconcile, committed $2,650,546.27 |
| Missing lines in source | Row 828 "Eng Svcs" has a $15,059.59 total with no lines; row 868 is a stray $100 subtotal; row 877 sits after the last total |
| Every snapshot | parses, unique keys, at most 6 errors, at least 90% of block totals reconcile |
| Key stability | lines with a PO keep their keys between consecutive snapshots (changes come from part-number edits and PO assignment) |

Offline tooling (no SharePoint access needed):

- `tests/harness/xlsx_to_grid.py` exports a workbook as a `getValues()`-style grid.
- `tests/harness/po_tracker_harness.mjs` runs the script in Node against a grid.
- `tests/test_po_tracker_import.py` covers synthetic rules, the read-only guard,
  and real snapshots (skipped when the gitignored samples are absent).
- Strict type check: `npx -y -p typescript@5 tsc -p tests/harness/tsconfig.json`.

Script output schema `PO-TRACKER-IMPORT-2` adds a `rowHash` per line and a
stable `exceptionKey` per exception so the flow can upsert without duplicates.

### ERP Procurement Import flow (PO Trackers, invoices, and RFQs → ERP lists)

A separate scheduled flow ("ERP Procurement Import", daily 06:00 Central)
built by `tools/build_procurement_import_flow.py` from the exported starter
`ERPPOTracker_*.zip`. The builder keeps the starter's flow identity, so the
output `ERP_Procurement_Import_v<version>.zip` imports as **Update**.
`Flow3_ProcurementImport.definition.json` is the reviewed snapshot. The
builder also generates **`ERP Procurement.ps1`**, a self-contained PowerShell
builder like the Flow 1/Flow 2 files: run it, pick the exported starter zip, and
it writes the import zip next to it.

The flow discovers projects under Systems Integration Projects →
`600000 Projects` on every run. It selects immediate folders whose names start
with a six-digit project number, then checks for `Procurement/PO Tracker` and
at least one `PO Tracker*.xlsx` file. It also queries the `600000 Projects`
library for PDF and Excel files recursively under each project's folder; the
query is scoped by the SharePoint `FileDirRef` path, not just the project root.
For this phase, candidate names/types are:

- **PO:** PDF/Excel filenames beginning with `PO`, or files under `PO`,
  `Purchase Order`, or `Purchase Orders` folders.
- **Invoice:** PDF/Excel filenames beginning with `Invoice` or `Inv` (excluding
  `Inventory`), or files under folders whose path contains `Invoice` or a
  folder name beginning with `Inv`.
- **RFQ:** PDF/Excel filenames beginning with `RFQ` or `Request for
  Quotation`, or files under folders whose path contains `RFQ` or `Request
  for Quotation`.

Recognized file extensions are `.pdf`, `.xls`, `.xlsx`, and `.xlsm`.
Classification cues that match exactly one type are marked
`CLASSIFIED_BY_FILENAME_OR_FOLDER`; conflicting cues are retained as
`REVIEW_REQUIRED` rather than guessed. This is a filename/path heuristic, not
business verification; naming conventions and samples need review during the
controlled run. The flow no longer depends on a hard-coded project list.

Projects without a matching PO Tracker folder or workbook are skipped and
receive an **ERP Import Runs** row with status `SKIPPED_NO_TRACKER`; these do
not make the tracker import fail. Recursively discovered PO, invoice, and RFQ
PDF/Excel files are recorded in **ERP Procurement Documents**, keyed by project
number and SharePoint file `UniqueId`, with candidate type, classification
status, filename, file extension, source path, and modified time. If a matching
candidate lacks a `UniqueId`, that project's document inventory fails
explicitly rather than silently dropping the file. This is metadata-only: the
flow does not read PDF contents, OCR documents, or interpret invoice/RFQ
workbooks. Source folders and files are read-only; source documents are not
copied to staging. Existing inventory rows are marked inactive if the
corresponding file disappears; no source or ERP row is deleted.

#### Project parts and ordered-item register

**ERP PO Lines** is the current per-project ordered-item register, populated
from recognized PO Tracker rows. A row represents a tracker line, including
material lines and charge lines where present. Available tracker values include
PO and line status, PO number/date, part number, item description, system,
ordered/received/backordered quantity, unit of measure, unit price, line total,
currency, supplier, due/received dates, GR number, comments, stores shelf, HS
code, ECCN, and country of origin. Parsed values retain raw date text where
normalization is uncertain, and tracker validation findings go to
**ERP Import Exceptions**.

This provides the requested parts/status/cost detail **for the lines present
in successfully imported trackers**; it does not yet prove an exhaustive
project-wide parts register. Completeness depends on each project having a
current and correctly structured tracker, successful parsing, and review of
import exceptions. Direct PO PDFs and per-PO Excel workbooks are currently
indexed as documents only: their line items are not added to ERP PO Lines.
Invoice/RFQ contents likewise do not alter ordered quantities or costs.
Reconcile tracker PO/line counts against source documents before treating this
as a complete or finance-authoritative parts ledger.

Project and document indexing run sequentially, and the trigger permits only
one active run to avoid competing upserts. Missing trackers are logged
as skips, while failures to inventory a project's procurement documents are
logged as failed document-index runs and do not prevent other projects from being
processed. If the SharePoint project-root folder listing or a project's
recursive file query returns 5,000 or more items, that step fails explicitly
rather than silently using a possibly truncated result. Projects with more
than 4,999 descendant files therefore need a verified paging strategy before
they can be fully inventoried. SharePoint permissions, `FileDirRef` filtering,
connector behavior, and discovered project/file counts still require a
controlled live run.

Content extraction from the newly indexed documents is deliberately deferred.
The currently confirmed tools (SharePoint, Power Automate, and Office Scripts)
do not provide PDF OCR, and the per-PO Excel files may not share a known
layout. A later extraction phase needs an approved OCR/document-processing
service and representative PDF and workbook samples. The requested invoice candidates are invoice number,
supplier, invoice/due dates, PO number, currency, subtotal/tax/total, and line
items; RFQ candidates are RFQ number, buyer/requester, issue/response-due
dates, supplier/recipients, PO/project number, currency, and requested line
items. Extracted values should remain review candidates until a person checks
them; no automatic ERP posting is in scope.

For each discovered project with a tracker:

1. Read-only `GET` of the project's PO Tracker folder; pick the newest
   `PO Tracker*.xlsx`.
2. Copy it into **ERP Staging** on Houston Operations ERP (replace). The
   project file is only read.
3. Run the "ERP PO Tracker Import" Office Script on the staging copy and reject
   the result unless schema is v2, lines > 0, and the project number matches.
4. Upsert **ERP PO Lines** (Title = line key, change detection by RowHash).
   Lines that vanish are set Active = No — never deleted — and only when no more
   than max(25, 25% of existing) vanish at once; otherwise the run is logged
   `SUCCEEDED_DEACTIVATION_SKIPPED`.
5. Upsert **ERP Import Exceptions** (Title = exception key); findings that
   disappear are closed (Open = No).
6. Write one **ERP Import Runs** row with counts. A failing project writes a
   `FAILED` row with the failed steps, the other projects continue, and the run
   ends Failed with `PROJECT_PO_INGESTION_FAILED`.

The ERP PO Lines, ERP Procurement Documents, ERP Import Exceptions, and ERP
Import Runs lists and their columns are created on first run if missing. Known
limit: a project with 5,000+ existing PO lines or document metadata rows stops
until paging is added. Tests: `tests/test_flow3_procurement_import.py`; the
source-protection test also covers this flow (tracker staging copies and
Office Script runs must target the ERP site).

## HOU ERP — proposed lists and data

The following are requested capabilities, not completed schemas. Do not
create these lists or automate them until the business fields, owners, data
sources, permissions, retention, and validation rules are confirmed.

| Proposed HOU ERP data area | Requested outcome | Information needed before implementation |
|---|---|---|
| **Bids** | A list and schema for bids. | Define bid identity, project/customer/vendor links, lifecycle/status, required fields, source of truth, and who maintains it. |
| **Invoices** | A list and schema for invoices. | Confirm finance source, invoice identity, project/vendor relationships, approval/payment states, currency, access restrictions, and whether this is an index or financial system of record. |
| **Work Orders** | A list and schema for work orders. | Define work-order lifecycle, responsible team, project/equipment links, status, and authoritative source. |
| **Shipping** | A list and schema for shipping records. | Define shipment identity, carrier/tracking data, destinations, status, and source systems. |
| **Receiving** | A list and schema for receiving records. | Define receipt identity, expected-vs-actual quantities/dates, source of projected dates, and relationship to purchase orders and shipping. |
| **Project Expenses (summary)** | Cumulative expense total for each project. | Identify the authoritative transaction source, accounting rules, currency/tax treatment, project key, update frequency, and reconciliation owner. Prefer deriving totals from approved transaction records rather than manually maintaining competing totals. |
| **Employee Expense Transactions** | Itemized transactions by employee, if possible. | Confirm data availability, permissions, privacy/retention requirements, approval status, employee/project identifiers, and finance-system ownership. Keep employee-level detail restricted. |
| **Employees** | Employee list based on the organization chart. | Obtain the current authorized org chart, stable employee IDs, HR data owner, access/visibility rules, update cadence, and which fields may be stored. Do not infer employee records from names alone. |

Existing project notes mention ERP Projects, ERP Requisitions, ERP Source
Documents, ERP Intake Log, and an existing ERP Material Demand Lines list.
That historical reference does not establish their current contents,
permissions, or schemas; verify before relying on them.

## Calendars and scheduling

Requested calendar capabilities:

- Project updates
- Project meetings
- Customer/vendor meetings
- PTO/time off for Houston/USA personnel
- Technical training
- Projected receiving dates

Before creating or connecting calendars, confirm whether these should be
separate calendars or categories in a shared calendar; identify owners,
attendees, time zone, visibility, source of truth, and update rules. PTO and
employee schedules require privacy and access review. Projected receiving
dates need an authoritative source and must be distinguished from confirmed
receipt dates.

**Status: requirements/access not yet confirmed; no calendar flows should be
built yet.**

## Flow 4 - manual ERP reporting (v1.2.0 weekly report library)

`ERP Reporting.ps1` is a self-contained Windows PowerShell 5.1+ builder.
It accepts the exported **ERP Reporting** starter, adds the reporting actions
and the existing ERP SharePoint connection resources, and produces
`ERP_Reporting_v1.2.0.zip`. Python is not needed on the operator's workstation.
The generated definition is `Flow4_Reporting.definition.json`; the generator
is `tools/build_reporting_flow.py`.

v1.0.1 fixed case-insensitive action-name collisions rejected during import;
the builder checks global trigger/action-name uniqueness before packaging.
v1.0.2 replaced background-color bars and grouped repeated findings.

v1.1.0 was the production presentation redesign. v1.2.0 organizes ERP Reports
into one folder per ISO reporting week (Monday-Sunday, Houston date) so that
future Financial, Engineering, and Logistics reports can sit beside the
Operations Report:

```text
ERP Reports/
  2026-W42 (12 Oct - 18 Oct)/
    Operations Report - 2026-W42.pdf        <- latest run in the week
    JSON/
      Operations-Snapshot-20261016-171330.json   <- every run is kept
  _System/
    ERP-Reporting-Baseline-v1.json          <- comparison baseline (do not edit)
```

Names use plain hyphens (no en dashes) so SharePoint URLs stay unambiguous.
Rerunning in the same week replaces the week's PDF: the previous PDF goes to
the site recycle bin (recoverable) and the new one takes its name. The flow
creates the week, `JSON`, and `_System` folders when missing. The first v1.2.0
run reads a v1.1 baseline left in the library root, then publishes the new
baseline to `_System`; after that succeeds, the root baseline and the older
root-level `ERP-Report-*` files can be deleted or moved manually. The baseline
schema is unchanged. The report masthead and audit table show the reporting
week. The report is a themed, letter-size document in this order:

1. **Operations summary** - masthead, six KPI tiles, a *Requires attention*
   table with recommended actions, committed spend by currency (all projects),
   top-10 vendors per currency, and a changes summary.
2. **Data coverage** - every ERP source (CONNECTED / NOT CONNECTED, record
   counts) and every indexed project with PO Tracker import status.
3. **One section per project with PO lines or findings** (requisition-only
   projects are listed in Appendix C; empty projects appear only in coverage) - KPI tiles,
   commitments by currency, top-12 vendor bar tables per currency with an
   *Other vendors* roll-up and totals, PO line status bars, the 12 priority
   outstanding lines (overdue first, with days overdue), and findings grouped by
   severity and code (most records first, with an example message).
4. **Changes since previous report** by source.
5. **Appendices** - A: outstanding material lines by due date, then PO (first 500 per
   project); B: complete vendor commitment register by currency; C:
   requisition register; D: change detail (first 100 per category).
6. **Definitions and audit** - term definitions, report ID, capture window,
   Houston report date, reporting week, comparison baseline, builder version, and limitations.

Bars are CSS border bars (rendered reliably by the OneDrive converter) showing
each vendor's share of its currency total or each status's share of active
lines; numbers stay authoritative and credits get no bar. Due dates are read as
calendar dates in the ERP site time zone (Flow 3's noon-UTC stamps and
Houston-midnight values both resolve to the intended day) and compared with the
Houston report date; a line without a due date is never overdue and sorts last. Unknown values
are shown as *(Vendor not recorded)*, *(Currency not recorded)*, *Not recorded*
or *Unknown*, never inferred. All user text is HTML-escaped and long text is
clipped with an ellipsis.

### Build and import

1. Download `ERP Reporting.ps1` and keep the original ERP Reporting export.
2. On Trey's workstation, run:

   ```powershell
   Set-ExecutionPolicy -Scope Process Bypass
   & "C:\Users\TreyAnderson\OneDrive - Nessco Group\Desktop\ERP Reporting.ps1"
   ```

3. Select `ERPReporting_20261016160410.zip` in the file picker. The output ZIP
   is saved beside the selected export. Optional explicit parameters:
   `-StarterPackage <export.zip> -OutputPath <new-package.zip>`.
   A re-export of this reporting flow is also supported. Another ERP flow
   is deliberately rejected to prevent updating the wrong automation.
4. Import the generated ZIP into Power Automate as **Update** for **ERP
   Reporting**, selecting the company **OneDrive for Business** and
   **SharePoint** connections. Do not update Live Intake, Reconciliation, or
   Procurement Import.
5. Confirm these existing destinations and connection permissions:
   - Company OneDrive: `/ERP Report Staging`
   - Houston Operations ERP SharePoint site: `/ERP Reports` (week, `JSON`, and
     `_System` subfolders are created by the flow)
   - Read access to the ERP lists; write access only to report destinations.
6. Save and run manually. No email actions or recurrence trigger are included.

OneDrive for Business is a standard connector. Its native **Convert file**
action converts staged HTML to PDF; the flow waits 20 seconds after creating
the HTML and applies exponential retries. Actual licensing, tenant policies,
conversion behavior, PDF layout, and live list contracts still require a
tenant test; local package tests do not establish runtime success.
The user confirmed a successful v1.0.1 live run through PDF save, snapshot
archive, and baseline publication on October 16, 2026. Its exported PDF
exposed missing background bars and repetitive findings. v1.1.0 was rendered
locally in headless Chromium from the offline simulator output; the live
v1.1.0 PDF (run 17:13) then drove the due-date, findings-grouping, and
appendix-ordering fixes. On October 16, 2026 the user confirmed a successful
v1.2.0 live run: the flow created `_System` and `2026-W42 (12 Oct - 18 Oct)`,
published `Operations Report - 2026-W42.pdf`, archived the snapshot in `JSON/`,
and migrated the baseline from the library root to `_System`. A same-week
rerun (recycle and replace of the weekly PDF) is still to be observed live.

### Report content and interpretation

- All projects currently indexed in **ERP Projects**, with project-specific
  vendor/currency commitment tables, vendor bars, and line-status charts.
- Commitments include only active, importable lines with a PO number and
  non-null total, excluding cancelled line/PO statuses. Zero and negative
  values remain valid. Currencies are never combined or converted; missing
  vendors/currencies remain explicit groups. Distinct PO counts are per
  vendor/currency group, not additive company-wide PO counts.
- Outstanding placed material lines: OPEN, PARTIALLY_RECEIVED, BACKORDERED;
  cancelled POs and charges are excluded. Missing received/ordered quantities
  remain *Not recorded*/*Unknown*, not inferred zero. Remaining quantities are
  per line/unit and floored at zero.
- Requisition identities/project assignments, open import findings, source
  coverage, and latest **PO Tracker** import status/date per project.
  Procurement document-inventory runs do not establish PO-line freshness.
- A latest PO Tracker run older than 36 hours or not SUCCEEDED warns that
  data may be stale/incomplete. This is a report warning threshold, not a
  change to intake/import schedules. Reconciliation health remains **NOT
  VERIFIED** while its reported failures are unresolved.
- Material-demand register count only: its quantity/project/fulfilment schema
  is not yet verified. Production, milestones, invoices, actual costs, and
  assigned personnel are explicitly **NOT CONNECTED**, not fabricated.
  Commitments are not actual expenditure, P&L, or verified paid cost.
- Active PO lines with no indexed project are counted and excluded from
  project totals. Missing optional lists are labelled NOT CONNECTED. A
  missing Projects list, incompatible field contract, unreadable source,
  duplicate/empty project number, or incomplete source read fails the run.

### Snapshots, publication, and limits

The first successful report establishes a comparison baseline. Later reports
show added/changed/removed ERP record keys and counts against the previous
completed report, only for sources connected in both captures. The report
does not calculate financial variances or present a full field-level diff.
PO comparison uses stable business fields/row hashes rather than ingestion
write timestamps; requisitions compare title/project lookup; demand uses
Title/Modified metadata and may therefore change on a metadata-only update.
Import-run history itself is not a business-record change.

Each run writes staged HTML in company OneDrive, then saves the PDF under a
run-unique pending name in the week folder, recycles any earlier PDF for that
week, and renames the new PDF to `Operations Report - <week>.pdf`. It then
archives the JSON snapshot in the week's `JSON` folder. Only after the PDF has
a valid binary PDF signature and both archives are saved does it overwrite
`_System/ERP-Reporting-Baseline-v1.json`. If a run fails after the save, a
`... - run <timestamp>.pdf` file may remain in the week folder; it is a
candidate, not the published report. A malformed/version-mismatched baseline
fails explicitly rather than silently resetting comparison history. Check
that the flow run and **Publish Baseline** succeeded before treating the PDF
as completed; earlier files from a failed run are candidates. Cloud writes
are not transactional: if publication times out, inspect the baseline's
report ID and run history before retrying. Never manually edit the baseline.

Reads are sequential ID-keyset pages (1,000 rows/page, at most 60 pages per
source, one hour per pagination loop); a full last page at the limit fails
rather than silently truncating. Capture start/end are shown because ERP
ingestion can continue during the read: this is not a transactional snapshot.
The PDF shows 12 priority outstanding lines per project section and the first
500 per project in Appendix A, and 100 entries per change category, all
explicitly labelled; requisitions and the vendor register are complete. Findings
summaries include every group and count across all open findings;
source counts and aggregate totals still use complete reads. Full tracked
states are retained in the JSON snapshot. HTML over 1,500,000 characters
fails before conversion as a conservative application guard, not a guarantee
of the converter's service limits. Very large reports may require a later
split-report design.

No source-site access, ERP list writes, Office Scripts, external renderers,
email, file deletion, or changes to Flow 1/2/3 are included. Report HTML,
PDFs, and JSON snapshots contain operational information: restrict both
destinations to authorized readers. Staging/archive retention is manual in
this release; files accumulate and no cleanup policy is assumed.

`tests/harness/flow4_simulator.py` executes the generated definition offline
against `tests/harness/flow4_fixture.py` (mocked SharePoint/OneDrive). The
Flow 4 tests run it twice - first report, then a compared report - and check
writes, section order, escaping, change counts, and baseline publication. It
is a contract harness, not a Power Automate runtime.

### Controlled runtime acceptance

1. First run: confirm PDF opens correctly, per-currency/vendor totals match a
   small verified ERP sample, and source gaps/freshness warnings are visible.
2. Second run without business-data changes: expect no tracked changes,
   except demand metadata changes if its Modified timestamps were touched.
3. On a controlled ERP test record, verify addition, business-field update,
   and removal/inactivation comparison. Inactive PO lines are tracked state
   changes, not deleted records, and are excluded from commitment totals.
4. In a test copy, verify conversion/destination failure cannot advance the
   baseline before the PDF and archive succeed; review candidate artifacts.
5. Keep manual-only until these pass. Weekly scheduling is a separate change.

Local validation:

```text
python tools/build_reporting_flow.py
python -m unittest discover -s tests -p test_flow4_reporting.py -v
python -m unittest discover -s tests -p test_source_protection.py -v
```

## Charts and reporting

### Houston office production Gantt

Requested production stages:

1. Parts received
2. Rack assembly
3. Parts integration
4. System commission and test
5. FAT test
6. SAT test
7. Ship out to customer/site

The Gantt should include milestone percentages, but the percentage values,
stage entry/exit criteria, parallel-work rules, date source, ownership, and
handling of rework are not yet defined. Do not invent percentages or calculate
progress from stage names alone. Confirm whether stages are sequential and
how partial completion is measured.

### Financial and pipeline reporting

Requested reporting:

- Project P&L chart per project
- Nessco P&L month to month
- Nessco P&L quarter to quarter
- Nessco P&L year to date
- Nessco P&L over five years
- Incoming RFQs versus incoming POs

These reports require authorized, reliable financial and sales data. Confirm
the source system, definitions of revenue/cost/margin and RFQ/PO, project
mapping, accounting calendar, currency conversion, refresh cadence, and
audience permissions. Do not calculate or publish P&L from incomplete
SharePoint indexes or mix currencies without approved rules.

**Status: reporting requirements and source access not yet confirmed; no
financial chart should be treated as authoritative until reconciled to the
approved source of truth.**

## HOU OPS and regional email-to-ticket intake

Requested separate incoming-email ticket flows for:

- HOU OPS
- Houston ERP
- Dubai
- UK / Aberdeen

Before building each flow, confirm access to the mailbox or shared mailbox,
the actual ticket system (or approval to create/use one), routing and
assignment rules, ticket fields and identifiers, attachment handling,
duplicate detection, privacy/retention requirements, response/notification
rules, and regional ownership/time zones. Confirm the distinction between
HOU OPS and HOU ERP mailboxes so tickets are routed to the correct team.

Do not assume mailbox access or select a ticket platform without approval.
Build each region only when its own requirements and access are verified;
pause that region otherwise.

**Status: requested, not yet specified enough to implement.**

## Change control and readiness gates

For each new flow or significant modification:

1. **Requirements:** document the business outcome, scope, owner, exceptions,
   and acceptance criteria.
2. **Access:** verify the operator/service connection can read each source
   and write only the approved destination.
3. **Data contract:** verify list/mailbox schemas, internal names, types,
   required fields, unique constraints, and authoritative data owners.
4. **Safety review:** confirm source read-only behavior, destination boundary,
   privacy/retention, duplicate behavior, and failure reporting.
5. **Build and static checks:** run applicable syntax, schema-contract,
   action-count, nesting, run-after, and regression checks.
6. **Controlled runtime test:** test representative success, duplicate,
   invalid-input, permission, and failure cases with a bounded source.
7. **Operational approval:** confirm owners, monitoring, recovery, and
   rollback before broad enablement.

If a gate depends on unavailable information or permissions, record the
blocker and stop that work. Do not compensate by guessing, broadening
permissions, or silently falling back to a different data source.

## Open item

The latest request ended with “I also wanted to add this in but havent done it
yet..” but did not include the item to add. It is intentionally left
unspecified here rather than inferred. Add it to this whitepaper when its
requirements are provided.

## Work log

A running record of delivered work and live status. Add a dated entry for each
release or live confirmation; keep the detailed behavior in the flow sections
above.

### Current status (October 16, 2026)

| Flow | Release | Live status |
|---|---|---|
| Flow 1 - ERP Live Intake | v1.0.7A | Passing. Protected; not modified by later work. |
| Flow 2 - ERP Reconciliation | R14 v0.3.1 resumable backfill (nightly, 50 files) | Fixed and packaged; **kept turned off** until intake cleanup and sorters are tested. Report shows its health as NOT VERIFIED. |
| Flow 3 - ERP Procurement Import | v1.3.0 | Live. Imports PO Trackers and indexes procurement documents (metadata only). |
| Flow 4 - ERP Reporting | v1.2.0 | Live run confirmed. Manual only, no email, weekly folder library. |

### Entries

- **October 13-15, 2026 - Flow 2 reconciliation.** Built discovery parity with
  Live Intake, then bounded write pilots (R10 25 records, R11 100, R12
  1,000 cap). R13 added a resumable ID-bookmark backfill of SI Projects
  history into the four ERP lists; it ran live and was set to hourly.
- **October 15, 2026 - Procurement data.** Built the read-only PO Tracker
  Office Script importer (schema `PO-TRACKER-IMPORT-2`) with a workbook test
  harness, then Flow 3 **ERP Procurement Import** and its `ERP Procurement.ps1`
  builder. Through v1.3.0 it discovers all project folders, imports tracker
  lines into ERP PO Lines with exceptions and run history, and indexes PO,
  invoice, and RFQ files in ERP Procurement Documents. Source project files
  remain read-only.
- **Through October 16, 2026 - Business case.** Houston ERP business case revised
  through Rev7.
- **October 16, 2026 - Flow 4 ERP Reporting v1.0.0-v1.0.2.** Manual PDF report
  from the ERP lists via OneDrive HTML-to-PDF conversion, saved to ERP Reports
  with a JSON snapshot and comparison baseline. v1.0.1 fixed case-insensitive
  duplicate action names rejected on import and ran live; v1.0.2 replaced
  background-color bars and grouped repeated findings.
- **October 16, 2026 - Flow 4 v1.1.0.** Production presentation redesign
  (themed letter-size layout, KPI tiles, vendor/status bar tables, appendices,
  definitions and audit). Hardened against the live PDF: Houston-time due
  dates for Flow 3's noon-UTC values, Charge label, blank-unit dash,
  requisition-only projects moved to Appendix C, findings grouped by severity
  and code, Appendix A ordered by due date then PO (500 lines per project).
- **October 16, 2026 - Flow 4 v1.2.0.** One folder per ISO week
  (`2026-W42 (12 Oct - 18 Oct)`) containing `Operations Report - <week>.pdf`
  (latest run replaces it; the previous PDF goes to the recycle bin) and a
  `JSON/` folder with every run's snapshot. Baseline moved to `_System/` with
  automatic migration from the library root. Layout leaves room for future
  Financial, Engineering, and Logistics reports. Live run confirmed.
- **October 16, 2026 - Flow 2 R14 (v0.3.1).** Diagnosed the R13 failures:
  hourly 200-file pages (about 9,000-10,600 actions each) exceeded the Office
  365 licence allowance of about 6,000 requests per day, the throttled run was
  cancelled after 23h45m while holding the lock, and the lock never expired.
  R14 runs nightly at 02:00 Central with 50 files, stores a timestamped lock
  that expires after 12 hours (the legacy lock is taken over automatically),
  and stops writing 180 minutes after the claim. Kept off to save the action
  allowance for the other flows.

### Next

1. Clean up intake (Live Intake and Flow 3 data quality: vendor-name variants,
   missing units and currencies, open import findings).
2. Build internal sorters (scope and rules to be defined before building).
3. Turn Flow 2 R14 back on once the other flows are tested and their daily
   action use is known.
4. Revise Flow 4 to report the sorted data and data-quality measures.
