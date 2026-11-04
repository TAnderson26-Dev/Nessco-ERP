# Nessco ERP Hub

## Workspace folders

- [mockups/](./mockups/ERP_Command_Center_Mockup_v2.html): linked UI review pages and
  `ERP_Mockup_Index.json`. Start with the landing (Command Center) mockup.
- `packages/releases/`: generated import ZIPs and the
  [v1.1.10 base-UI review bundle](./packages/releases/ERP_Mockup_Review_v1.1.10.zip). Only the
  latest revision of each package stays here.
- `packages/archive/`: superseded revisions. Do not import them; some are still
  Update donors or test fixtures.
- [packages/checklist.md](./packages/checklist.md): fixes still owed on each
  current release, and the archive log. When a fix version is built, move the
  version it supersedes to `packages/archive/` in the same change
  (`python3 -m unittest tests.test_release_folder` checks this).
- `packages/exports/`: retained live-flow exports, starters, inventories and
  uploaded evidence ZIPs. Preserve these as build/recovery inputs.
- `powershell/`: standalone PowerShell builders and Windows launchers.
- `docs/`: requirements and design records, including the
  [ERP Diagnostic Engine requirements](./docs/ERP_Diagnostic_Engine_Requirements.md),
  [design](./docs/ERP_Diagnostic_Engine_Design.md) and
  [manual capture checklist](./docs/ERP_Diagnostic_Manual_Capture.md).
- [ERROR LOG.md](./ERROR%20LOG.md): failed package revisions and diagnostic
  defects, with Prevention rules to check before every build.
- `tools/diag/`: offline Diagnostic Engine (Release 0), run as
  `python -m tools.diag <command>`; `python -m tools.diag pipeline` maps the
  whole flow chain ([docs/ERP_Pipeline_Map.md](./docs/ERP_Pipeline_Map.md)).
  `python -m tools.diag health <zip> [<zip> ...]` analyzes an ERP Health Check
  export; several Part exports of one site are merged.
- `tools/build_health_check_flow.py`: builds the ERP Health Check flow
  (`ERP_Health_Check_v1.1.2.zip`; Windows installer
  `powershell/ERP Health Check.ps1`). Since v1.1.1 it also copies the newest PO
  Tracker workbooks (GET only) so `tools/diag/procurement.py` can check them.
  v1.1.2 adds the Part (`ALL`/`ERP`/`SOURCE`) and source-library inputs, so a
  budget-stopped run can be resumed.
- `tools/build_flow_inventory_flow.py`: builds the read-only ERP Flow Inventory
  flow (`ERP_Flow_Inventory_v1.0.1.zip`; Windows installer
  `powershell/ERP Flow Inventory.ps1`). `python -m tools.diag health <health zip>
  <flows zip>` analyzes both exports together (`tools/diag/flows.py`).

ZIP filenames are unchanged. Historical instructions may mention only the
basename; use the corresponding folder above. ZIPs remain ignored by Git
because they may contain private data or connection metadata. The mockup builder
writes to `mockups/` and `packages/releases/`; repository Python package builders
use the organized package paths. Standalone PowerShell builders are generated
to `powershell/`; downloaded Windows builders retain their file-picker/explicit-
output behavior.

## Purpose

Build a controlled, SharePoint- and Microsoft 365-based ERP hub for Nessco
project information and operations. The design uses SharePoint and Power
Automate because local software, middleware, connectors, and workstation
changes may be restricted by the IT provider.

The current deployment is a **parallel pilot**: read existing project operations
without changing them, populate ERP-owned records in Houston Operations ERP,
and compare coverage, accuracy, processing time and exceptions against the
existing process. No source migration, write-back or production cutover is
authorized. Destination test data may be reset later only under an explicitly
scoped reset; no wipe is currently requested.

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
| **Houston Operations ERP (HOU ERP)** | Parallel-pilot destination: business records, staging, mappings, source-document indexes, intake logging, exceptions and reconciliation support. | Approved pilot writers target ERP-owned structures here; approval is not evidence that every writer is implemented. |
| **Houston Operations (HOU OPS)** | Production ERP and operational system of record. | Flow 1 must not write to this site. Any future production writer needs its own approved scope and validation. |
| **Upstream source sites** | Existing project and operational documents. | Read-only to these automations. |
| **Dubai and UK/Aberdeen email sources** | Future ticket intake, if authorized and technically accessible. | Mailbox ownership, permissions, retention, and routing remain to be confirmed. |

The user's access to HOU ERP does not imply access to HOU OPS, employee data,
financial systems, or regional mailboxes. Confirm permissions for every
proposed source and destination before implementation.

## Current operational snapshot - October 21, 2026

This snapshot, the October 21 ingestion priority, the Next list and latest work-log entries
take precedence over historical handoffs and build/deployment instructions.
Prepared builds, successful imports and accepted live behavior are different milestones.
Reviewed against the available conversation/checkpoint history and repository
on October 21. Counts below are dated observations, not a new live-site query.
Later October 20 facelift observations recorded in this README are retained;
the accessible main-chat transcript does not include that separate conversation,
so its final restoration/import outcome must not be inferred.

| Component | Latest prepared build | Confirmed state / next gate |
|---|---|---|
| Live Intake | Paired v1.1.1 previously confirmed; processor handoff v1.2.0 supplied for update | User confirmed the earlier 13 imports and a successful 600000 hotfix run. v1.2.0 rollout is underway and adds durable processing requests; a complete per-library v1.2.0 import/enabled-state checklist and populated-queue acceptance are still required. |
| Reconciliation | Imported paired v1.1.1; queued v1.2.0 prepared | User confirmed import. Manual-first, independent 50-item cursors, non-expiring owners. v1.2.0 enqueues the same requests as Live, including protected completed-event replays; current tenant page/output acceptance remains separate. **Keep reconciliation recurrence OFF.** |
| Document processors | Audited/repaired v1.2.0; Setup and Dispatch live runs confirmed; Dispatch v1.2.1 imported and failed safely (ERR-0048) *(2026-11-02 correction: not proven write-free; ERR-0049)*; v1.2.2 fix built, not deployed | October 21 screenshots confirm Processors Setup succeeded through Processor Setup Complete, including business-schema/lookup validation, demand-key checks and staging folders. Corrected Dispatch imported and ran successfully with `selected: 0`: no PENDING/WAITING_CONTENT work was selected. This proves an empty run, not real-document processing or destination writes. |
| Procurement tracker branch | Existing live configured tracker importer, preserved by PDF merge | Successful Kaskida tracker run confirmed: 654 lines, 109 POs, zero errors; no row changes on that replay. Not evidence of all-project tracker discovery. |
| Procurement PDF branch | v1.0.6 current build; live acceptance pending | October 20 export proves all 51 staged PDFs have incorrect byte counts and binary-to-text corruption. v1.0.6 uses binary CreateFile/UpdateFile and checks stored length before publishing the manifest. Existing damaged jobs still need controlled recovery; successful cloud runs did not prove valid PDFs. |
| PDF Results | v1.2.0 queued-release update supplied | Adds fair bounded polling and retains evidence-only import. Earlier hourly success with zero reviews/lines was not evidence of extraction; v1.2.0 import and a successful live evidence import remain unconfirmed. Use the current release deployment order, not the historical v1.0.3/v1.0.6 instructions. |
| Workstation PDF/content worker | Existing worker; v1.2.0 worker-only update prepared | Original binary-upload cloud fixes did not require reinstalling the worker. New PR/invoice processing and Dubai support do require the bundled worker-only update, preserving its schedule/state. Successful live extraction/import remains unverified. |
| Reporting | v1.2.0 | Successful manual live run and weekly folders confirmed. Same-week replacement and remaining acceptance cases still need observation. |
| Broader procurement inventory | Standalone repository v1.3.0 | Built/tested locally; supplied live exports were older tracker-only flows. Do not claim v1.3 inventory is deployed or replace the merged live flow with it. |
| ERP site inventory | v1.0.0 manual collector | October 20 live run succeeded; returned export verified with COMPLETE.json, 201 JSON files, 33 catalog lists/libraries and 402 reported connector requests without retries. No cleanup or portal deployment performed. |
| ERP portal | v1.0.2 Deploy / Refresh / Maintenance | October 20 Deploy success is recorded after clearing the inactive v1.0.0 lock. Do not import another copy or rerun setup just to refresh charts. Successful Refresh and visual/access acceptance remain unconfirmed. |
| ERP site facelift / restore | v1.1.10 Facelift/Restore built locally, not imported. v1.1.8 Preflight passed; v1.1.8 Apply stopped part-way (ERR-0056) | **November 3, 15:05 UTC:** v1.1.10 replaces v1.1.9 (archived, never imported). It also treats every way SharePoint may spell an apostrophe as the same, and four privacy pages no longer have one (ERR-0056 open risk). Next: run Restore v1.1.10 with the v1.1.8 backup folder, then v1.1.10 Preflight and Apply. Do not rerun v1.1.8 or v1.1.9 or clear the lock. Current Restore supports v1.1.3–v1.1.10 backups, not v1.1.2. *Superseded November 3 14:20 status (v1.1.9):* **November 2–3:** the v1.1.8 Preflight passed with no site change (26 pages, 57 views). The v1.1.8 Apply then stopped at `Migrated_Canvas_Mismatch` on ERP-Overview.aspx after writes, because SharePoint added `;` to the hero image style. The site is partly changed and still locked by that run. v1.1.9 accepts that `;` on every inline style; Restore v1.1.9 accepts the v1.1.8 backup. Next: send the failure evidence, run Restore v1.1.9 with the v1.1.8 backup folder, then v1.1.9 Preflight and Apply. Do not rerun v1.1.8 or clear the lock. Current Restore supports v1.1.3–v1.1.9 backups, not v1.1.2. *Superseded November 2 18:07 status:* owner approved the v1.1.8 build, Description option B and the public hero for testing; next was preview review and Preflight only. Historical recovery: October 20 v1.1.2 partially wrote/published Overview and Document Control, then failed URL-encoding readback. v1.1.3 rejected omitted null Description/CustomFormatter; r1 stopped at page preflight without writes; an earlier r2 run restored Overview except Description, then stopped. **The rebuilt r2 succeeded; recovery is complete.** Keep r2 for that v1.1.2 backup. The first v1.1.7 Preflight stopped at editor-resaved Overview ownership without writes; rebuilt v1.1.7 recognized those original pages, but ERR-0052 later blocked its Apply. v1.1.7 and v1.1.8 are now archived. |

**Approved ingestion outcomes still awaiting acceptance:** all-library destination
coverage, controlled historical registration/backfill, prepared sample-grounded PR
demand and invoice processing, and validated PDF-to-ERP PO Lines reconciliation.
The last item is still unimplemented; PO PDFs currently produce review evidence.
These remain required pilot outcomes, not excluded because they use processors.

**Other unfinished work:** seven-area internal sorters,
historical ERP-record link/category repair, and the proposed calendars,
finance/production integrations and regional ticket flows. The approved
automation policy is validated/unambiguous writes with conflicts held for
review, not indiscriminate financial posting.

### What the intake and processors accomplish

In plain terms, the pilot now has a built path from project documents to usable
ERP records: source file -> intake -> processing queue -> dispatcher -> the
appropriate processor -> business records or a visible review/failure outcome.

- **Intake** identifies the project/document, records source provenance and queues
  work. It is a receipt, not proof that business records were populated.
- **Supported PR Excel files** can populate Requisitions and Material Demand:
  requested items, quantities, units and part information.
- **PO Tracker Excel files** feed the existing purchasing-line importer,
  including the tracker's ordering/receiving information.
- **Supported issued invoice PDFs** can enrich empty unverified registrations
  with invoice identity, dates, currency and reconciled net/tax/gross values.
- **PO PDFs** produce review evidence only; automatic PDF-to-PO Lines publication
  is not implemented. Other supported classification paths register document
  metadata without claiming business-content extraction.
- Duplicate checks, explicit source/version checks and conflict holds protect
  existing work. These flows do not approve purchases, pay invoices or post
  accounting transactions. Upstream project files remain read-only.
- Connected ERP lists/views can show the resulting records. Dashboard summaries
  still use the separate Portal Refresh flow; intake does not populate every
  portal module or automatically refresh its charts.

**Confirmed live milestone:** Processors Setup completed and Dispatch completed
an empty run. **Next acceptance milestone:** a real queued document reaches the
correct destination records, then replays without duplicates or lost human edits.
Importing watchers does not automatically enqueue all historical documents.

### Reconciliation: existing coverage and the remaining gap

The existing manual Reconciliation flow discovers eligible source files in
bounded batches and sends them through the same intake/processor contracts.
It resumes from per-library checkpoints; it does not automatically rescan
previously traversed IDs or repair every existing ERP record.
*(2026-11-02: v1.2.0 reconciles only the one library picked by hand, and ten
libraries never started; ERR-0047. v1.2.2, built but not deployed, adds an
AUTO rotation across all 13. See "Reconciliation v1.2.2".)*

The tracker importer has its own update and guarded vanished-line deactivation
behavior. PR/invoice processors instead hold conflicting existing values;
removed PR lines require review rather than deletion or false completion.
FAILED requests and abandoned owned requests require scoped recovery, not an
automatic bulk reset. Portal Refresh addresses stale dashboard summaries only,
not incorrect or missing source-derived records.

**Still to build:** a bounded ERP data-reconciliation capability that compares
pilot records with their authoritative source/version, reports missing,
outdated, conflicting and potentially orphaned records, and requeues safe
scoped work through existing processors. Its repair policy must preserve
approvals, receiving/status fields and human edits, hold uncertain changes for
review, and record checks/repairs without deleting records or resetting source
events/cursors. This is separate from source-file discovery and is not deployed.

## Target architecture

### October 21 ingestion priority and approved expansion

The consolidated [ERP schema reference](./schema/ERP_Schema_Reference.md) replaces the
older pasted Flow Schema notes. It covers the October 20 existing-list inventory,
21 portal list contracts, PDF structures and the source-library mapping below.
It distinguishes historical readback from builder-defined contracts; a fresh
post-deployment inventory is still required to certify the live schema.

Ingestion work takes priority over presentation recovery. The user selected:

- **Live coverage:** all numbered project document libraries on
  Systems Integration Projects, including Dubai; exclude non-project and
  hidden/system libraries. This is not all SharePoint sites or every library.
- **Invoice registration:** register indexed invoice documents in ERP Invoices
  with source identity/link and explicit unverified/document-index status.
  Leave unverified amounts, payment and approval fields blank. A classified
  source document is not a validated accounting transaction.

- **End-to-end population:** the approved fix includes supported PR contents
  populating Requisition headers and Material Demand Lines, tracker PO Lines
  updates, and validated-auto PDF-to-PO Lines reconciliation with conflicts
  held for review and tracker receiving/status information preserved. These
  are required downstream outcomes, not excluded merely because processing
  belongs in a separate flow. New/changed documents and controlled historical
  backfill must use consistent identities and processing rules. Indexing
  success must not imply successful business-record population.
- **Controlled test environment:** on October 21 the user confirmed ERP
  destination data is test data and may be reset for prototype/pilot or
  production launch. Prefer straightforward, testable population paths over
  unnecessary approval gates or production-only ceremony. This is not an
  instruction to wipe anything now. Any reset needs explicit scope and
  authorization; source project libraries remain strictly read-only.
  Preserve duplicate prevention, source provenance, truthful validation/status
  reporting, visible failures and bounded request use. Do not fabricate
  financial data or trigger real payment/approval activity.
- **Parallel pilot, not a source migration:** the user explicitly reaffirmed
  that existing project operations must remain unchanged while ERP runs
  alongside them for comparison. No source file, folder, metadata, schema,
  permissions or project workflow changes; no write-back to source trackers.
  Retain provenance and distinguish extracted evidence from validated ERP
  records so completeness, accuracy, processing time and exceptions can be
  compared against the existing process. No cutover is authorized.
- **Source-user attribution:** requested October 21 for Intake Log. Capture
  the source item's observed Modified By identity, not the flow connection
  account or ERP Created By. Preserve the source Modified timestamp and distinguish
  live-trigger evidence from reconciliation-read evidence. Reconciliation cannot
  reconstruct who caused a past trigger from the current Editor alone. Missing
  attribution must be explicit; service-account edits must not be attributed to
  a guessed human. Imported paired v1.1.1 includes these observed-editor
  snapshots; all-library value acceptance remains pending.

These are approved requirements, **not yet fully implemented or deployed**. The
imported paired v1.1.1 increment implements metadata/identity, attribution
and invoice document registration. Prepared v1.2.0 adds the processors described
below; PDF-to-PO Lines remains incomplete. A fresh
saved Live Intake v1.0.8 export was supplied on October 21 as
`samples/Liveintakeexport-v1.0.8_20261021124518.zip`. Preserve its live edits,
trigger configuration and connections; obtain another export if the live flow
has changed since then. The Portal builder is not that export.

On October 21 the user supplied these 13 source-library URLs, all under
`https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects`.
The decoded library root paths below come from the URLs, not their link labels
(several labels differ from the actual paths):

| Library root path relative to the site | Library GUID from supplied settings URL and screenshot |
| --- | --- |
| `518000 Projects` | `A604DB52-2519-4829-9D5F-2D61645B87BF` |
| `519000 Projects` | `BE4CD923-42D7-443F-A7C9-47B58147F69A` |
| `520000 Projects` | `ED3838EE-5896-4E18-9992-F87B7C6F10D6` |
| `521000 Projects` | `8DA3BB46-B10F-4A69-8403-BEA69331A791` |
| `522000 Projects` | `D8AE3BAC-04D4-4A5F-A133-4A52754B236A` |
| `523000 Projects` | `03E8DC34-B267-4D7E-BACD-F60C68D4164E` |
| `524000 Projects` | `56B77D41-79E5-488B-87AE-23794E0E8E43` |
| `525000 Projects` | `C599CDEB-FF2E-4D56-9DB7-FC5653CE1C8C` |
| `526000 Projects` | `0C9C8559-17F6-47C1-AB34-0A334E5BCEAC` |
| `600000 Projects` | `494E1496-2D79-4408-B7F7-B61C009DE82D` |
| `700000 Projects` | `37A5A269-CE08-4AC4-BFFA-E2E733E17D9A` |
| `800000 Projects` | `43AF5797-6672-4916-858A-D1548F2EF8AA` |
| `900000 Projects Dubai` | `1E65178C-DC66-4234-8E96-8EEACC9096C5` |

All 13 GUID/root mappings were supplied by October 21, 15:36 UTC. The 600000
GUID also matches the supplied live trigger. The completed contract check at
16:17 UTC subsequently verified all 13 mappings and field definitions through
the authorized SharePoint connection (see results below). This proves the
observed metadata reads, not access to every document or writer acceptance.
Visible columns differ: 523000 includes Added and Supplier Name;
525000/526000 include Sign-off status; 600000 includes Status, Change Order #,
Image Tags, Recorded in Actual Labor Log and Notes. Do not assume identical
custom schemas across libraries.

Settings screenshots report 14,183 items in 519000, 159,324 in 521000, 158,689
in 522000, 91,824 in 523000, 49,896 in 524000, 67,119 in 525000, 14,309 in
526000, 46,379 in 600000 and 4,972 in 700000. These are dated library-item
counts, not document-only counts or ingestion totals. Avoid repeated full
scans; any historical backfill must be bounded, checkpointed and threshold-safe.

Dubai's display title is `900000 Projects (Dubai)`. It must be handled explicitly: its
supplied root does not match a rule accepting only six digits optionally
followed by ` Projects`. Its screenshot shows an empty current view, not proof
of missing library or complete absence of files. Preserve full project tokens
such as `525004A`, `525004B`, `524000X` and `719001B`; do not truncate to six
characters or infer a project's number from its library root.

October 21 screenshots show 1,297 Intake Log events, 1,251 Source Documents,
zero Invoices, five Requisitions, five Material Demand Lines, 654 PO Lines,
113 PDF Queue jobs, zero PDF Reviews/Review Lines and zero Portal Metrics.
These are screenshot observations, not a new transactional inventory; list
Modified timestamps or growing queue counts do not establish successful
business-data processing.

Historical baseline: the v1.0.8 builder's implementation gap was confirmed. It
classifies/indexes files and conditionally maintains requisition headers; it
does not write ERP Invoices, Material Demand Lines or PO Lines. PO Lines has
a separate configured tracker importer. Paired v1.1.1 subsequently added
invoice document registration and was imported. Prepared v1.2.0 adds PR-demand
and issued-invoice extraction; validated-auto PDF-to-PO Lines remains incomplete.

Do not expand coverage merely by changing the trigger's library dropdown:
the current connector trigger selects one library, while source-record keys,
file-GUID fallback lookup and project URLs/parsing also assume 600000 Projects.
An expansion must preserve existing 600000 identities, namespace other library
item IDs, preserve project suffixes and bind every read/link to its actual
library. Select and validate a supported multi-library trigger/collector
approach before deployment; no site-wide trigger is claimed implemented.
Existing indexed invoice documents need a controlled, idempotent register
backfill independent of protected successful Intake events. Repeated events/
versions must not become duplicate invoice registrations or guessed totals.

#### Paired intake patch prerequisite: manual contract check

`ERP_Intake_Contract_Check_v1.0.0.zip` is a **new manual verification flow**,
not an update to Live Intake or Reconciliation. It is generated from the supplied
saved Live Intake export using `tools/build_intake_preflight.py`; its existing
SharePoint connection/resource mappings are retained in a separate new package.

1. Import as **Create as new**, named **ERP Intake Contract Check**, choosing
   the existing authorized SharePoint connection. Never select Update against
   Live Intake, Reconciliation, Procurement or ERP Site Inventory.
2. Run manually once. It validates all 13 supplied source GUID/root mappings,
   reads complete field metadata (including both continuation formats), and
   samples at most one item per library for Editor/Author identity shape.
   An empty library returns no sample; a sampled folder is labelled by FSObjType.
   No file bytes or full source-item inventory are collected.
3. It also reads metadata/fields for Projects, Requisitions, Material Demand
   Lines, Source Documents, Intake Log, Reconciliation Control, Invoices and
   PO Lines on Houston Operations ERP. Each resource is capped at five
   200-field pages; overflow or an inaccessible/mismatched resource fails visibly.
4. Output is a new `ERP Staging/ERP-Intake-Contracts-<UTC>-<run ID>` folder.
   Require both a successful run and `COMPLETE.json`; partial files are diagnostic
   evidence only. Download that folder as a ZIP and return it for the paired patch.
   Protect it: editor identity, file paths and field metadata are operational data;
   output inherits ERP Staging permissions. No sharing permissions are changed.

All source requests are GET. Writes only create a new ERP export folder/files
with overwrite disabled; no source schema, existing business data, trigger,
checkpoint, lock or flow definition is modified. Collection is sequential and
bounded; do not schedule repeated runs. A completed check proves observed read
access/metadata, not write permissions, historical actor identity, import
compatibility or end-to-end population. This prerequisite is complete; do not
rerun it unnecessarily. Paired implementation/acceptance is tracked below.

**October 21 live result, reviewed at 16:18 UTC:** the returned
`ERP-Intake-Contracts-20261021T161445Z-08584090076006482350368644531CU28.zip`
passes ZIP integrity and contains 57 JSON files: START/COMPLETE, 13 source
metadata/field/sample triplets and eight destination metadata/field pairs.
COMPLETE reports completion at `2026-10-21T16:17:02.5009628Z`. All expected
resources are present; each field collection fits one page without continuation.
All source GUID/root mappings and required built-in identity/editor fields match.
The 518000 and Dubai samples are empty; ten other samples are folders and the
520000 sample is a file. All 11 nonempty samples expose Editor Id/Title/EMail.
This is observed last-editor metadata, not historical trigger/audit evidence.

All eight requested destination schemas were read successfully. ERP Invoices is
`5c747d95-8584-488f-ab2e-bf633225346b`; every portal-defined invoice field matches
its expected type, and Title is required/unique/indexed. It has no URL field.
Intake Log has no dedicated source-editor attribution fields yet. Material
Demand Project/Requisition lookups target the expected ERP lists, but its Title
is not unique/indexed; PO Lines Title is also not unique/indexed. The writers
must address duplicate/concurrent-create behavior explicitly. No constraints
were changed by this check.

The new designer screenshot reports a loading error (`reading 'includes'`);
the classic run view and completed export show successful execution. No cause
for the designer issue is established, and it is not evidence of a failed
metadata collection. The live metadata prerequisite is now satisfied for the
checked resources. The following paired increment is now built; tenant
provisioning/import and runtime acceptance remain pending.

#### Intake error logging v1.2.1

The 10/28 Site Inventory export confirms that ERP Intake Log's error column
has internal name `SourceError` and display name `LastError`. The v1.2.0
intake CATCH persisted ERROR/retry statuses but omitted that field, leaving no
failure detail on the record. The v1.2.1 package set adds the bounded failed
scope error message to `SourceError` and extends the existing startup schema
preflight to require exactly one writable, optional Note field with that
internal name. A failed preflight stops with
`PAIRED INTAKE: INTAKE_LOG_DIAGNOSTIC_SCHEMA_INCOMPATIBLE`. It does not change
retries, trigger recurrence, connections, source writes, reconciliation, or
processor behavior.

The Update-only packages preserve their deployed flow identities. Import the
matching inner package as **Update**, never Create as new. Start with
600000 Projects and retain a flow export before updating. Confirm its schema
preflight, normal run, and existing trigger settings. Do not induce a source
failure for testing. If an organic orchestration failure occurs, verify the
`SourceError` value against that flow run; expand to the other 12 only after
owner review of the first update. The revision does not backfill historical
blank error fields.

Build and run the focused offline test:

```sh
python tools/build_intake_error_logging.py
python -m unittest tests.test_intake_error_logging
```

The outer `ERP_Intake_Error_Logging_v1.2.1.zip` contains 13 Update-only intake
packages, a deployment checklist, and SHA-256 index. It is separate from the
v1.2.0 processor-handoffs bundle; use it for the 13 intake watcher updates.
Local package validation is not tenant acceptance.

#### Processor Dispatch v1.2.1 (business-first selection, stale-version retirement)

> **2026-10-28 19:05 UTC: superseded by v1.2.2.** The v1.2.1 import ran in
> the tenant and stopped at `Initialize_RetiredRequestIds` (`createArray()`
> with no parameters; ERR-0048). v1.2.2 is identical except
> that the variable starts as a literal `[]` and the version strings are
> 1.2.2. Use `packages/releases/ERP_Processors_Dispatch_v1.2.2.zip` in the
> steps below and expect `version` 1.2.2. v1.2.1 is in `packages/archive/`.
>
> **2026-11-02 audit correction (ERR-0049):** the earlier "before any write"
> assurance was wrong. `Sync_Waiting_Requests` runs first and can update
> waiting rows before this failure. The screenshots do not establish whether
> those earlier writes occurred. Turn off v1.2.1 and wait for active runs to
> finish before updating; do not bulk-reset queue rows or blindly rerun it.
> The handoffs v1.2.0 bundle still contains Dispatch v1.2.0 and Intake v1.2.0;
> use the current standalone Dispatch v1.2.2 and Intake v1.2.1 packages instead.

**Built locally, not deployed.** File: `packages/releases/ERP_Processors_Dispatch_v1.2.1.zip`
(git-ignored), an **Update** of the existing **ERP Processors Dispatch** flow.
It reuses the imported v1.2.0 package identity. Only Dispatch changes. Setup,
Results, tracker and intake packages are unchanged.

Why (10/28 RECORDS export; ERR-0007): Dispatch was running at exactly its cap,
about 71 rows/day, against about 330 new queue rows/day. Of 1,863 PENDING rows,
905 were older versions of a file that already had a newer PENDING row. 1,681
were metadata-only. About 38 latest-version PO PDF/PR/tracker rows that can
produce business data were waiting behind them in strict ID order.

What changes:

- **Business first.** Each hourly run reads up to 3 `PENDING`/`WAITING_CONTENT`
  rows whose DocumentFamily is PURCHASE_ORDER, PURCHASE_REQUISITION or INVOICE,
  then up to 4 other `PENDING` rows (was 3 rows in total). Both reads lead
  with the indexed `Status` column. This is safe while `PENDING` stays under
  SharePoint's 5,000-item threshold (1,863 on 10/28).
- **Stale versions retired cheaply.** Before claiming, each selected `PENDING`
  row is checked for a newer `PENDING` row for the same file. "Newer" means a
  higher ID and a later SourceModified. If one exists and the row is still
  unclaimed, one exact-ETag write sets it to `SUPERSEDED`, with LastError
  `Superseded by newer queued version ...`. Its source is not read and nothing
  is registered, the same result v1.2.0 reached after reading the source.
  Claimed rows are never touched. Out-of-order versions fall through to the
  existing source-version check. The run summary now reports `priority` and
  `superseded`.
- `ProcessorVersion` on finished rows becomes `1.2.1`.

Request estimate (simulator action counts, Prevention rule 22):

| Cost | v1.2.0 | v1.2.1 |
|---|---|---|
| Fixed per run | 10 | 14 |
| Metadata row | 32 | 34 |
| Stale row | 22 | 6 |

With the 10/28 mix (about half stale), the steady state is about 95 actions/run
(about 2,300/day) versus about 2,200/day today. That cost moves about 96 general
rows per day instead of 72, with business rows on top. While business rows are
queued (about 38 on 10/28, so roughly 13 hours), each run can add up to 3 PO
bridge/content rows at a higher cost. Waiting-worker checks are unchanged.
This does not clear the whole metadata backlog quickly: about 900 current
metadata files at 96/day is about 10 days. Raise `GENERAL_BATCH` only after
observing request usage and throttling.

**2026-11-02 17:16 UTC run evidence:** the owner reports v1.2.2 passed, and
the supplied screenshot identifies **ERP Processors Dispatch v1.2.2** with a
successful run. This is not the similarly numbered Reconciliation flow.
The screenshot does not show Dispatch_Summary or destination records:
selection counts, real-document outputs and sustained throughput remain
unverified. Obtain those details from the existing run; do not rerun merely
to replace missing screenshots. The procedure below is retained for deployment,
not an instruction to repeat the successful update.

Deploy (owner):

1. In Power Automate, open **ERP Processors Dispatch** → Export → Package
   (.zip) and keep that export (rollback and `flow-diff` evidence).
2. Turn Dispatch **off** and wait until no run is in progress.
3. Import `ERP_Processors_Dispatch_v1.2.2.zip` (Import Package (Legacy)) and
   choose **Update** → the existing ERP Processors Dispatch flow. Select the
   existing SharePoint connection.
4. Turn it on and run it once manually (Run). In the run, open
   **Dispatch_Summary**: expect `version` 1.2.2, `priority` up to 3, `selected` up
   to 7, and `superseded` 0 or more. Then check the ERP Processing Queue for
   rows with ProcessorVersion `1.2.2`.
5. If the run stops, do not rerun blindly. Send the run screenshot or
   failed-action output. Even a stop at `Read_Priority_Requests`,
   `Read_Pending_Requests` or `Initialize_RetiredRequestIds` may follow writes
   in `Sync_Waiting_Requests`; check that earlier stage. Rows marked `SUPERSEDED` by
   `Retire_Stale_Requests` stay correctly superseded. A stop inside
   `Process_Requests` leaves that row `FAILED` with its LastError, as in v1.2.0.

Rebuild/test:

```sh
python tools/build_document_processors.py --dispatch-only
python tools/build_document_processors.py --tracker-only \
  --procurement-export packages/exports/ERPProcurementexport_20261019191246.zip
python tools/build_document_processors.py --worker-only
python -m unittest tests.test_document_processors
python -m tools.diag flow-diff packages/releases/ERP_Processors_Dispatch_v1.2.2.zip packages/archive/ERP_Processors_Dispatch_v1.2.1.zip
```

The Tracker-only command builds and archives the standalone Update package
without rebuilding or replacing the other handoffs releases. It preserves the
imported flow identity; check the saved procurement export before using it.
The worker-only command creates a separate worker-PC Update and archives the
superseded handoffs bundle. The archived bundle contains older nested package
copies; do not import it to apply either standalone fix.

#### Reconciliation v1.2.2 (AUTO rotation across all 13 libraries)

**Built and tested locally on 2026-11-02; not imported.** This fixes
ERR-0047. v1.2.0 reconciles one library that the person running it picks, and
it defaults to 600000. By 10/28 only 519000, 526000 and 600000 had moved their
cursors; the other ten control rows were still 0. v1.2.1 was an earlier build
from the same day that was never handed over. It is archived; do not import it.

What changed. v1.2.2 is an Update of the v1.2.0 flow: same flow identity,
connection, control list and per-file work.

- The library choice now starts with **AUTO**, which is the default. AUTO reads
  the ERP Reconciliation Control rows, oldest `Modified` first. It takes the
  first row that names one of the 13 libraries, has no `RunOwner`, has a
  whole-number cursor of 0 or more, and is the only row with that name
  (ignoring case). These are the same checks that would otherwise stop the
  run before it claims the row.
- Every run claims and releases its row, so `Modified` moves even when the
  page is empty or fails. That library goes to the back of the line. A library
  with no new files, a held lock or a failing page cannot block the others.
  A failing library comes round again each cycle, so read its error first.
  A row that fails the checks above is passed over, because those stops write
  nothing and the row would otherwise be picked every time.
- If no row qualifies, the run stops before any write with
  `PAIRED INTAKE: NO_ELIGIBLE_RECONCILIATION_LIBRARY`.
- Naming a library still works as before, including the lock check.
- `Backfill_Summary` adds `selectionMode` and `rotationEligible`.
- Cost: 5 more actions and 1 more request per run.

Run plan (manual; recurrence stays off):

1. Start only after Dispatch v1.2.2 is accepted (checklist item 1). Each run
   can add up to 50 Processing Queue rows, and Dispatch must already be
   draining the queue.
2. At most **one AUTO run per day**. The only measured costs are the R14
   figures (see "Historical R14 action budget" below). They predate the schema,
   actor, invoice and queue work, so v1.2.2 costs at least this much: about 17 actions per
   run, plus 44 per new file (53 with a requisition) and 9 per file already
   recorded. A page of 50 new files is therefore at least 2,200–2,700 actions,
   out of about 6,000 requests per day shared by every flow.
3. If the control rows are unchanged since 10/28, the first round runs 600000,
   520000, 521000, 522000, 523000, 524000, 525000, 700000, 800000, 900000
   Dubai, 526000, 518000, 519000. One round is 13 runs, or 13 days.
4. After each run, send the `Backfill_Summary` output and the action count
   from the run history. The first runs set the real budget.
5. Stop rules:
   - Any failed or stopped run: look up its code in
     `tools/diag/registry/error_codes.json` (or run `python -m tools.diag
     analyze` on a capture). Never rerun blindly.
   - `NO_ELIGIBLE_RECONCILIATION_LIBRARY`: every row is locked, has an
     unusable cursor or shares its name with another row. Use the R16
     stranded-lock procedure (see "Ownership" below). Never clear `RunOwner`
     in bulk.
   - `rotationEligible` below 13 with no lock held: a row is being passed
     over. Send the control list; do not edit cursors or titles by hand.
   - Throttling warnings, or PENDING queue rows growing day over day: pause.
   - The same library fails twice in a row: pause and send its error.

**Coverage (owner decision).** The rotation shares runs fairly; it does not
make the backfill fast. The 10/27 Health Check counted about 490,000 files in
the nine libraries it read. 600000 was read only in part, and 700000, 800000
and 900000 were not read (request budget, ERR-0004). One run reads 50 items,
counting folders. At one run per day, a full pass needs at least about 9,800
runs. Choose a narrower scope or more request capacity before expecting full
coverage. The same Health Check counted 0 files in 518000. That fits its
10/21 run not moving the cursor, but it is not confirmed in the tenant.

Deploy (owner):

1. Export the live Reconciliation flow (Export → Package (.zip)) and keep it.
   Put a copy in `diagnostics/inbox/` (or attach it in chat). The assistant
   compares it with the release using `flow-diff` before you import; only the
   rotation changes listed under "Rebuild/test" should appear.
2. Make sure no Reconciliation run is in progress.
3. Import `ERP_Reconciliation_v1.2.2.zip` (Import Package (Legacy)), choose
   **Update** → the existing Reconciliation flow, and select the existing
   SharePoint connection. Keep it manual: no recurrence. Never re-enable the
   R14/R15 expiry policy.
4. Run it once, leaving the library on AUTO. In `Backfill_Summary`, expect
   `selectionMode` `AUTO` and `rotationEligible` equal to the number of
   unlocked rows (13 at most). The chosen library should be the unlocked row
   with the oldest `Modified`. Then send the summary and the action count.

Rebuild/test:

```sh
python -m unittest tests.test_document_processors
python -m tools.diag release-gate packages/releases/ERP_Reconciliation_v1.2.2.zip
python -m tools.diag flow-diff packages/releases/ERP_Reconciliation_v1.2.2.zip packages/archive/ERP_Reconciliation_v1.2.0.zip
```

`python tools/build_document_processors.py --reconciliation-only` builds the
current version from the archived v1.2.0 donor. It moves the Reconciliation
release it supersedes to `packages/archive/`, and it refuses to run if the
target already exists, so it cannot rebuild under an existing version number.
The test suite rebuilds the package and checks that the released ZIP matches.
Local results only: 6 rotation tests, a clean release gate, and a `flow-diff`
against v1.2.0 that shows only the 5 rotation actions, `Backfill_Summary`,
`Select_Source_Contract` and the trigger's library choice. None of this is
tenant acceptance. SHA-256 of the release:
`557c4a6c05503eb197d1e9783351b9293ec7586dc37dfae08bb733f1c3db0b4b`.

#### Processor handoffs v1.2.0 (superseded bundle; retained deployment record)

**Offline audited; partial live acceptance confirmed.** Setup has completed
successfully and corrected Dispatch has completed an empty run (`selected: 0`).
Real-document processing, worker update and the remaining rollout checks are
not yet confirmed. This section supersedes the earlier
draft queue-only v1.2.0 exports and historical deployment instructions below.
The October 21 audit found stale ZIPs, absent worker-outcome synchronization,
Results polling starvation, missing sample-based mappings, stale installer
content and inaccurate documentation. The v1.2.0 outer bundle is now archived.
Use the current standalone release ZIPs and the standalone worker-update ZIP;
never import its nested superseded packages.

Historical full-bundle build command (do not run for a focused fix; it reuses
versioned release names):

```sh
python tools/build_document_processors.py \
  --procurement-export packages/exports/ERPProcurementexport_20261019191246.zip
```

This historical builder creates the v1.2.0 bundle and its nested package
copies. Use `--dispatch-only`, `--tracker-only` or `--worker-only` for focused
updates. A successful local build is not evidence of a successful import or a
live processing run.

Rebuilds now use the retained current v1.2.0 intake, Reconciliation and PDF
Results exports as packaging/identity donors, plus the saved tracker export.
The obsolete v1.1.1 ZIPs are not required and must not be recreated for this
release. Keep the current individual exports until a newer saved export
replaces them. Handoff patching is idempotent, validates existing wiring and
checks every intake GUID/root binding before packaging; the original triggers
and deployed identities are preserved.

**October 22 project-index conflict correction:** live v1.2.0 runs exposed
SharePoint `Save Conflict` failures in `Update_ERP_Project_Index`. The corrected
handoff rebuild makes existing ERP Projects rows create-only in all 13 Live
Intake packages: an existing row is reused by ID, and a row won by a concurrent
create is re-fetched and reused without a follow-up patch. New project rows are
still created normally. This prevents per-file intake runs from racing to write
the same project row, but existing `SourceProjectURL` and `LastSourceSync` values
will not be refreshed by intake. Rebuild from the retained v1.2.0 exports and
import each corrected package as **Update** to its existing flow. Do not use the
older standalone v1.0.8 builder for this deployment. Rebuilding does not mean
the correction has been imported or tenant-accepted.

The follow-up offline audit repaired cloud-compatible Draft 4 result validation,
SharePoint null-versus-empty text replay, removed PR line-set detection, moved
source protection, worker queue isolation and deleted-baseline rebuild
dependencies. Regression tests cover these cases. READY PR rows must have
canonical positive item identities and destination-sized fields; raw cells
remain evidence. Removed/legacy demand lines are held for explicit review,
never silently left behind under a completed import. A corrupt committed worker
result or per-job state is reported without blocking later jobs or overwriting
the corrupt evidence. This is an offline release audit, not tenant acceptance.

The first Dispatch import exposed a further platform restriction:
OpenApiConnection-triggered flows reject Parse JSON `pattern` and
`patternProperties`, even though a generic Draft 4 validator accepts them.
The corrected release omits these keywords and enforces SHA-256 hex format
and canonical PR item identities with explicit flow expressions. Re-import
the corrected Dispatch package if the earlier import failed with
`ActionSchemaNotSupported`; no business-data reset or worker update is needed
for this import-only correction.

The new designer also treats a literal blank Set Variable value as missing.
Dispatch initializes and resets empty string variables using `string('')`
expressions so saving in the designer retains an explicit value. Re-import
the corrected Dispatch ZIP as Update if it already exists; do not create a
second dispatcher. No Setup rerun or business-data reset is required.

**Processing path:** source -> Live/Reconciliation -> ERP Processing Queue ->
dispatcher -> metadata register/content snapshot -> local worker -> checked
business writes or an explicit review/unsupported/failure outcome.

| Connection | Implemented behavior | Boundary |
| --- | --- | --- |
| All 13 Live watchers and manual Reconciliation | Duplicate-safe durable source-event request before the normal successful-event skip | Existing event identity/cursors are preserved; no automatic historical reset |
| ERP Document Register | Immutable per-event document metadata with stable SourceDocumentKey and source URL | DOCUMENT_ONLY / UNVERIFIED; not document approval |
| PR XLSX | Exact sampled eight-/nine-column label layouts; project/filename/quantity/row checks; Requisition lookup/header enrichment and Material Demand line creation | No guessed column shifts or formula evaluation; ambiguous rows hold the whole document. Changed existing demand content fails visibly rather than overwriting status/manual work |
| Issued invoice PDF | Sampled native-text Nessco layout; invoice/date/currency and explicit reconciled net/tax/gross extraction | Only empty unverified document registrations are enriched; identical replay is a no-op. Existing business values, approvals and payment states are preserved |
| PO tracker XLSX | Dispatcher identifies PO Tracker workbooks; queued tracker updater consumes the exact source file using the verified saved Excel connection/script | Replaces independent tracker scheduling, not a second parallel writer; no automatic discovery of unrelated sites |
| PO PDF | Binary-safe staging -> existing worker -> PDF Results -> NEEDS_REVIEW feedback | Evidence only; no PDF-to-ERP PO Lines writer, payment or approval |
| Other document families | Metadata registration | No invented business mapping |

Supplied samples were available and are now used. The private procurement
archive has 211 PR entries: parser validation reports 68 READY, 114 NEEDS_REVIEW
and 29 UNSUPPORTED, with 335 lines in READY documents. Of 15 issued invoice PDF
filename candidates, seven are READY and eight need review. None of 118
supporting PDFs is READY. These are sample-parser results, not tenant-import
counts or a claim of complete layout coverage. The QPS deposit invoice is held:
its blank tax/net fields must not be treated as zero. Draft invoices,
certificates, transaction advice and supporting documents are not financial
transactions merely because they are in an Invoicing folder.

Queue statuses distinguish PENDING, PROCESSING, WAITING_CONTENT,
WAITING_TRACKER, WAITING_WORKER, COMPLETED, REGISTERED, NEEDS_REVIEW, UNSUPPORTED,
SUPERSEDED and FAILED. COMPLETED means the named processor finished its supported
writes, not approved/paid or complete project ingestion. Intake success is a
receipt, not business processing completion. The local result retains field
evidence; uncertain extracted values are not silently written.

**Bounded scheduling and ownership:** one hourly dispatcher processes at most
three pending/content requests and checks at most three waiting PO outcomes;
its recurrence concurrency is one and loops are serial. The queued tracker
consumer handles one request per hourly run. These are conservative pilot
limits (at most 72 new/content selections and 24 tracker selections per day),
not a backlog SLA or a tenant-wide lock. *(2026-10-28: Dispatch v1.2.1 raises this to 3 business + 4
general rows per run and retires older queued versions cheaply; see
"Processor Dispatch v1.2.1".)* LastCheckedAt rotates waiting requests.
PDF Results uses a durable advancing ID cursor, so three stalled older jobs
cannot permanently hide later results. Failed pages remain visible; polling
cycles revisit unfinished jobs. Workers handle at most three jobs per run.
Review actual connector requests, backlog and throttling before increasing
throughput; 13 five-minute watchers still have their separate polling cost.

Claims/releases use exact ETags and matching owners. Nonempty owners are never
stolen on age. A cancelled run can leave PROCESSING owned; confirm that exact
run and its connector work are terminal before a scoped, exact-ETag manual
recovery. FAILED requests are not automatically reset/retried forever. After
repair, deliberately return the specific owner-free request to PENDING (or
WAITING_CONTENT if its committed result is to be re-imported). Do not bulk-reset
statuses, source events, cursors or human business records.
SharePoint multi-row imports are not transactions: an operational failure can
leave partial destination writes. The queue must remain FAILED with diagnostics;
after a scoped repair, replay identity checks prevent duplicate successful rows.

**Deployment order - after offline audit/validation; tenant acceptance required:**

1. Use [packages/checklist.md](./packages/checklist.md) to select the
   standalone current release ZIPs. The v1.2.0 handoffs bundle is archived;
   never import it or its nested superseded Intake/Dispatch/Tracker copies.
   Save current live exports first.
2. Create **ERP Processors Setup** as new and run it. It provisions the queue,
   validates Document Register/business fields and lookup targets, adds the
   register URL column, ensures PDF evidence lists/folders and makes Material
   Demand Title unique/indexed. Duplicate pre-existing demand titles must block
   Setup, not be silently deleted or merged. Original intake Setup already ran;
   it need not be repeated.
3. On the existing worker PC, extract and run
   `ERP_Processor_Worker_Update_v1.2.1.ps1` from
   `ERP_Processor_Worker_Update_v1.2.1.zip`. It backs up changed scripts,
   validates Python syntax, refuses a running worker and preserves the task
   schedule, runner, sync path and state. It includes a bounded 60-second
   local-sync wait. Do not rerun the older full PDF installer
   to rebuild/re-enable an independent PDF discovery flow for this release.
4. Compare the saved tracker-only export with the current live configuration.
   If Excel script/drive/connections or other modules have changed, obtain a
   current export and adapt it before updating. Do not overwrite unknown changes.
   Stop new merged procurement runs and wait for active work to finish.
5. Import `ERP_Procurement_Tracker_Only_v1.2.1.zip` as **Update** to the existing
   procurement flow, retaining its Excel/SharePoint connections. Despite the
   historical filename, this package is now a queued tracker consumer, not
   the old one-project daily schedule. It removes competing PDF discovery.
   Keep it off until the queue/dispatcher handoff is deployed. Do not leave a
   second daily tracker writer or an independent PDF stager enabled.
6. First update the existing 600000 Projects watcher from
   `ERP_Intake_600000_v1.2.1.zip` in the separate error-logging bundle; do not
   import its older v1.2.0 counterpart from the handoffs bundle. Preserve the
   export, verify the schema preflight and normal run, and retain the existing
   GUID/root, five-minute recurrence, splitOn and concurrency 3. Do not induce
   a failure. After owner review, update the remaining 12 existing watchers
   from their matching v1.2.1 packages. Update manual Reconciliation from its
   v1.2.0 handoffs package. Do not create duplicates.
   *(2026-11-02: use `ERP_Reconciliation_v1.2.2.zip` instead, after Dispatch
   v1.2.2 is accepted; see "Reconciliation v1.2.2" above. v1.2.0 and v1.2.1 are archived;
   ERR-0047.)*
7. Import **ERP Processors Dispatch** as new, and update existing **ERP PDF
   Results** with its v1.2.0 package (Create as new only if Results is absent).
   Keep a single instance of each. The dispatcher/Results/tracker are hourly;
   initially test them deliberately before leaving them enabled.
   *(2026-10-28 note: Dispatch was already imported. Update it with
   `ERP_Processors_Dispatch_v1.2.1.zip`; see "Processor Dispatch v1.2.1" above.)*
   *(2026-11-02: use `ERP_Processors_Dispatch_v1.2.2.zip`. v1.2.1 failed in the
   tenant and is archived; ERR-0048.)*
8. Test one known READY PR and invoice through staging, worker and business
   writes, one tracker through its Excel consumer, one PO PDF through review
   import/feedback, and one ambiguous document held for review. Verify quantities,
   lookups, arithmetic, provenance, no duplicate rows and preserved human states
   on replay. Verify source bytes/metadata are unchanged.
9. Reconciliation continues from existing per-library checkpoints. Already
   traversed historical IDs are not automatically revisited. Agree a scoped
   repair/backfill before changing any cursor. Existing corrupt PDF jobs still
   require separately scoped recovery; this release does not overwrite committed
   results or reset historical failures.

**Other portal modules remain unconnected:** Bids, Work Orders, Shipments,
Receipts, Engineering business records, Commercial business records, Project
Tasks, Project Risks, Calendar, Financial Transactions, Employee Directory,
Employee Expenses, Time Off and Service Tickets have no authoritative feeds
implemented by this increment. Document classification is not population of
those modules. Portal refresh/reporting are separate flows; this release does
not change the GUI or native SharePoint presentation.

#### Paired intake v1.1.1 - substring boundary hotfix

October 21 live feedback confirms Setup v1.1.0 succeeded and the 600000 intake
was updated with concurrency 3. Its run correctly resolved
`625003 - Seatrium (SG) PTE Ltd -  BP Kaskida`, the encoded project URL and
display name `BP Kaskida`, then failed at `Project_Number_From_Folder`.
The v1.1.0 suffix expression started substring at the end of a six-character
token. Power Automate rejects that index; the Python simulator had incorrectly
accepted Python's empty end slice. This is a build defect, not invalid source data.

**Use v1.1.1 packages instead of v1.1.0 for intake/reconciliation.** The shared
parser now pads its substring input, keeping start strictly below length for
six-digit, empty and short tokens; folder parsing also handles library-root/
empty paths without an end-index read. Tests enforce strict substring bounds
and include the exact reported folder, bare `625003`, letter suffixes and
invalid tokens. No identity, cursor, source-write or financial policy changed.

1. Setup already succeeded: **do not rerun or reimport it** for this hotfix.
2. Download `ERP_Intake_600000_v1.1.1.zip`, import as **Update** to the existing
   600000 intake, then resubmit the failed run. Expect project number `625003`.
   If resubmit is unavailable, use the normal trigger/test path.
3. Require a successful complete intake run and inspect its ERP outputs before
   continuing. Correct intermediate parsing does not alone certify ingestion.
4. Use `ERP_Reconciliation_v1.1.1.zip` for the next manual-first reconciliation
   update/test; do not proceed with the v1.1.0 parser.
5. The replacement full bundle is `ERP_Paired_Intake_v1.1.1.zip`. Additional
   library watchers remain staged rollout only. No old package is silently
   replaced, and no successful event/lock/cursor is reset.

The user subsequently confirmed all 13 v1.1.1 watcher imports and the manual
Reconciliation import; a successful 600000 run was shown after the hotfix.
All-library destination-record acceptance remains separate from import success.
The reproduction command below now emits v1.1.1. The v1.1.0 design/deployment
description is retained below as release history; its package filenames are
superseded by v1.1.1.

#### Paired intake v1.1.0 - original paired increment

Current patch entry point:
[`tools/build_paired_intake.py`](./tools/build_paired_intake.py).
It patches the saved live definition rather than rebuilding Live Intake from
the older RevA donor. Reconciliation is freshly generated from
[`Reconciliation flow`](./flows/Reconciliation%20flow) R16, not the stale historical
definition snapshot. The original PowerShell Live Intake entry points remain
v1.0.8 reproduction tools, not the v1.1.0 deployment path.

```sh
python tools/build_paired_intake.py \
  samples/Liveintakeexport-v1.0.8_20261021124518.zip \
  ERP_Reconciliation_SI_Projects_v0.3.1_REPAIR_PILOT.zip
```

The second argument is a packaging/connection donor; select the actual existing
Reconciliation flow as the Update target during import. The separate
`--recon-starter` option defaults to the original three-library starter needed
by the canonical builder. Neither input export is modified.

The root bundle `ERP_Paired_Intake_v1.1.0.zip` contains 15 individually importable
packages and `PACKAGE_INDEX.json` with checksums/order. **Unzip the outer bundle;
import the individual inner packages**, not the bundle itself.

- **Setup:** `ERP_Intake_Setup_v1.1.0.zip`, Create as new. Run once before the
  writers. It adds/validates six optional Text editor snapshot fields on ERP
  Intake Log and an optional URL `SourceDocumentURL` on ERP Invoices. It creates
  only missing per-library control rows with cursor 0; it never resets an
  existing cursor/owner, edits existing events, or changes source schemas.
  Repeated setup is safe; incompatible existing fields fail visibly.
- **Live:** `ERP_Intake_600000_v1.1.0.zip`, **Update the existing Live Intake**,
  not Create as new. The package preserves the actual deployed flow identity
  separately from the legacy ZIP asset identity. Check the selected Update
  target in the import dialog. Its five-minute recurrence, evaluated recurrence,
  splitOn, concurrency 3 and SharePoint connection mappings are retained.
  The other 12 `ERP_Intake_<library number>_v1.1.0.zip` packages are optional
  **Create as new** library-specific triggers, not 12 additional 600000 watchers.
- **Reconciliation:** `ERP_Reconciliation_v1.1.0.zip`, Update the existing
  reconciliation flow. This deliberately changes the trigger to **manual-first,
  concurrency 1** with a library selector (default 600000). Each run reads at
  most 50 indexed-ID-ordered library items, filters noise/folders after reading,
  and uses that library's independent checkpoint. Existing 600000 cursor and
  event keys remain compatible. It is not a recurring changed-file collector:
  reaching the end does not automatically revisit old IDs subsequently modified.

Both writers preserve full project suffixes and use the selected library for
namespace, GUID fallback and project links, including Dubai. Source requests
are GET only. Existing project/requisition/source-document maintenance and
review/replay protections remain; no source mutation, financial approval or
payment action is introduced.

**Editor evidence:** Intake Log shows **Source editor** and **Source editor
evidence**. Supporting fields hold email, source-site user ID, source Modified
and observation UTC. A source user ID is not a destination Person lookup.
`LIVE_SOURCE_STATE_MATCH` / `RECONCILIATION_SOURCE_STATE_MATCH` mean the observed
source Modified timestamp equals the event/discovery timestamp; `*_DIFFERS`
means it changed before the read, and `EDITOR_UNAVAILABLE` is explicit.
`*_SOURCE_TIME_UNAVAILABLE` means a timestamp needed for comparison is absent.
These are **last-editor observations, not proof of the human who triggered an
event**. Service identities are preserved as such, not guessed into humans.
Snapshots are written on new intake-event claims only; old successful events
are not retroactively attributed or overwritten. ERP Author/Editor are untouched.

**Invoice scope:** both paths create a missing ERP Invoice document registration
using the namespaced source-record key as unique Title/ExternalKey, with the
resolved source-file link, project, source version and provenance.
`RecordStatus=DOCUMENT_ONLY`, `ValidationState=UNVERIFIED`; amounts, invoice
number, approval and payment fields remain blank. This is create-missing,
not financial extraction or synchronization over manually edited invoice rows.
Existing registrations are identity-checked, not overwritten. Registration runs
before the normal replay skip, so old successful events cannot suppress a
missing invoice row. A denied/failed create or conflicting identity cannot
produce a verified registration result or advance a reconciliation page.

**Ownership:** R16 and paired v1.1.0 never steal a nonempty owner, including
legacy/timestamped/very old owners. A three-hour per-file deadline bounds new
work but cannot cancel an in-flight connector request. Normal cleanup still
checks owner/cursor and uses exact ETags; failed work preserves the cursor.
For a stranded lock, confirm the exact prior run is terminal and no connector
request remains active, re-read its owner and ETag, then clear only that owner
with an exact-ETag ERP-only update. Preserve LastItemID. No automatic unlock
flow or blanket lock reset is supplied.

**Acceptance / rollout order:**

1. Complete Setup and require its `Setup_Complete` output. It does not wipe data.
2. Update 600000 Live Intake. Trigger a representative source change using normal
   project operations; confirm the event/editor evidence, correct source link,
   full project identity and a missing invoice registration where classified.
   Replay it; verify no duplicate and no overwritten financial values.
3. Update Reconciliation, select 600000, run one 50-item page. Verify the cursor
   advances only after a successful whole page, owner clears, existing ERP
   business rows remain unchanged and a failure retains the prior cursor.
   Select another library only after validating its equivalent records.
4. Import additional library watchers gradually and measure aggregate requests
   before enabling them. Thirteen five-minute polling triggers represent about
   3,744 polls/day before business work/retries; this is a planning estimate,
   **not measured licensing usage**. They do not share a global concurrency
   limit. Do not switch all 13 on or restore nightly reconciliation by default.
5. PR workbook lines -> Material Demand and validated PDF -> PO Lines remain
   required unfinished processors. Document registration is not full ingestion
   acceptance, and no tenant import or populated-record result is claimed here.

### Deferred presentation recovery: before another facelift deployment

The presentation steps below remain required before another facelift apply,
but are deferred while the ingestion priority above is addressed.

1. Inspect the latest **ERP Site Facelift** and **ERP Site Facelift Restore**
   run histories and the site's actual homepage. The last recorded apply was
   partial, not a completed redesign or automatic rollback. Keep every portal/
   facelift run inactive while reviewing recovery; keep Reconciliation OFF.
2. Preserve the original `SiteAssets/ERP-Facelift-<run ID>` folder and all its
   journals. For that partial v1.1.2 apply, use the **v1.1.3-r2 Restore**
   package and the original full server-relative backup-folder path. Update
   the existing Restore flow if present; create it only if absent. Confirm
   inactivity before running recovery. Do not blindly delete its retained lock:
   Restore validates ownership and can use the failed deployment's lock.
3. Do not apply a new facelift until the mockups, generated package, package-
   derived offline preview, and native SharePoint constraints have passed review.
   After confirmed restoration and explicit approval, import the reviewed
   package, run **Preflight only = Yes**, inspect its report, and schedule any
   apply separately. A successful preflight is not deployment approval.
4. After completed apply/readback, run **ERP Portal Refresh** and verify the
   homepage, logo, desktop/mobile pages, source counts and intended users'
   access. Refresh updates metrics, not the underlying procurement records.
5. Leave Maintenance manual. Any Refresh recurrence is a separate, measured
   budget decision; no 1-10 minute schedule has been enabled by these packages.

The attached/downloadable [`powershell/ERP Portal.ps1`](powershell/ERP%20Portal.ps1) is the v1.0.2 **package builder**,
not the native facelift/restore or the PDF worker installer. It does not deploy
to SharePoint by itself, and rerunning it is not the next recovery step.

### Houston ERP portal v1.0.2

#### Visual design and cognitive usability requirements

Added October 21 as requirements for future facelift and aesthetic work across
ERP pages, dashboards, list views, forms and reports. These are acceptance
criteria, not a claim that the current deployed interface satisfies them.
Ingestion remains the immediate implementation priority.

A technically readable interface is not sufficient: it must be cognitively
easy to process. Users should understand a screen's structure at a glance,
before reading individual values. The design should feel like a modern,
professional ERP/dashboard, not a raw spreadsheet or database form.

**Company context:** Nessco's public positioning is end-to-end telecom systems
integration for EPC projects, with a “design globally, build locally” model.
Landing-page information architecture should reflect the verified delivery
lifecycle: FEED/proposals, detailed engineering, procurement, integration and
FAT/iFAT, onsite services/commissioning, and Day 2 support. Show this as
navigation or work areas only until real evidence-backed status data and
completion rules exist; do not turn the lifecycle into a made-up progress bar.

The primary landing-page audience is **middle and upper management**, with
common task launch points and workspace navigation still usable by employees
across departments. Lead with portfolio coverage, clearly dated operational
snapshots, and actionable exceptions; allow drilldown to projects and work
areas. Do not imply every project is fully ingested: label coverage gaps and
snapshot age so leadership can distinguish the portfolio goal from verified
records.

Prioritize:

- **Strong visual hierarchy and high scannability.** Distinguish primary,
  secondary and supporting information; do not give every field, row or label
  the same visual weight.
- **Clear perceptual grouping.** Use visually distinct headers and sections
  to make related information and workflow areas immediately recognizable.
- **Consistent spacing and alignment.** Provide comfortable whitespace without
  wasting screen space, with consistent visual patterns throughout the ERP.
- **Intentional color, shading, borders and typography.** Communicate structure
  and meaning rather than applying styling merely as decoration.
- **Distinct totals, statuses and actionable fields.** Make summary values,
  state indicators and the next available actions easy to locate and distinguish
  from ordinary detail.
- **Subtle separation in dense tables.** Use alternating row treatment or another
  restrained separation pattern so users can follow rows without visual overload.

Apply these patterns consistently within native SharePoint/platform capabilities.
Use text or other non-color cues alongside status colors, retain readable
contrast, and keep business values and native interactions usable. Styling must
not imply verified financial authority or successful processing where the data
does not support it.

Visual acceptance must inspect representative dense tables, summary/dashboard
pages and forms in the actual tenant at desktop and mobile widths: grouping,
information priority, totals, statuses and actions should be apparent before
reading individual values. A successful deployment, technically legible text or
an attractive offline preview alone does not establish cognitive usability.
Presentation work must preserve the source-read-only and parallel-pilot boundaries.

#### Mockups and native-package alignment

The linked [v1.1.10 review bundle](./packages/releases/ERP_Mockup_Review_v1.1.10.zip)
contains **two sets of 26 screens**. (Its pages are the same as v1.1.9's
except the privacy text on four pages, which no longer has an apostrophe;
v1.1.9's were the same as v1.1.8's.) Start with the
[native Overview preview](./mockups/ERP_Facelift_Native_Preview.html) and its
25 linked workspaces: they derive only from the exact released ZIP. The
[landing mockup](./mockups/ERP_Command_Center_Mockup_v2.html) and 25 design
mockups are a separate, optional Nessco Tech direction, not the installed palette.
**Owner decision, November 2:** get the native base UI working first; the owner
will manage later native theme, icon and button styling. The
former Reports and Directory mockups were removed because the package does not
create those pages; the Overview "All ERP workspaces" Quick Links replace the
directory. `tools/build_erp_mockups.mjs` builds the workspace screens from the
shipped package contract and fails if the landing icons, navigation, directory
or sample-list bindings drift from it. These HTML files are review artifacts,
not SharePoint pages. The native renderer also validates each List web part's
list/view/root tokens; matching labels alone are not sufficient.

**Design direction ("Nessco Tech"):** advanced technology, innovative, sleek and
crisp, for a telecom systems integrator that builds data server racks and
installs them on rigs. This optional direction uses only native means: a custom site
theme (navy `#10335e` primary, cyan-leaning tints, orange accent), a Compact
header with Neutral emphasis, an "ERP Workspaces" navigation menu, alternating
Strong/Soft/Neutral section emphasis for visual hierarchy, and Quick Links in
Tiles, List and Compact layouts with Fluent icons.

**Implementation rule:** every mockup must represent functionality and layout
that the selected SharePoint web parts and authorized connections can actually
provide. Do not invent custom forms, buttons, approval dialogs, cross-list
dashboards, rich interactions, or unsupported aesthetics. The package implements
the approved direction using native Text, Quick Links and List web parts. Links
navigate only; a proposed request or workflow is not presented as available
until its real destination and permissions exist.

The landing mockup follows the package's Overview canvas: grouped Quick Links,
the configured metrics List view, project/document/finding links, company and
calendar links, and the project-library directory. It does not substitute
hard-coded historic metrics or project rows for current tenant data. Workspace
mockups use configured list-view patterns, keep sample rows explicitly dated,
and use empty states where no evidence is available. Horizontal table scrolling
is labeled on narrow screens; SharePoint controls final responsive behavior.
Restricted areas remain visibly limited, but hiding navigation never replaces
permissions.

For a **new, unpublished version**, generate the native packages with
`python tools/build_erp_facelift_flow.py` and
`python tools/build_erp_facelift_restore.py`. Generate the offline facelift
preview only after building the matching package with
`python tools/build_erp_facelift_preview.py`, then generate the mockups and
versioned review ZIP with `node tools/build_erp_mockups.mjs`. The package and
review builders refuse an existing version; do not rebuild the shipped v1.1.10
or any archived version.
Extract the whole review ZIP so local workspace links work.
The preview is an approximation
derived from that package; do not redesign it independently or treat it as
actual tenant rendering. The preview takes nothing from the mockups or from
settings the package does not apply: the theme is not in the package, so
section emphasis is drawn in neutral greys and labeled with its packaged level;
Quick Links show the packaged layout and Fluent icon name (not a drawn glyph);
logo, site title, existing navigation and list rows are placeholders. Build/test results, generated package parity, tenant
import, restore, and visual/access acceptance are separate gates. No new
facelift deployment is authorized by a successful local build.

#### Quick-action launchpad

*Preserved record. October 23 update: the review bundle is now 26 screens; the separate Reports and Directory mockups were retired because the facelift package does not create those pages (see "Mockups and native-package alignment" above). The requested actions and their prerequisites below remain open requirements.*

**October 22 mockup review:** the user accepted the v2 landing-page direction
and Fluent action icons as the visual reference, not as a tenant deployment.
The complete [review bundle, since archived](./packages/archive/ERP_Mockup_Review.zip) then contained **28 linked
screens**: all 26 canonical portal workspaces, an Operations Reports page and a
searchable workspace directory (`ERP_Directory_Mockup.html`, since retired). Start from the
directory or [landing mockup](./mockups/ERP_Command_Center_Mockup_v2.html). Individual
workspace layouts remain review drafts, not approved designs or deployed apps.

Generate the pages, index and ZIP with `node tools/build_erp_mockups.mjs`.
The builder reuses the current landing mockup's styles, header and embedded
Fluent icons. Extract the entire bundle so cross-page links keep working.
Fonts are embedded; company logo/photo URLs still require Internet access.

Projects, Procurement, Requisitions, Document Control and Automation Health use
selected historical local evidence with dates and limitations. Reports uses
the previously confirmed weekly-publication milestone, not a live file query.
Other registers show explicit empty states rather than invented records;
absence of mockup rows is not evidence of an empty tenant list. Calendar has
working month navigation with no invented events or Outlook synchronization.
Financial Transactions, Employee Directory, Employee Expenses and Time Off
contain no private records; production permissions remain mandatory regardless
of whether navigation is visible. Prototype actions only show requirements.

Desktop/mobile browser tests passed across all 27 generated workspace pages:
search empty states, row details where provided, task dialogs, script errors
and page overflow. All 28 screens' local links and the ZIP contents were checked;
calendar month controls and directory category filters also passed. These checks
do not establish exact native tenant rendering, approved workflows, app-catalog
access or live deployment. No SharePoint pages, flows, permissions, messages or
business records were changed.

The Command Center should expose familiar Quick Links for common ERP tasks,
including **Request time off**, **Schedule a meeting**, and **Generate a report**.
A Quick Links web part is only navigation; each destination must be a real form
or workflow before it is presented as actionable. Until then, label it as planned
or unavailable rather than implying that a request was submitted. These primary
actions belong in a visually distinct, dedicated landing-page area, separate
from the KPI snapshots and workspace directory, directly below the landing-page
title so they are visible before users scan dashboard metrics.

The October 22 v2 mockup expands this into four proposed action families:

| Family | Proposed actions |
| --- | --- |
| Management and oversight | Review my approvals; generate an operations report; raise a project risk |
| Engineering and project controls | Request materials/services; submit a design for review; request a project change |
| Delivery, logistics and quality | Record a goods receipt; request a FAT/inspection; request a shipment |
| People and support | Request time off; schedule a project meeting; request IT/ERP support |

These are candidate workflow entry points, not implemented enterprise modules.
Only the existing manual operations report is confirmed; its portal launcher
still needs building. Each mockup tile opens an informational dialog, never
submits data. Production Quick Links would navigate to approved forms/apps;
the custom prototype dialog is not a feature of the current facelift package.
Cross-system approvals may require Power Apps/SPFx and tenant approval. Receipt
writes must be coordinated with the tracker importer; design review must not
modify source files; HR stays restricted; IT requests should use the authorized
service desk rather than establish a competing system. Validate each workflow's
schema, owner, authority and request budget before implementation.

- **Time off:** `ERP Time Off` is a restricted holding list, not an employee
  request form. Define authorized submitter access, manager approval, status and
  audit behavior, privacy/retention, and whether approved requests sync to an
  Outlook calendar. Do not expose the restricted list broadly to make the link
  work.
- **Meeting:** `ERP Calendar` has a prepared event schema, but no event-entry
  form or Outlook synchronization flow. Define event owner, attendees, timezone,
  visibility, duplicate handling, and which calendar is authoritative. Keep
  projected receiving dates distinct from confirmed receipts.
- **Report:** ERP Reporting is currently a manual Power Automate flow and has
  no in-page request launcher. A report request page/list and a permissioned
  flow handoff are needed before the link can generate a report. No email
  distribution is implemented.

The standalone Command Center mockup shows these as nonfunctional design
targets, not live actions. A deployable native page needs the existing portal
schema/views plus the underlying approved forms and flows; visual shortcuts do
not authorize writes, calendar sharing, or broadening restricted-list access.

#### Site-wide native facelift (separate owner deployment)

**Current release, 2026-11-03 15:05 UTC: v1.1.10 built, not deployed.**
v1.1.10 replaces v1.1.9, which was archived before any tenant run. It is
v1.1.9 plus these changes (the ERR-0056 open risk):

- Every canvas comparison in Facelift and Restore treats `'`, `&#39;`,
  `&#x27;` and `&apos;` as the same character. No live readback shows how
  SharePoint stores an apostrophe, and a library title written into the
  library directory could have one.
- The four privacy pages now say "This page inherits access from the site;
  it does not enforce separate restrictions." No packaged page text has an
  apostrophe.
- Restore v1.1.10 accepts v1.1.8, v1.1.9 and v1.1.10 backups (v1.1.3–v1.1.10
  in all).

The other 22 pages are the same as v1.1.9's (checked against the archived
v1.1.9 ZIP: the only other differences are version labels and the comparison
expressions). Recover with Restore v1.1.10 first (see "Failures and
recovery"); do not rerun the Facelift or clear the lock. The v1.1.10 Apply
recovers whether or not the four privacy pages stopped on November 2. Before
the Apply, check that no other page stopped (recovery step 2).

*Superseded 2026-11-03 15:05 UTC, kept for the record:*
**Current release, 2026-11-03 14:20 UTC: v1.1.9 built, not deployed.**
On November 2 the owner ran the v1.1.8 Preflight (passed, no site change:
26 pages, 57 views), then Apply. The Apply stopped at
`Migrated_Canvas_Mismatch` on ERP-Overview.aspx after writes (ERR-0056; see
"Observed v1.1.8 apply failure" below). The site is partly changed and the
failed run still holds `PortalRunLock`. v1.1.9 is v1.1.8 plus three changes:

- Every canvas comparison accepts the `;` SharePoint adds to the end of any
  inline style. v1.1.8 accepted it only on the two header colours.
- Navigation titles may come back with `&` spelled `&amp;`. This is a
  precaution; it was not observed live.
- Restore v1.1.9 accepts v1.1.8 and v1.1.9 backups (v1.1.3–v1.1.9 in all).

The 26 pages v1.1.9 writes are identical to v1.1.8's (checked against the
archived v1.1.8 ZIP). Recover with Restore v1.1.9 first (see "Failures and
recovery"); do not rerun the Facelift or clear the lock.

*Added 2026-11-03 14:45 UTC:* run the v1.1.9 Apply only if Overview was the
only page that failed on November 2. Check four pages in particular; they
are the only ones with an apostrophe in their text (ERP-Financial-Transactions,
ERP-Employee-Directory, ERP-Employee-Expenses, ERP-Time-Off). If any page
besides Overview failed, v1.1.9 would most likely fail on it again, so a fix
version is needed first. This is an open risk in ERR-0056, not an observed
failure (recovery step 2).

*Superseded 2026-11-03, kept for the record:*
**Current release, 2026-11-02 18:07 UTC: v1.1.8 built, not deployed.**
The owner approved the offline build, chose **Description option B**, and
approved the existing public hero image for this test build only. The last
loaded Restore remains **v1.1.3-r2** (owner-reported); do not assume a v1.1.7
Apply occurred. Review the [native preview](./mockups/ERP_Facelift_Native_Preview.html),
then import the new ZIPs into their matching existing flows and run Facelift
**Preflight only = Yes**. Do not run Restore as an installation step, and do
not run Apply without separate approval after Preflight.

Since v1.1.8 the Facelift independently captures the four companion lists/views during read-only
Preflight, saves their bindings, and resolves their own list/view/root tokens
in Apply and Restore. It does not change the shared legacy Portal token behavior.
Missing, duplicate or invalid companion prerequisites stop before writes:
`Companion_View_Missing_Or_Invalid`. Current backups are checked against their
canonical contract and independently captured view metadata:
`Restore_Companion_Contract_Mismatch`, `Restore_Companion_Binding_Invalid`,
`Restore_Companion_View_Mismatch`. Inspect the preceding Details output; do
not edit source lists or weaken the guard to bypass a stop.

**Description B:** neither current flow sends Description in a page MERGE.
The separate optional preservation attempt remains warning-only, followed by
mandatory critical-state readback. Restore records Description-only preflight
drift as `Restore_Description_Preflight`, rather than blocking recovery.
SharePoint may retain an automatic summary, especially when the original was
blank; this does not promise byte-for-byte Description restoration. Changed
content, publishing/checkout state or failed critical readbacks still stop.
The frozen r2 package and its original policy are unchanged.

**Historical shipping hold, 2026-11-02 17:16 UTC (fixed locally in v1.1.8):**
do not apply archived v1.1.7. The shipped
definition was simulated successfully, but four companion List web parts
bound to their page's primary list/view instead of their named destinations
(ERR-0052): Procurement exceptions -> PO Lines; Receiving receipts -> PO Lines;
Requisitions demand -> Requisitions; Documents register -> Source Documents.
The native preview matches all 26 packaged pages exactly, but renders labels,
not runtime rows, so it hides this binding error. Prepare Facelift v1.1.8 and
compatible Restore after authorization, regardless of the separate Description
policy choice. No new package was built in this review. The older deployment
instructions below do not override this hold; even a v1.1.7 read-only Preflight
pass cannot detect the defect.

**Connector replacement v1.1.10: use the existing authorized SharePoint connection.**
Do not rerun the superseded v1.0.0, v1.1.0 or v1.1.1 deployment packages. The replacement
consists of two manual Power Automate packages:

- [ERP Site Facelift v1.1.10](./packages/releases/ERP_Site_Facelift_v1.1.10.zip): deployment with a
  **read-only preflight by default**.
- [ERP Site Facelift Restore v1.1.10](./packages/releases/ERP_Site_Facelift_Restore_v1.1.10.zip):
  separate, owner-confirmed presentation recovery.

The v1.1.10 ZIPs are locally generated artifacts only; they have **not** been
imported into the tenant or used to restore/deploy the live site. (v1.1.9 was
never imported either; it is archived.)
*2026-11-03:* the archived v1.1.8 Facelift was imported; its Preflight passed
and its Apply stopped part-way (ERR-0056). Keep the
v1.1.3-r2 restore available for the known partial v1.1.2 run.
That recovery was reported complete; retain its backup and evidence. The v1.1.10
restore accepts v1.1.3 through v1.1.10 presentation backups; it
does not accept the v1.1.2 backup, which remains assigned to v1.1.3-r2.
Each v1.1.10 workspace canvas (unchanged from v1.1.8 except the privacy text on four pages) opens with a Strong title band, then places
its native List web part in the 8/12 left column and "Related workspaces" Quick
Links (List layout) in the 4/12 right column. Documents and Readiness also carry
the Compact "All ERP workspaces" directory. Every control in a section shares
one section emphasis. This is a
prepared layout, not tenant-verified responsive behavior. Offline workspace
previews are generated from the shipped package alongside the Overview preview.
The v1.1.10 Restore builder also requires the retained v1.1.3 through v1.1.9
Facelift ZIPs in `packages/archive/` for build-time validation only; it fails
explicitly if one is missing or duplicated in `releases/`. It does not inline
their canvases. Restore compares each live page with
the canvas rebuilt from that page's own backup, which keeps every flow
expression under Power Automate's 8,192-character limit. It accepts the Strong
(3) header v1.1.3–v1.1.6 applied and the Neutral (1) header v1.1.7–v1.1.10 apply.
**Do not import `ERP_Site_Facelift_Restore_v1.1.6.zip`:** one of its expressions
exceeds the 8,192-character limit. Use the v1.1.10 Restore for v1.1.3–v1.1.10
backups. `test_definitions_respect_power_automate_limits` now checks both
generated flows against the published action, nesting, variable, name and
expression limits, and checks for active script content.

Neither package requires a new Toolkit/PnP sign-in. The connection account must
still have the SharePoint permissions for the requested operations; preflight
cannot prove write permissions. Never weaken tenant consent or authentication.

The deployment applies the actual logo, Compact header with Neutral emphasis
(keeps the color logo legible), horizontal "ERP Workspaces" navigation, and native multi-section canvases on the **26 portal-owned pages**.
The overview uses standard SharePoint Text, Quick Links and List web parts;
workspace pages use those same native controls. No custom JavaScript, SPFx,
Power Apps, approval dialog, chart widget or automatic status/progress display
is added. Quick Links navigate to pages/libraries; they do not submit requests
or start flows. Prepared destinations remain unconnected until their forms and
workflows are separately implemented and approved. The calendar shows ERP list
entries only; Outlook sync, employee leave, Teams/email routing and approvals
are not connected. A privacy notice does not grant separate access: private
data requires independently configured and verified SharePoint permissions.
The overview hero references the public nesscogroup.com Data Centers image,
approved by the owner for v1.1.8/v1.1.9 testing only; v1.1.10 carries the
same image unchanged for the same test.
Before go-live, the owner must copy that approved image into ERP Site Assets
and supply the verified path. Update
`HERO_IMAGE_URL` in `tools/build_erp_facelift_flow.py` to the Site Assets path,
and generate a new-version package and its preview, never overwrite v1.1.10.

It styles ordinary portal views, operational-list
default views, and relevant visible document-library default views, preserving
existing custom formatters. Homepage activation happens after presentation
readback. Non-portal page bodies are deliberately preserved, not redesigned;
modern pages inherit the shared chrome. Hidden/system libraries and ERP Staging
are excluded. Business records, documents, list schemas, view queries/columns,
defaults, original links, existing permissions and operational flows are not
changed. The new backup folder alone receives unique caller-only permissions.

**Theme boundary:** automatic palette replacement is intentionally removed.
The connector route has no verified complete previous-palette capture, so it
does not apply a theme it cannot restore. The optional design mockup uses a custom
**Nessco Tech** theme: a SharePoint admin registers it once with
`Add-SPOTheme -Identity "Nessco Tech" -Palette <palette> -IsInverted $false`,
using the `theme.palette` values in `tools/build_erp_site_facelift.py`. The
site owner records the current selection, then chooses **Nessco Tech** in
**Settings > Change the look > Theme**. Strong page sections use the selected site's native theme.
This is not a pixel-identical installation of the standalone HTML preview.

**Import and first run:**

1. Confirm all Deploy/Refresh/Maintenance/facelift runs are inactive. Keep
   pages, views and navigation quiet throughout deployment or restoration.
   If the old facelift stopped at `Read_Logo_Asset`, its failure preceded any
   presentation write but may have retained `PortalRunLock`. Inspect that run
   and its `RunOwner`; remove only its matching inactive lock. Do not remove
   another run's lock or use a timeout as evidence of inactivity.
2. Verify the real JPG opens in Site Assets. The single run input defaults to
   `/sites/HoustonOperationsERP/SiteAssets/Nessco-Logo.jpg`.
   PNG/JPG files do not need renaming; supply a different server-relative
   SiteAssets path in that input if needed. The same setting drives the
   existence check, header write and readback. Image decoding is a browser check.
3. After the prior partial deployment is confirmed restored and the v1.1.10
  package is explicitly approved for tenant use, import deployment
  v1.1.10 as **Update** to the existing **ERP Site Facelift**
   only, or **Create as new** if it was never imported (disable the old copy).
  Import v1.1.10 **ERP Site Facelift Restore** as **Create as new** only if absent;
   otherwise **Update** that existing Restore flow. Map both to the
   existing ERP SharePoint connection. **Never update ERP Portal Deploy,
   Refresh, Maintenance, Intake, Reconciliation, or another working flow.**
   *2026-11-03:* the v1.1.8 Apply left a partial deployment (ERR-0056).
   Import and run Restore v1.1.10 for it first, as described under
   "Failures and recovery", before running the v1.1.10 Facelift.
4. Run deployment with **Preflight only (no changes) = Yes**. It reads logo,
   publishing rules, workspace ownership/state/ETags, view bindings, lock key,
   and unpaged list/navigation metadata. A passing `Preflight_Report` means
   **no POST, lock, backup, or presentation write occurred**. Check the imported
   conditions in the designer; v1.1.2 uses structured Boolean comparisons,
   not the old raw-expression conditions.
   **Missing Description markers no longer require editing all 26 pages.**
   An unmarked page must exactly match the original generated ERP title,
   complete canvas, layout and actual list/view bindings. Only equivalent
   SharePoint punctuation-entity encodings, `%20` for a space, and the `;`
   SharePoint adds at the end of an inline style are normalized. (v1.1.8
   accepted that `;` only in the two generated header colours, ERR-0056.)
   Changed content, extra controls,
   wrong bindings or a name alone cannot qualify. Existing marked pages still
   use the marker contract. Preflight never repairs Description or ownership.
   Apply may attempt warning-only preservation of a saved nonempty Description,
   but does not manufacture an ownership marker. The original Description
   and ownership evidence are saved in the backup.
  Failed state/ownership checks expose page-specific `Workspace_State_Details`
   or `Workspace_Ownership_Details` actions in their false branch.
5. Only after a separate explicit owner approval for tenant apply and a passing
  preflight, run again with **Preflight only = No**. It repeats
   preflight, acquires the unique run lock, creates
   `SiteAssets/ERP-Facelift-<run ID>`, restricts access, writes
   `presentation-before.json`, and parses/read-verifies that backup before any
   presentation changes. Pages are rechecked under the lock. Each page update
   requires its current ETag, including connector response-header ETags; missing
   ETags stop during read-only preflight. No wildcard page updates are used.
6. The flow verifies migrated canvases, retained formatters, exact navigation
   titles/URLs, header and homepage. Keep `created-menu.json`,
   `activation-ready.json`, and `activation-observed.json` with the original
   backup. The first activation journal is saved **before** switching home;
   the second records verified activation before audit/lock release.
   **v1.1.2 hardening, with later Description policy superseding its strict check:**
   publish readback uses the same narrow equivalent-HTML
   normalization as legacy recognition, checks all written page fields plus
   unchanged Description, and verifies published/no-checkout state. Restore
   uses equivalent checks, rather than failing on harmless HTML re-encoding.
   Every file journal is explicitly serialized as JSON text. Tests now honor
   REST `$select` projections; web/home comparisons inspect business fields,
   not transport annotations. View formats are rechecked under the lock before
   branding, navigation is rechecked before menu creation, and the previous
   homepage is rechecked immediately before activation.
7. A fully completed deployment writes the versioned **ERP Portal Audit**
   completion and releases only its own lock. Run **ERP Portal Refresh**.
   Verify the site root, desktop/mobile layout, logo, library links, native list
   interaction, snapshot time and ordinary-user access in the browser.

**Failures and recovery:**

- This is **not a transaction**. A failure after writes can leave a partial
  facelift. In particular, an audit or lock-release failure can occur with the
  new homepage already active. `Failure_Recovery_Details` reads and reports the
  actual homepage; a failed run is never described as an automatic rollback.
- POST retries are disabled. Ambiguous create/publish responses require owner
  inspection; do not repeatedly resubmit or delete locks blindly. A failure
  before backup creation can retain a lock without a usable backup.
- Once every relevant run is inactive, run **ERP Site Facelift Restore** with
  the full server-relative original backup-folder path and explicitly confirm
  inactivity. Use the v1.1.3-r2 Restore for the known v1.1.2 backup; use
  v1.1.10 Restore for supported v1.1.3–v1.1.10 backups. The restore validates
  private-folder access, site/schema/version,
  original deployment identity, the exact canonical page set, current page/view
  presentation, and navigation identity before writes. It accepts the failed
  deployment's retained lock or acquires its own if none exists; another owner's
  lock stops it.
- Restoration puts back saved page fields and publishing, formatters, header
  and homepage, and removes only the recorded new menu. Changed page titles/
  canvases/layouts, new custom formatting, changed chrome, or later menu links/
  descendants stop recovery rather than overwrite those edits. An ambiguous
  menu create with no saved `created-menu.json` also stops for manual review.
  Pages use ETag-guarded writes. View/web/navigation APIs use compare-before-write
  checks, **not atomic concurrency guarantees**; the quiet maintenance window
  remains mandatory, including during publish calls.
- A restored run saves a completion journal and releases its verified lock.
  Failed restores retain recovery evidence and report the actual homepage.
  A lock acquired by a restore is owned by the backup's deployment run, so after
  the cause of a failed restore is fixed the same Restore can be rerun with the
  same backup folder; it rechecks every page and view before writing again.
  Backups and prior deployment audit entries are retained. Restoration does not
  reset the deployment's version-replay guard or undo a separately selected
  browser theme. **The v1.1.10 restore accepts v1.1.3 through v1.1.10 backups.**
  Use the v1.1.3-r2 Restore for the known v1.1.2 partial apply. Backups from
  v1.1.0/v1.1.1 require their matching older recovery tools and owner review;
  they are not accepted by this restore.

**Observed v1.1.8 apply failure (November 2, ERR-0056):** run
`08584079600920279319170262862CU20` stopped at `Migrated_Canvas_Mismatch` on
ERP-Overview.aspx ("SharePoint did not retain the expected title, canvas,
layout or published state"). The `json()` InvalidTemplate error in the run
history is how a readable stop appears. The owner's `Read_Migrated_Canvas`
output shows the page saved and published: title, Home layout, published,
not checked out. After the allowed normalization, the only difference was the
hero image style: SharePoint stored it with a `;` added at the end
(`max-height&#58;420px;`). v1.1.8 accepted that `;` only on the two header
colours, and the local simulator added it only there, so the tests passed.
From the flow order (DERIVED, not observed): the header and the pages were
written; view styling, the menu, the homepage switch and the lock release did
not run, so `PortalRunLock` is still held. The other 25 pages were probably
written and verified (INFERRED; their results were not supplied).

Recovery (owner steps; the assistant takes no tenant actions):

1. Do not rerun the Facelift and do not delete `PortalRunLock`.
2. From the failed run, send `Failure_Recovery_Details` and
   `Read_Site_Presentation`, and say whether any other page failed. Say which
   Restore version is imported and whether it is on (ERR-0014). To see which
   pages failed, open the `Migrate_Workspaces` loop in the run and go
   through its iterations: a failed one is marked red and its PORTAL STOP
   names the page. Check these four pages in particular, because they are the
   only ones with an apostrophe in their text (ERR-0056 open risk):
   ERP-Financial-Transactions, ERP-Employee-Directory, ERP-Employee-Expenses
   and ERP-Time-Off. *2026-11-03 15:05 UTC:* v1.1.10 covers those four, so
   their result no longer blocks recovery. Any other failed page still does
   (step 5).
3. Import Restore v1.1.10 as **Update** to the existing ERP Site Facelift
   Restore flow (**Create as new** only if absent), map the existing ERP
   SharePoint connection, and turn it on.
4. In a quiet window, run it with **Backup folder server-relative path** =
   `/sites/HoustonOperationsERP/SiteAssets/ERP-Facelift-08584079600920279319170262862CU20`
   and **I confirmed all portal/facelift runs are inactive** = Yes. It takes
   over the failed run's lock (`Keep_Failed_Deployment_Lock`) and releases it
   only after it saves RESTORED; if it stops, the lock stays. Expect RESTORED,
   or RESTORED_WITH_WARNINGS for Description only. If it stops, send
   `Restore_Preflight_Problems` or the named Details output; do not rerun it
   blindly.
5. After RESTORED, import Facelift v1.1.10 as **Update** to the flow that ran
   on November 2. Run it with **Logo server-relative path** = the value used
   on November 2 (advised: `/sites/HoustonOperationsERP/SiteAssets/Nessco-Logo.jpg`)
   and **Preflight only (no changes)** = Yes; once that passes, run Apply
   (Preflight = No) in a quiet window. Run the Apply only if step 2 showed
   that no page other than Overview and the four privacy pages failed on
   November 2. If another page failed, stop and send its PORTAL STOP: no
   known cause explains it, so it would most likely stop again (ERR-0056).
   Restore and the Preflight are safe to run either way. Never rerun v1.1.8
   or v1.1.9. (*Superseded 2026-11-03 15:05 UTC:* this step used v1.1.9 and
   required Overview to be the only failed page.) *2026-11-03 15:55 UTC:*
   "after RESTORED" applies to the Preflight too. A Preflight run before
   Restore stopped safely with `Workspace_Ownership_Unverified` and no
   writes, because the v1.1.8 pages are not original ERP pages (ERR-0056).

`test_v118_overview_style_semicolon_partial_apply_restores_then_current_release_applies`
replays this sequence in the simulator with the archived v1.1.8 ZIP: v1.1.8
stops on Overview after writing all 26 pages and the header, Restore v1.1.10
puts everything back, v1.1.10 Apply completes and Restore undoes it again. It
also replays the case where SharePoint stores the apostrophe as `&#39;` or
`&#x27;`, so the four privacy pages stop too.
`test_library_title_apostrophe_applies_and_restores_in_any_sharepoint_spelling`
applies and restores a site with a library titled "Owner's Files" in all four
apostrophe spellings. This is local evidence, not tenant acceptance.

**Observed v1.1.2 apply failure (October 20):** Overview and Document Control
were written and published, then failed canvas verification because SharePoint
encoded spaces in library `href` URLs as `%20`. The supplied readback showed
correct titles/layout/published state; this was not proof of corrupted pages.
v1.1.3 encodes spaces in directory URL attributes before generating content,
without changing visible text or broadly ignoring whitespace differences.
Its restore canonicalizes only exact recorded library URL attributes in older
v1.1.2 backup directories, so equivalent live links pass recovery validation.
The v1.1.3 restore ZIP was rebuilt after a tenant import rejected Parse JSON
schema `pattern` keywords (`ActionSchemaNotSupported`). Identifier character
and length validation now runs in explicit conditions before constructing
REST requests; no `pattern`/`patternProperties` keywords remain in that schema.
Use the rebuilt download rather than a previously downloaded v1.1.3 restore ZIP.

**v1.1.3-r1 Restore (October 23):** the first tenant run of v1.1.3 Restore
against the real v1.1.2 backup stopped at `Restore_Backup` (schema validation,
before any write): SharePoint omits null fields, so 25 pages had no
`Description` and 29 views had no `CustomFormatter`, which the schema required.
`tools/build_erp_facelift_restore_v113r1.py` derives
`ERP_Site_Facelift_Restore_v1.1.3-r1.zip` from the archived v1.1.3 ZIP and
removes only those two `required` entries; every later check already treats an
absent value as empty. The v1.1.7 Restore generator has the same fix. Import
r1 as an **Update** of the existing ERP Site Facelift Restore flow, then rerun it
with the same backup-folder path. The real backup validates with 0 schema
errors, and a simulated v1.1.2 deploy (complete and partial) restores fully.
Never rerun deployment over the partial apply or delete its lock blindly:
retain the original backup folder, inspect the failed run, and use the updated
restore after all relevant runs are inactive. Older restore packages should
not be used for this observed URL-encoding case. r1 is superseded by r2.

**v1.1.3-r2 Restore (October 24):** the tenant run of r1 stopped at
`Preflight_Restore_Pages` → `Require_Restore_Page_Unedited` on one page
without saying which page or check (no writes). Rather than fix only that,
`tools/build_erp_facelift_restore_v113r2.py` builds
`ERP_Site_Facelift_Restore_v1.1.3-r2.zip` as r1 plus the shared hardening in
`tools/facelift_restore_hardening.py`, which the v1.1.7 Restore generator also
applies:

- Preflight checks every page and view and, before any write, stops once with
  the full list in the `Restore_Preflight_Problems` output (for example
  `Page ERP-Projects.aspx failed: title canvas`).
- Canvas comparisons also treat `%20` as a space. A page at most two list-item
  versions past its backup (the facelift's own write + publish) is accepted
  even if SharePoint re-serialized its content; a page edited by a person
  further than that is still refused. File, checkout, publish level,
  description and ownership stay strict.
- Null and empty `Description`/`CustomFormatter` compare equal; view writes
  send `""` instead of null.
- **ERP-Overview (October 23 r2 run):** the first r2 run stopped at preflight
  with only `Page ERP-Overview.aspx failed: canvas description` (no writes).
  Overview is the one page carrying a Description (the
  `NESSCO-ERP-PORTAL-1 | 1.0.2` marker Portal Deploy writes together with
  the canvas). v1.1.2 wrote Overview's canvas *without* Description, so on
  publish SharePoint re-derived the Description from page text as a separate
  update, which also moved the page past the two-version window. Nobody
  edited it. Pages whose backup Description carries the portal marker are
  generated content, so title/canvas/layout/description drift on them no
  longer blocks the restore (file, checkout and publish checks still apply),
  and a page restore now writes the saved Description together with the
  canvas whenever the backup has one, attempting to preserve the marker Portal
  Deploy requires (pages without one are not sent a Description). The v1.1.7 Facelift likewise sends
  an existing Description with the canvas.
- **ERP-Overview Description (October 24 r2 run):** the next run passed
  preflight, restored Overview's title, canvas (byte-identical), layout and
  published state, then stopped at `Verify_Restored_Page` only because
  Description was still SharePoint's October 20 auto text: **publish re-syncs
  the list-item Description from SharePoint's stored page description**,
  discarding the Description sent with the canvas. Description is therefore no
  longer a reason to rewrite a page nor a blocking restore/facelift readback check.
  After each page (`Restore_Page_Description`, and `Keep_Workspace_Description`
  in the v1.1.7 Facelift) a saved Description is re-applied with
  `ValidateUpdateListItem` (`bNewDocumentUpdate: true`, requesting a system
  update rather than a new document version). The entire optional read/update
  attempt is guarded: read failures, update failures and timeouts are recorded
  as warnings, not treated as successful repairs. HTTP 200 field errors
  (`HasException`/`ErrorMessage`), unexpected response shapes, and a Description
  that still differs on readback are also explicitly recorded.
  After the attempt, a fresh read **must** verify the page's title, canvas,
  layout, published level and checkout state again. If that read fails or
  critical page state differs, the run stops without claiming completion.
  This does not assume the metadata operation leaves the page published.
  Warnings include the page name and stage, appear in `PresentationWarnings`,
  and persist in `restore-complete-<run>.json` (status
  `RESTORED_WITH_WARNINGS`) or the failure journal. The v1.1.7 Facelift records
  them in `activation-observed.json` as `HOMEPAGE_VERIFIED_WITH_WARNINGS`.
  A Description warning means presentation recovery is verified, not that the
  ownership marker was recovered; review it before a later Portal Deploy.
- **Readable stops:** loops cannot use Terminate, so deliberate stops are
  expressions that cannot evaluate. They used `int('PORTAL STOP: …')`, whose
  error ("cannot be converted") hides the message. Facelift/restore stops now
  write the reason to a preceding `<stop-action>_Details` Compose, then fail
  through `json(outputs('<stop-action>_Details'))`. The Details output is
  readable regardless of how the tenant formats the expression error;
  tenant-specific `json()` error wording is not assumed. Page-readback stops
  name the page.
- The site logo is written only when it differs from the backup and is
  verified case-insensitively; a group site's default logo
  (`…/_api/groupservice/getgroupimage?…`, the real backup's value) matches any
  group-image URL SharePoint reads back. A chrome readback failure records
  `Restore_Chrome_Details`. Read-only web properties are not sent.
- A restore lock is owned by the backup run, so a restore that fails part way
  can simply be rerun with the same backup folder (r1 blocked itself).
- Restore checks Site Pages approval/mandatory-checkout policy before any
  writes, matching the Facelift's existing publishing guard. A changed policy
  stops at `Require_Restore_Standard_Publishing`, instead of discovering the
  problem after modifying a page. No tenant policy is changed.
- Failure details and explicit termination still run if the recovery homepage
  read fails. A denied failure-journal write does not prevent Restore's
  explicit failed status. Completion-journal and lock-release failures remain
  failures, not warnings; both are covered by same-backup rerun tests. Writes
  are not blindly retried after an ambiguous response.

Import r2 as an **Update** of ERP Site Facelift Restore and run it with the
same backup-folder path and the inactivity toggle on. After the October 24
partial run, a rerun is allowed (the lock belongs to the backup run) and
Overview, already restored, is not rewritten. If it stops at
preflight, open `Restore_Preflight_Problems`; nothing has been changed.
Simulated v1.1.2/v1.1.3 deployments with SharePoint-style entity encoding,
`%20` encoding, re-serialization and ETag bumps (complete and partial) restore
fully, mid-write restore failures rerun cleanly, and all 26 pages of the real
v1.1.2 backup pass the new preflight. The v1.1.7 Facelift's canvas
verification also treats `%20` as a space so the same encoding cannot stop
a later deployment part way.

Generators: `python tools/build_erp_facelift_flow.py` and
`python tools/build_erp_facelift_restore.py`. Focused tests:
`python -m unittest discover -s tests -p 'test_erp_facelift*.py'`.
Offline checks exercise structured condition branches, header/body ETags,
text/JSON/binary backups, 412/title/layout races, partial/late failures, restore
validation, all 26 unmarked legacy pages, and preservation of later edits.
The shipping-hardening pass also injects optional metadata read/update failures
and timeouts, HTTP 200 field errors, ignored updates, unexpected/verbose response
shapes, post-update draft/checkout/content changes, and recovery-log failures.
Its six-suite run passed 86 tests at the time (87 after the October 23 audit); the 18-scenario r2 deployment/restore matrix
passes, including zero-write refusal of the tested human edits and same-backup
recovery after partial writes. ZIP checks cover expression syntax/length,
dependency names, unique action names and nesting (maximum 7, below the limit
of 8). These are local checks, not Power Automate service-side import validation.
Tenant attempts have already exposed import and REST-readback differences;
the v1.1.2 partial apply above is live evidence, not an offline-only build.
**Successful import of the rebuilt Restore, completed recovery/redeployment,
designer checks and final visual/access acceptance remain unconfirmed.**

**October 23 r2 result and v1.1.7 cross-flow audit.** The rebuilt r2 Restore
ran successfully end to end. The site is back on its pre-v1.1.2 presentation:
the CollabHome homepage and Portal v1.0.2 page canvases. The broken "Nessco
logo" image on restored pages is original Portal Deploy content, which points
at the nonexistent `/SiteAssets/Nessco/nessco-logo.png`; v1.1.7 replaces those
canvases. Portal Refresh and Maintenance never write pages.

v1.1.7 was then compared with tenant exports and live-run packages, and the
facelift simulator now enforces Power Automate's strict semantics: `x['k']`
fails on a missing key or a null object, array indexes must be in range, and
`contains`/`first`/`last` fail on null. All 1.1.7 accesses already use `?[ ]`.
The audit found one fault class that would have stopped a live apply after
the pages were migrated. SharePoint reads URLs back lowercased or as absolute
URLs; on this group-connected site the live `SiteLogoUrl` came back as a
lowercase `getgroupimage` URL. Changes:
- URL comparisons are now case-insensitive and treat `%20` as a space. This
  covers the logo, workspace navigation links and the Restore menu checks.
- A logo that still differs, such as the group image, is recorded in
  `PresentationWarnings` (`Check_Site_Logo`, state
  `HOMEPAGE_VERIFIED_WITH_WARNINGS`) instead of stopping the run. Header
  layout, emphasis and navigation settings remain mandatory.
- The 1.1.7 Restore accepts the original or applied logo under the same rules.

The r2 ZIP is frozen. Its builder pins the expressions that ran live and
refuses to write any other bytes, so shared helper changes and test runs
cannot alter it. SHA-256 values:
- `ERP_Site_Facelift_Restore_v1.1.3-r2.zip`: `69e645a62b31c80ca9ac3747367f8a0a4940447760a6f7f1d9c58a5e5ed1aee9`
- `ERP_Site_Facelift_v1.1.7.zip`: `74483fffe6fc61cad974aac7ee34b8704436cb935e32a7ad3bffbb76c4cb3cd3`
  (superseded by the October 23 ownership fix below)
- `ERP_Site_Facelift_Restore_v1.1.7.zip`: `760bea512e54215129cb6179899130f5f0e8066ae8f099d13c2dfc65cecc25e1`
  (superseded by the October 23 ownership fix below)

Validation: the six-suite run passes 87 tests (89 after the October 23 ownership fix), the r2 matrix passes, and
the flow audit shows no syntax or length errors and no new constructs
compared with live-proven flows.

**October 23 v1.1.7 Preflight-only stop: Overview ownership.** The first
v1.1.7 Preflight-only run stopped at `Preflight_Workspaces` iteration 1 of 26
(ERP-Overview) with `Workspace_Ownership_Unverified`. This was a deliberate
guard stop; nothing was written and the lock was released. Cause, confirmed
against the real backed-up page:
- Overview was the only page carrying the `NESSCO-ERP-PORTAL-1 | 1.0.2`
  Description marker. After r2 restored it, SharePoint replaced the Description
  with an automatic page summary (r2 reported this as `RESTORED_WITH_WARNINGS`),
  so the marker path no longer applies.
- Overview had also been saved in the SharePoint page editor before the
  October backup. The editor re-serializes the hidden `data-sp-controldata` /
  `data-sp-webpartdata` JSON attributes (key order, `zoneId`,
  `contentVersion`, encoded punctuation) and appends an empty
  `pageSettingsSlice` control. All visible text, links and bindings were
  unchanged, but the exact-canvas path requires a byte match, so neither
  ownership path passed. The other 25 pages still match exactly.

Fix (v1.1.7 Facelift and v1.1.7 Restore; r1/r2 unchanged): a third ownership
path, `editor-resaved-legacy-canvas`. Both the expected Portal canvas and the
live canvas are stripped of only those two JSON attribute values (two `Select`
actions using live-proven `split`/`skip`/`join`), then must be **equal**,
or equal with only the editor's empty settings control added before the final
`</div>`. Title, `<div></div>` layout and the list/view GUID bindings are still
required. `Workspace_Ownership_Details` now reports control counts and stripped
text lengths. Checked against the real backup: all 26 pages pass (Overview as
editor-resaved, 25 exact), and changed heading, header text, link, appended or
inserted content, an extra section, extra attributes, list GUID, view GUID,
title and layout are each rejected. The tests now include an editor-resave
simulation matching the real format.

New SHA-256 values (r1 `b95cc1a1…` and r2 `69e645a6…` unchanged):
- `ERP_Site_Facelift_v1.1.7.zip`: `813db7dfc268e85100b87db3e935eb073704ba0cb738162aa5bdcb22343f59c7`
- `ERP_Site_Facelift_Restore_v1.1.7.zip`: `c543e0670caf08dceebe2249d6a246ef9552262184245a72a2a02907a9320fc6`

The package-derived preview is byte-identical to the previous build. Next gate:
import both rebuilt 1.1.7 ZIPs as **Update** and rerun **Preflight only = Yes**.

**Alternative: PnP owner deployment once approved authentication is available**

The following is the older, separate PnP route, **not the optimized connector
replacement**. Do not run it alongside either connector flow. It still requires
a local PNG and tenant-approved authentication; the cloud JPG setting above
does not change its inputs. Its mocked tests do not certify live rollback or
protection against concurrent edits. Prefer the v1.1.7 connector packages for
the current rollout; review/revalidate the PnP alternative before future use.

The original Portal Deploy is additive; **it is not a site redesign**, and
`ERP_Portal_Preview.html` is not an installable SharePoint theme. The approved
facelift uses native SharePoint, covers document-library presentation as well as
ERP workspaces, and makes the redesigned overview the site's default homepage.
No SPFx package, custom-script injection, or app catalog is used.

[`powershell/ERP Site Facelift.ps1`](powershell/ERP%20Site%20Facelift.ps1) is the separate, self-contained site-owner deployment.
Run it **after Portal Deploy succeeds**, while all Deploy/Refresh/Maintenance
runs are inactive. It:

- Applies a navy Nessco site theme, a strong compact header with the actual
  uploaded logo, and horizontal navigation across the modern site.
- Rebuilds all portal-owned ERP workspace pages with native colored sections,
  three-column workspace shortcuts, existing list/view bindings, and a directory.
- Styles ordinary ERP workspace views and the existing default views of visible
  document libraries. Document fields, queries, folder scopes, sort/grouping,
  paging, defaults and file locations are not changed. Existing custom document
  formatting is explicitly reported and retained.
- Adds an **ERP Workspaces** navigation group without deleting existing links.
- Switches the site's default to `SitePages/ERP-Overview.aspx` **at the end**.
  Existing links to `CollabHome.aspx` still work.

Other existing modern pages receive the shared site theme/header/navigation;
their authored page bodies and draft/published states are not rewritten.
Classic pages, custom web parts and embedded third-party content may not honor
modern branding. This is a cohesive native facelift, **not** a pixel-identical
deployment of the standalone HTML preview or a rewrite of every authored page.
Business records, documents, permissions and existing flows are preserved;
the script does not connect future modules or run Refresh automatically.

**Requirements:** PowerShell **7.4.6+**, PnP.PowerShell **3.1.0**, a site-owner
account, a real local Nessco PNG logo, and a tenant-approved Entra application
client ID for interactive PnP sign-in with delegated SharePoint permissions
sufficient to manage the site. This app ID is not a secret. The Power Automate
connection cannot be reused for this sign-in. If no approved app exists, have
the Microsoft 365 administrator provision/approve one first; do not supply a
password or client secret. Theme/site policy may require administrator approval.

In **PowerShell 7**, from the directory containing the downloaded script:

```powershell
Install-Module PnP.PowerShell -Scope CurrentUser -RequiredVersion 3.1.0

$clientId = 'YOUR-APPROVED-ENTRA-APPLICATION-CLIENT-ID'
$logo = 'C:\Branding\nessco-logo.png'

# Connected read-only preflight; no tenant writes and no backup directory created.
& '.\powershell\ERP Site Facelift.ps1' -ClientId $clientId -LogoPath $logo -WhatIf

# Applies the site-wide presentation and changes the default homepage.
& '.\powershell\ERP Site Facelift.ps1' -ClientId $clientId -LogoPath $logo
```

The script prompts before applying changes. It stops before branding changes
if a portal lock, unowned/missing portal page, draft/checked-out portal page,
page-library approval/checkout requirement, missing list/view, or nonstandard
library default view is found. Publish/review any owned-page edits first.
It takes the same required-unique portal lock as the three flows and rechecks
the inventory under that lock. A failure retains the lock for owner review.

Each actual deployment saves a uniquely named local backup under
`ERP-Facelift-Backups`: exact prior page canvases, layout types, homepage,
header/navigation settings, view formatting, a composed-look/navigation
provisioning template, and a deployment journal. Keep this directory private
and retain it; it contains site content/structure. No presentation changes are
made if the backup fails. SharePoint changes are **not transactional**: pages
and branding may already be updated when a later step fails.

After successful deployment, run **ERP Portal Refresh**, open the site root,
and verify the new homepage, header/logo, desktop/mobile navigation, dashboard
snapshot timestamp, document library links and intended users' access.
Other page bodies should still contain their original content. Verify the
actual tenant rendering; offline mocks do not prove visual or policy acceptance.
The existing Deploy/Refresh/Maintenance ZIPs do not need reimporting for this
facelift. A later Portal Deploy preserves existing owned page bodies.

**Restore/reapply:** the script deliberately refuses a second application if
its **ERP Workspaces** menu already exists, rather than duplicating navigation
or silently overwriting later edits. After confirming all portal runs and
facelift processes are inactive, restore the recorded backup if needed:

```powershell
& '.\powershell\ERP Site Facelift.ps1' -ClientId $clientId `
    -RestoreBackup '.\ERP-Facelift-Backups\THE-DEPLOYMENT-GUID'
```

Restore prompts, refuses a lock owned by another run, restores the prior
homepage/owned page bodies/view formatting/composed look/header, and removes
only its recorded navigation group (stopping if someone has added child links).
It retains the uploaded logo asset. The backup's journal must record a completed
backup; incomplete backups require manual owner recovery. A restore can
overwrite edits made to those owned pages **after** the backup, so review them
first. Restore is not an unattended undo and makes no changes to business
records or source flows. After a successful restore, a new facelift run can
take a fresh backup and apply again.

Generator: `tools/build_erp_site_facelift.py`; editable PowerShell source:
`tools/erp_site_facelift.template.ps1`. Regenerate the self-contained download
with `python tools/build_erp_site_facelift.py`. Execution/contract tests:
`python -m unittest discover -s tests -p 'test_erp_site_facelift.py'`.
Local validation includes executing the deployment/restore against mocked PnP
services and checking the installer command names/parameters against the real
PnP.PowerShell 3.1.0 module. No tenant branding or page writes have been executed
from this workspace.

#### Original additive portal packages

The October 20 user-approved build provides a broad, expandable operations
portal using standard SharePoint connector operations and native modern List
web parts. It is not a Power BI application, SPFx installation, or custom-script
page. Existing operational lists stay authoritative for their existing flows.
Prepared future destinations do not imply their importers or business rules exist.

**Deliverables**

- `ERP_Portal_Deploy_v1.0.2.zip`: create destination/control lists, validate
  existing dependencies, add named views, publish workspace pages, and add one
  **Houston ERP Portal** Quick Launch link.
- `ERP_Portal_Refresh_v1.0.2.zip`: read existing sources, build a new complete
  metrics generation, then switch the dashboard view to that generation.
- `ERP_Portal_Maintenance_v1.0.2.zip`: propose and execute only explicitly
  approved recycling of retired portal metric generations.
- `powershell/ERP Portal.ps1`: optional self-contained Windows builder; uses the already
  installed Python interpreter and an existing ERP flow export as a read-only
  package template. It does not install a worker or require additional packages.
- `schema/ERP_Portal_Schema.json`: versioned destination field definitions, stable
  source-identity conventions, private-area list and protected existing IDs.
- `mockups/ERP_Portal_Preview.html`: responsive design illustration, explicitly marked
  as an October 20 inventory baseline, **not live data** or an exact screenshot
  of tenant-rendered SharePoint. Native SharePoint controls the final layout.

The generator is `tools/build_erp_portal.py`; connected offline tests are in
`tests/test_erp_portal.py`. No existing flow definition or connection is updated
by these three packages.

**Quick guide: how, when and why to run the portal flows**

Think of these flows as **Build -> Update -> Housekeeping**.

| Flow | Why you run it | When to run it |
|---|---|---|
| **ERP Portal Deploy** | Builds the portal pages, lists, views and navigation link. | Run for initial setup, not daily. |
| **ERP Portal Refresh** | Reads existing ERP records and updates dashboard cards and charts. It does **not** import PDFs or update PO Lines. | Run after Deploy succeeds, then whenever the dashboard needs updating. |
| **ERP Portal Maintenance** | Identifies old dashboard snapshots and can recycle approved, eligible ones. It does **not** organize or delete business documents. | Leave it alone during initial setup; review it after portal acceptance. |

To run a flow in **Power Automate**:

1. Select **My flows**, then click the flow's name.
2. Click **Run**, then **Run flow** if prompted.
3. Check its **Run history** and wait for **Succeeded**.
4. If it says **Failed**, stop and inspect/share the first failed action's
   error before rerunning. Failed portal runs can retain a safety lock; do not
   clear it without confirming that all portal runs are inactive.

For the first setup, run **ERP Portal Deploy**, wait for **Succeeded**, then run
**ERP Portal Refresh** and wait for **Succeeded**. Open the Houston Operations
ERP SharePoint site and select **Houston ERP Portal** in the site navigation.
If a flow is missing from **My flows**, import its ZIP using **Import Package
(Legacy)**, select **Create as new**, and choose the existing SharePoint connection.
Importing a package does not run it.

**Run only one portal flow at a time.** All three packages are manual; they do
not run automatically. Keep Maintenance manual and choose any Refresh schedule
only after verifying the dashboard and measuring shared daily request usage.
Refresh requires the lists created by Deploy: a missing **ERP Portal Control**
list means setup is not complete. Do not create that list manually.

**Dashboard freshness and recurrence**

Native list views show current stored records when loaded/reloaded; they do
not require Portal Refresh and do not promise automatic browser updates.
Summary cards and charts show the last successfully published Refresh snapshot.
Refresh does not ingest source PDFs, update PO Lines or make unconnected
modules operational.

The October 20 discussion recommended **every two hours initially**, only after
successful manual acceptance and measured shared request use; hourly could be
considered later. This was a recommendation, not a configured recurrence.
The current packages remain manual.

| Proposed interval (24-hour operation) | Runs/day | Modeled SharePoint connector calls/day |
|---|---:|---:|
| Every minute | 1,440 | 74,880 |
| Every 10 minutes | 144 | 7,488 |
| Every hour | 24 | 1,248 |
| Every two hours | 12 | 624 |

The model is **253 workflow actions, including 52 connector calls per Refresh**
at the October 20 data volume. Connector calls alone are not the owner's
licensing/request consumption: other actions, pagination, retries and other
flows matter. Do not use 624 connector calls as proof that a two-hour schedule
fits the shared approximately 6,000-request allowance. Measure before enabling
recurrence. A 1-10 minute requirement needs an approved incremental/event-driven
design, not merely a faster timer on this full-snapshot flow.

**Historical recovery from the initial v1.0.0 formatting failure**

This Portal Deploy recovery preceded the recorded successful v1.0.2 Deploy.
It is not the recovery procedure for the later partial **Site Facelift** apply;
use the dedicated Restore procedure above for that case.

The first tenant Deploy failed in **Apply Dashboard Formatting**. SharePoint
reported `System.Xml.XmlException` beneath a connector 502: the chart width
expression contained a raw less-than sign. v1.0.2 uses the equivalent
`0 > [$MetricValue]` comparison, preserving the zero/negative/maximum guards
without that XML-sensitive character. v1.0.2 also adds Nessco logo support on
all portal pages using a Site Assets path. Local regression tests now check
formatter XML roundtrips as well as resuming a partially provisioned deployment.

1. Import the v1.0.2 Deploy package as an **Update** to the existing **ERP Portal
   Deploy** flow, selecting its existing SharePoint connection. Do not update any
   operational flow. Already-imported Refresh/Maintenance need no replacement
   for this correction path; new imports can use the matching v1.0.2 ZIPs.
2. Confirm the failed Deploy has ended and no Deploy, Refresh or Maintenance
   run is active. Do not resubmit the old failed run; it uses the old definition.
3. Open **ERP Portal Control** through SharePoint **Site contents**. Inspect the
   row titled **PortalRunLock** and confirm its **RunOwner** matches that failed
   Deploy's run ID (in its run-history URL). Only then delete that single lock
   item. Do not delete the list, other control rows or any Reconciliation lock.
   If ownership does not match, stop and investigate instead.
4. Start a new run of the updated **ERP Portal Deploy** flow. It reuses the
   already-created lists, fields, module records and named views; there is no
   need to delete them or start the site setup from scratch.
5. After Deploy succeeds, run Refresh and continue visual/access acceptance.

**Original additive-portal logo path versus current facelift logo**

- Original Portal Deploy v1.0.2 references
  `/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png` in its page bodies.
- The later connector facelift uses the actual uploaded JPG, default
  `/sites/HoustonOperationsERP/SiteAssets/Nessco-Logo.jpg`, through its logo input.
  It uses that input for the existence check, shared site header and readback.
  Do not rename a JPG to PNG or create a second asset to follow the old instructions.
- Normal Portal Deploy reruns preserve existing page bodies; they do not
  migrate the old image reference. Use the explicit facelift migration and
  verify the image in the browser. The offline HTML preview still references
  the original server-relative PNG and cannot prove that the tenant logo loads.

**Historical initial portal deployment and acceptance**

Portal Deploy success is already recorded. These are first-installation
instructions, not today's next action or permission to create duplicate flows.
For the existing partial facelift, use its dedicated recovery procedure instead.

1. Retain the verified inventory export. Let current runs finish before
   provisioning; do not overlap Deploy, Refresh or Maintenance.
2. Import each package as **Create as new**, retaining the names **ERP Portal
   Deploy**, **ERP Portal Refresh**, and **ERP Portal Maintenance**. Select the
   existing ERP SharePoint connection. Never import these as an update to
   Intake, Reconciliation, Procurement, PDF Results or Reporting.
3. Run **Deploy** using the site-owner connection. It checks the existing
   inventory list IDs and field types before provisioning. Existing internal
   column names, field types, default views, records, homepage, source paths,
   queue states, bookmarks and report baselines are not changed.
4. Run **Refresh** after Deploy succeeds. Open the new Quick Launch link, or
   `/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx`.
5. Check readable cards, chart bars, actual snapshot time, native list links,
   working list views, source coverage and private-area access with the intended
   users. Confirm a second Deploy does not duplicate pages, views or seeds.
   Local simulator/browser checks are not tenant rendering or permission proof.
6. Keep these flows manual initially. Existing lists are live in the workspace
   web parts; chart cards change only after Refresh. Choose any recurrence
   only after measuring the owner's shared daily request consumption.
7. After visual/data acceptance, the site owner may choose **Make homepage**
   on ERP-Overview in SharePoint. This build does not replace the working
   `CollabHome.aspx`; its original welcome path is recorded in Portal Control.

**Workspaces and contracts**

The portal creates 16 future destination lists: Bids, Invoices, Work Orders,
Shipments, Receipts, Engineering, Commercial, Document Register, Project Tasks,
Project Risks, Calendar, Financial Transactions, Employee Directory, Employee
Expenses, Time Off and Service Tickets (each prefixed `ERP`).
Existing Projects, PO Lines, Requisitions, Material Demand, Source Documents,
Import Exceptions/Runs and PDF lists are reused, not recreated.
Twenty-six named workspace pages cover the operational areas and future
destinations, with a central directory. Reports remain at the existing
ERP Reports location; no artifacts are relocated.

Five portal-owned lists support Metrics, Modules, Control, Maintenance and
Audit. New lists use required unique indexed **Title** keys and versioning.
Destination schemas include ProjectNumber, ExternalKey, SourceSystem,
SourceUniqueId, raw SourceVersion, SourceRowKey, SourcePath, SourceModified,
LastIngestedAt, RowHash, LastWrittenRun, IsActive, ValidationState, RecordStatus
and OwnerReference, plus data-area-specific fields. Source identity must be namespaced in Title;
future writers must agree collision/revision rules before deployment.
Schema-ready is not source-ready: source mappings, lifecycle/status vocabularies,
owners, receiving authority, accounting rules and validation gates remain to be
approved. No sample employees, transactions, production percentages or business
records are fabricated. Project expense summaries should be derived from
approved financial transactions, not maintained as competing totals.

Financial Transactions, Employee Directory, Employee Expenses and Time Off are
restricted on first provisioning with list inheritance broken and no copied
role assignments. SharePoint grants the caller full control; site collection
administrators retain their platform access. These are restricted holding areas,
not approved HR/finance ingestion. Explicitly review/delegate access before
using them. Later runs preserve already-unique permissions. Public navigation
may expose module names, not the restricted records; verify access in the tenant.

**Metrics and charts**

Refresh reads eight existing sources with 500-record pages, supports both REST
next-link forms, and stops rather than silently accepting more than 40 pages
(20,000 records) per resource. Each continuation must remain on the ERP site.
Page accumulation and amount aggregation use bulk transformations rather than
per-record connector calls. Required missing sources fail visibly.
Cards cover registered projects, distinct PO project keys, eligible/outstanding/
overdue lines, document classification, open findings, PDF queue/review counts,
and requisition/demand counts. Bar distributions show indexed document families
and eligible PO line statuses, **not production progress or unit/value receipt
percentages**. Due-date comparisons use Houston calendar dates; today is not overdue.

Commitment totals reuse the report's active/importable/cancellation filters and
currency grouping. Missing currency remains UNKNOWN, never merged into USD or
another known currency. Commitments are tracker evidence, not paid cost, P&L
or financial truth; no FX conversion is introduced. Every card shows snapshot
time and coverage notes. A sequential refresh is not a transactional snapshot.
Existing last-sync fields remain available in the operational views.

Metrics are appended under a unique generation key. The visible view changes
only after all required reads and metric writes succeed, so an earlier snapshot
remains visible when collection/writing fails. Failed/partial generations remain
for diagnosis. The active pointer records the previous successful generation.
Publication of a view and its control row is not a SharePoint transaction;
maintenance checks both and protects both active and previous generations.

**Dependencies, repeat runs and failure handling**

All three flows serialize through a required-unique `PortalRunLock` record in
Portal Control. There is no automatic expired-lock takeover. A failed run
retains its lock: inspect the failed run, confirm no Deploy/Refresh/Maintenance
run is active, and only then have the owner recycle that specific lock record.
Do not clear unrelated locks or reconciliation control records.
The initial creation of Portal Control occurs before its lock exists; do not
run other portal flows during first provisioning.

Existing lists are checked against inventory IDs/types and never retyped.
Portal-owned lists have an ownership marker; an unrelated same-name list or
page stops deployment. Existing portal pages and module seed records are
preserved on rerun so human changes are not overwritten. Named portal views
are added without replacing default views. Changing an established schema or
upgrading edited pages requires an explicit migration, not blind regeneration.
Page creation copies the verified modern CollabHome template and writes new
page content; it never edits the original page. If a copy succeeds but page
writing/publishing fails, inspect that new ERP page before retrying; an
unmarked same-name page is deliberately not overwritten.

**Housekeeping**

Maintenance inventories old portal metrics and creates review proposals.
Only `RECYCLE_RETIRED_METRICS` is executable. An owner must set a proposal's
Decision to `APPROVED` and ExecutionState to `READY`; it is then eligible on
the next manual run. The active generation, previous generation and current
view's generation are protected. Every row of the selected generation must be
older than 90 days. The proposal inventory refuses a truncated/5,000-row page;
individual snapshots must fit one 200-row cleanup page. Overflow fails visibly
and needs a bounded migration. Up to ten ready requests are handled per run.
The 90-day rule is an explicit prototype retention policy, not a legal records
retention determination.

Only portal metric **list items** are recycled (recoverable through SharePoint
subject to its recycle/retention rules). Start/completion audit entries are
written. Operational records, PDFs, staging job folders, reports, snapshots from
other flows, schemas and source links have no cleanup mutation path. Failed PDF
job recovery remains separate; importing this portal does not repair corrupted
jobs or implement PDF-to-PO Lines reconciliation.

**Recorded local verification and request model:** 20 connected portal tests
passed for v1.0.2 (18 originally, plus formatter XML-storage and partial-deploy
recovery regressions). These historical results are not a fresh full-suite run.
Coverage includes real exported field contracts, repeat provisioning, permission
preservation, paging/truncation, currency/missing-value semantics, Houston dates,
failed-publication behavior, locking, retention/approval guards, source
boundaries, prepared ZIPs and the self-contained PowerShell round trip.
The two existing source-protection tests and eight inventory tests also passed
at that stage.
A broader 188-test regression run had one unrelated README-text assertion
error in `test_readme_matches_recursive_metadata_only_scope`: that older test
expects a procurement heading/phrasing changed by the earlier README accuracy
audit. No operational flow failure was observed in that regression run; the
unrelated test/heading was not changed to mask the error.

The simulated first deployment executes 3,009 workflow actions and 929 connector
calls; refreshing the actual October 20 exported records executes 253 actions
and 52 connector calls, producing 33 metric rows. These are simulator counts,
not measured tenant billable requests, and exclude connector retries/platform
overhead. Initial provisioning is substantial relative to the shared allowance:
run once, observe live consumption, and do not repeatedly deploy or enable a
refresh recurrence without a measured budget.
The inventory-backed simulation calculates 654 eligible PO lines, 260
outstanding material lines, two overdue lines on October 20, 753 unclassified
documents, 52 queued PDF jobs and two worker failures. It flags three eligible
lines with missing LineTotal. Available commitments total USD 2,604,479.16 plus
46,067.11 with UNKNOWN currency, kept separate. These are tracker/inventory
values, not verified financial balances. The preview was rendered at desktop
and mobile widths without horizontal page overflow; native SharePoint rendering
still requires tenant acceptance.

### One-time ERP site inventory for portal planning

The October 20 portal work starts with an evidence-gathering flow, not a
homepage replacement or cleanup. `tools/build_site_inventory_flow.py` generates
`ERP_Site_Inventory_v1.0.0.zip` and the self-contained Windows builder
[`powershell/ERP Site Inventory.ps1`](powershell/ERP%20Site%20Inventory.ps1). It uses only the standard SharePoint connector and
reads only Houston Operations ERP. It has a manual trigger, concurrency one,
and no recurrence or workstation dependency after import.

**Deployment:** import the ZIP as **Create as new**, named **ERP Site Inventory**,
select the existing ERP SharePoint connection, then run manually once. Do not
update Procurement, Results, Intake or Reporting with this package.
No installation or generator run is needed when using the prepared ZIP.
The optional Windows builder uses the already installed Python interpreter
and an existing exported ERP flow ZIP as a read-only packaging template; it
does not execute or change that template's workflow.

**Update October 28, 2026 — v1.1.0 (built and tested locally; not yet
imported or run in the tenant).** `ERP_Site_Inventory_v1.1.0.zip` supersedes
v1.0.0, and the regenerated Windows builder now produces v1.1.0. Its manual
trigger has two optional text inputs:

- **Mode** (default `SCHEMA`):
  - `SCHEMA`: site identity, theme, navigation, every list's settings,
    columns, views, view fields and content types. No list records.
  - `PAGES`: everything in SCHEMA plus the Site Pages records.
  - `RECORDS`: the list catalog plus the records of the lists named in the
    second input. Leaving the second input blank means every visible list.
    RECORDS mode skips the per-list schema reads.
- **List titles**: comma-separated, case-insensitive. Use it only with
  RECORDS mode.

The flow checks the inputs before it reads any records:
- An unknown mode stops the run.
- A list filter given outside RECORDS mode stops the run.
- A list name that is missing, hidden or not exportable stops the run.
- A target list with more than 19,800 items stops the run (the 100-page
  limit).

Before reading any record, the flow estimates the record requests from each
list's ItemCount: 2 × pages of 200 per list. If that estimate plus the
requests already used would exceed the 1,000-request budget, the run stops
with "INVENTORY STOP: Records need about N requests … No records were read".
In that case, rerun in RECORDS mode and name fewer lists. This cost model
reproduces the October 20 run's measured 402 requests exactly.

`COMPLETE.json` now records `version`, `mode`, `schemaExported`,
`requestedLists` and the record estimate. A RECORDS export holds no schema,
so `python -m tools.diag schema-baseline` rejects it with `NO_SCHEMA`, and
`schema-audit` reports `NO_SCHEMA` as a FAIL.

**Recommended first run:**
1. Import as **Create as new**.
2. Run once in `SCHEMA` mode.
3. Confirm `COMPLETE.json` is present.
4. Refresh the baseline from that export with `schema-baseline`
   (ERR-0011/0027).

Run RECORDS only when particular list records are needed. Turn off the v1.0.0
flow and keep it until the owner decides whether to archive it. The v1.1.0
trigger input name `text_1` has not yet been proven in this tenant.

The collector creates one uniquely named
`ERP Staging/ERP-Inventory-<UTC timestamp>-<run ID>` folder and writes separate
JSON files there. It exports:

- Site identity, homepage path, theme information, list/library settings and IDs.
- Columns including schema XML, types, choices, required/index/uniqueness settings;
  content types; views, view queries and each view's displayed fields.
- Quick Launch and top navigation, expanded through two child levels.
- Current list records from visible non-user-information lists, including
  Site Pages records. Libraries also include file size, GUID, file/folder paths
  and ordinary list metadata. It does not download file or attachment contents.
- Permission-inheritance flags at site, list and exported record levels, not
  role assignments, ACLs or user/group membership.

It inventories hidden-list structure but deliberately excludes hidden/system
list records and the User Information List's records. It does not export
document/list-item version history, deeper navigation descendants, tenant
administration, external sources or Power Automate definitions. This is not a
full-fidelity site backup, an authoritative permission audit or a transactionally
consistent snapshot. Only data accessible to the selected connection is visible.
Some protected metadata may require additional permissions: errors fail visibly
and preserve partial output rather than claiming a complete inventory.

Collections use 200-row REST pages and follow both supported next-link names.
Each page is saved before advancing. Paging is sequential with a 100-page
per-resource limit and a conservative 1,000-connector-request budget, excluding
automatic retries. Limits stop with an explicit error; they do not silently
truncate. This budget is not a measurement of the owner's remaining allowance:
other flows share the approximately 6,000 daily request entitlement. Run once
and observe actual consumption; do not schedule repeated collection.

**Acceptance:** require a successful run **and `COMPLETE.json` in the output
folder**. `START.json` records scope/exclusions; page files without the completion
marker are partial evidence, not a complete export. Download the entire output
folder as a ZIP for dashboard design, keeping page filenames intact.

**Privacy:** business records and page content can contain sensitive details.
The output inherits ERP Staging access; this collector does not grant access,
break inheritance or sanitize business values. Confirm existing staging access
is appropriate before running and share the export only with authorized users.
Existing records, schemas, navigation, PDFs, job states and homepage settings
are never modified. PDF corruption recovery and PO Lines promotion remain
separate unfinished work.

**October 20 inventory findings:** the completed export contains 11 project
records, but all 654 PO Lines belong to project 625003. Source Documents contains
1,189 records, of which 753 have DocumentFamily OTHER; these counts do not prove
complete document coverage. There are five requisitions and five material demand
lines; their presence does not establish an automated PR line importer.
The exported PDF queue contains 54 jobs (52 Queued, two WorkerFailed), while
Reviews and Review Lines are empty. Import Exceptions contains 360 open records
(292 WARNING, 68 INFO), not 360 processing failures.
At collection time the welcome page was `SitePages/CollabHome.aspx`; two Site
Pages records existed, both titled Home. This predates Portal Deploy and the
partial facelift and is not the current homepage/page count. Existing page
URLs/identities must be preserved; inspect current settings during recovery.
The catalog and later record-page counts differ for active lists and staging
because the site changed during sequential collection; the collector also sees
its own inventory output in staging. Do not treat those differences as proven
duplicates or data loss.
An initial portal must label project/source coverage, separate missing currency
from known currency, and distinguish queued/failed processing from completed
business transactions. No financial P&L, overall production progress or
site-wide financial completeness is established by this inventory.

### ERP Procurement Import flow

The standalone repository procurement v1.3.0 builder is a separate contract,
not the configured live export or the new queued tracker updater. Its discovery
walks project folders under **600000 Projects** recursively and classifies PO,
Invoice and RFQ documents into **ERP Procurement Documents**. That index is
**metadata-only**: it does not extract document lines, run PDF OCR or authorize
financial posting. The Project parts and ordered-item register comes from the
read-only Office Script running on an ERP-owned tracker copy: it carries
ordered/received/backordered quantity, unit price and line total as reported by
that tracker, not an independently verified stock balance. Combined discovery/
import failures surface as `PROJECT_PO_INGESTION_FAILED`.

The newer document processors use representative PDF and XLSX samples directly;
their supported extraction and hold rules are documented in the v1.2.0 section.
Do not replace the verified live Excel connection/configuration with a fresh
standalone v1.3.0 build simply to deploy those processors. The queued tracker
package deliberately adapts the supplied configured tracker export instead.

### Direct PO PDF reader (local review tool, also embedded in the worker)

`review_po_pdfs.py` is a read-only extraction pilot for the two Nessco
PO table layouts inspected in private Kaskida samples. It does not depend on a
PO Tracker, call external services, write SharePoint records, or enable any
flow by itself. Its reader is also embedded in the installed Windows bridge
and scheduled worker described below. It processes at most three explicit PDFs
per manual batch, each limited to
10 MB and 10 pages. ZIPs and recursive directory processing are not supported.

Install the optional worker dependency with
`python3 -m pip install -r tools/requirements-po-review.txt`.
For example:

```sh
python3 review_po_pdfs.py --project 625003 \
  --output samples/po-review-batch-01.json \
  "samples/path/to/PO-example.pdf"
```

Choose a new output filename for each batch. Reports contain private document
data and are restricted to the gitignored `samples/` directory. Console output
is summary-only. Every candidate includes a document hash, page and table-row
provenance, raw cells, and explicit exceptions. Duplicate printed item numbers
remain separate rows. Decimal arithmetic checks quantity-times-price and net
totals; missing tax, currency, ambiguous identities and unreadable totals
require review, never guessed defaults. Source hashes are evidence identities,
not persistent ERP PO/line business keys; revision reconciliation is not
implemented. Supplier/date/terms headers remain raw evidence, not normalized
master data. A dollar symbol alone does not establish USD.

Tiber PO samples additionally verify 29 LoneStar and 14 Motorola line
candidates, summing to their printed net totals of USD 66,562.37 and
100,709.15. Some table-extracted totals contain artificial spaces inside digits.
When the same cell contains an intact PDF amount word, the reader can recover
that amount while retaining both the raw table text and PDF-word evidence,
with a `TOTAL_RECOVERED_FROM_PDF_WORDS` finding. It never removes arbitrary
spaces to manufacture a number. LoneStar's duplicate printed item number and
line arithmetic discrepancies remain flagged; a matching net total does not
approve the lines or justify changing their amounts.
Tiber's `TAX` and `TOTAL (USD)` rows are also retained alongside the older
`TOTAL TAX` and `PO SUB-TOTAL` labels. Blank tax/discount fields still produce
`DOCUMENT_TOTAL_UNVERIFIED`, even when the line sum matches the printed net
and final totals; they are not treated as explicit zeros.

OCR fallback is opt-in with `--ocr`. It invokes local Tesseract for low-text
pages and pages containing a large image (including scans with text headers).
Other pages retain embedded-text/table extraction. Tesseract is discovered on
PATH, under `%LOCALAPPDATA%/Programs/Tesseract-OCR`, or under Program Files;
`--tesseract` can specify an executable path. English (`eng`) data is required.
Python 3.12.10, PyMuPDF 1.28.2 and Tesseract 5.4.0 with `eng` were verified on
the user's Windows workstation on 2026-10-19; end-to-end OCR there remains to
be tested. Repository OCR integration tests run on a local Linux engine, not
on the user's workstation. The existing Python requirements are unchanged.

```sh
python3 review_po_pdfs.py --project 625003 --ocr \
  --output samples/po-review-ocr-batch-01.json \
  "samples/path/to/scanned-PO.pdf"
```

Pages render one at a time at 300 DPI in grayscale, with a 20-million-pixel
limit and a 60-second Tesseract timeout per page. Each process uses one OpenMP
thread. TSV evidence is limited to 4 MB per page, temporary images/results are
removed after use, and source PDFs are never saved or modified. Missing engine,
missing language/engine failures, empty output, invalid TSV and resource-limit
failures are recorded explicitly; unresolved pages retain `OCR_REQUIRED`.

Schema `PO-PDF-REVIEW-2` adds `ocrPages`: page number, method, language, DPI,
image dimensions, raw recognized text, word confidence and pixel bounding
boxes. Confidence is an engine score, not a guarantee of business accuracy.
Words scoring below 80/100 trigger a warning. Scanned table reconstruction is
**not implemented**: OCR text is not converted to guessed financial line items.
Successful OCR routes to `OCR_EXTRACTED_FOR_REVIEW`, still with
`OCR_TABLE_REVIEW_REQUIRED` and any applicable `NO_LINES_EXTRACTED` finding.
Mixed documents retain native line candidates and OCR evidence separately.
With OCR disabled, pages that require it retain `OCR_REQUIRED`.

#### One-run Windows staging bridge

[`powershell/ERP PO Review.ps1`](powershell/ERP%20PO%20Review.ps1) is a self-contained manual launcher, **not a cloud flow
builder or a scheduled worker**. Download it to the Windows Desktop and run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
& "C:\Users\TreyAnderson\OneDrive - Nessco Group\Desktop\ERP PO Review.ps1"
```

It uses the already-installed isolated Python environment under
`%LOCALAPPDATA%\NesscoERP\pdf-reader` and embeds the current reader. No
additional downloads, Python-script copying, or starter ZIP are required.
`tools/build_po_review_runner.py` regenerates it when the reader changes.

The confirmed default staging path is
`C:\Users\TreyAnderson\Nessco Group\Houston Operations ERP - ERP Staging`.
The default expected project is **526008**, for the three Tiber files the
user staged on 2026-10-19. Override `-ProjectNumber` for a different project;
do not mix projects in the same batch. Only up to three PDFs directly inside
`Processing` are read, using local temporary snapshots and OCR fallback.
Existing staging workbooks and project-site originals are untouched. An
explicit quotation/quote/RFQ filename routes to supporting-document review,
not PO line processing; this is a routing hint, not verified classification.

Each invocation creates a new unique batch under `PO Review Results` with
`summary.html` for human review and `review.json` for detailed evidence.
The HTML escapes filenames and displays candidate counts/findings, not approved
financial totals. Complete report files are copied through `.pending` names
before final rename. These manual report batches are not consumed by ERP PDF
Results. That separate flow consumes scheduled automation job `result.json`
files, not this launcher's `PO Review Results` directory.
Repeated runs create new audit reports, not idempotent ERP business records.
Any file/processing failure is visible; a batch may leave diagnostic reports
and a nonzero exit. No PDFs are moved/deleted and no lists are created/updated.

Local-to-SharePoint sync was verified by the user with a test text file.
The user verified the Windows run and JSON/HTML upload on 2026-10-19: three
documents, 43 native line candidates, both Tiber net totals reconciled.
This proves the manual report bridge, not the scheduled automation below.
Files On-Demand may download inputs
when opened; OneDrive must be running and download/sync can block on network
availability. The OCR timeout does not cover OneDrive hydration. The pilot is
manual and sequential; no task scheduling, always-on service, queue ownership,
cross-machine locking, retry policy, or cloud approval/import is implemented by this manual launcher.

All results are `NEEDS_REVIEW` and `publishable: false`, including documents
whose arithmetic checks pass. Exit code 0 means native line candidates or OCR
text evidence were extracted for review, not that lines were found in every
document or that any financial data was approved. Code 1 means at least one
document needs another extraction route, and code 2 indicates a command/I/O failure.

The merged procurement automation below now implements ERP-owned review/control
list provisioning and schema verification. Those checks run before staging,
fail visibly on incompatibility, and never alter project libraries.
The workstation dependencies are installed and authorized. The manual launcher
makes no live schema changes and does not expand deployed intake coverage.

### Automated PO PDF processing (procurement merge, not yet live-accepted)

The user confirmed on 2026-10-19 that both v1.0.3 packages are loaded into
Power Automate. This confirms deployment, not a successful run or enabled
schedule. Live acceptance still requires a successful procurement run and a
Queued -> workstation result -> Imported round trip into the review lists.

**Later confirmation, October 19 at approximately 20:26 UTC:** the user reported
that procurement worked, with a screenshot showing a successful overall run,
PDF library scan and rotation. This supersedes the pending procurement-run
status in the earlier handoff. The screenshot does not expose individual job
counts, manifests or Results imports, so it does not establish the complete
workstation-to-review round trip.

#### End-of-day handoff - October 19, 2026

This is a historical handoff, not today's deployment instruction. The later
successful scan and October 20 corruption diagnosis supersede its pending-run
and v1.0.5 package advice. **End-to-end PDF automation is not yet live-accepted.**

- **Confirmed deployment:** both v1.0.3 packages were loaded into Power Automate.
  Later run screenshots show the expanded metadata read introduced in v1.0.4,
  but a successful procurement PDF staging run has not been confirmed.
- **Earlier blocker (before the successful run):** `PDF Check Source Before` rejected a PDF because
  discovery returned item `Modified` as `2023-05-15T13:38:45Z`, while
  `GetFileById` expanded `ListItemAllFields/Modified` returned
  `2023-05-15T16:38:45Z`. Both reads reported 2,736,857 bytes. This demonstrates
  a cross-endpoint timestamp discrepancy, not proof of a source edit. The
  underlying reason for the discrepancy is not established.
- **October 19 build:** `ERP_Procurement_PDF_v1.0.5.zip`. A successful procurement
  run was subsequently confirmed after this build's handoff. It replaces both per-PDF metadata reads with
  the same list-items collection endpoint used by discovery, filtered by item
  ID. Identity, item/file timestamp and size checks remain; no guessed timezone
  adjustment or source-library changes are applied.
- **Local verification:** 79 PO-related tests and 2 source-protection tests
  passed, including the live timestamp discrepancy, genuine-change rejection,
  connected processing and generated installer/package checks. These are
  local tests, not evidence that the cloud run passed.
- **Next acceptance step:** inspect ERP PDF Queue for jobs from the successful
  run and confirm their staged manifests, workstation results and review-list
  imports. Do not reimport merely to repeat the successful run or create a
  second procurement flow. No Results update or worker reinstall is needed
  for this correction; the installed Results v1.0.3 can remain.
- **Acceptance still pending:** staging/job counts and one complete
  `Queued -> workstation result -> Imported` round trip into ERP PDF Reviews
  and ERP PDF Review Lines, confirmation of enabled schedules, and measured
  live request consumption.
- **Leaving the workstation:** the scheduled worker runs every 15 minutes only
  while the designated user is logged in. It also needs an awake workstation
  and OneDrive running. If the PC sleeps, shuts down or signs out, local
  processing pauses; cloud flow schedules are independent. Overnight
  processing is not guaranteed, and queued results older than 24 hours
  surface a visible failure rather than being silently accepted.
- **Business scope remains unchanged:** PDF evidence goes to review lists,
  not ERP PO Lines. The user's approved validated-auto PO Lines reconciliation
  remains unimplemented; it must preserve tracker receiving/status data and
  coordinate duplicate identity, revisions and tracker deactivation before
  enabling financial writes. Project sources remain strictly read-only.
- **Files at that handoff:** v1.0.5 procurement/results ZIPs. They were later
  superseded and removed after v1.0.6 was built/validated; use the current
  v1.0.6 instructions, not an old download. The installer and generator were
  updated with the binary-safe correction. Original exports/build inputs
  and unrelated flow packages were retained. No PDF-work commits were made.

[`powershell/ERP PDF Automation.ps1`](powershell/ERP%20PDF%20Automation.ps1) builds an **update to ERP Procurement Import**, not a
second PDF intake flow, plus one new **ERP PDF Results** flow. It also installs
the scheduled workstation consumer. Both flows use only existing standard
SharePoint/Excel connectors; local OCR needs no cloud HTTP Premium connector,
AI Builder purchase, or cloud-triggered desktop flow. The SharePoint connector's
"Send an HTTP request to SharePoint" action is a standard SharePoint operation.

The merge targets the user's live export, not the newer un-deployed repository
Flow 3 definition. The live export supplied on 2026-10-19 has a configured
tracker import and a daily 06:00 Central schedule; it does **not** yet have the
repository's broader procurement-document inventory. Existing tracker actions,
project configuration, Office Script settings, connections, and flow identity
are preserved. The merged recurrence is hourly, with single-run concurrency.
The tracker branch runs once per Central calendar day after its original hour;
successful completion is checkpointed. Failed tracker runs remain visibly
failed and retry on a later hourly check. The pre-merge ZIP is the rollback
backup; do not replace the live flow using the older standalone Flow 3 builder.
The first merged run after the original scheduled hour performs one tracker
refresh if no new daily checkpoint exists, even if the old flow ran earlier
that day. Existing tracker keys still control duplicate handling.

The PDF branch discovers visible document libraries on the Systems Integration
Projects site. Its current filter includes library roots named six digits, optionally
followed by ` Projects` (case-insensitive), not a hardcoded 600000/526000 pair.
This does **not** cover every approved library: the supplied
`900000 Projects Dubai` root is excluded by that rule and needs an explicit
coverage fix. The October 21 13-library scope is the target, not current proof
of PDF coverage.
Renamed display titles do not break discovery: queries use the library GUID and
actual root path. Administration, Project Management, hidden/system libraries,
other sites, and non-numbered roots are not silently treated as project stores.
New numbered project libraries are discovered automatically. Full top-level
project tokens such as `525004A`, `525004B`, `524000X`, and `NES-AMS0001` are
preserved. This expands **PDF** coverage; it does not silently expand or replace
the existing tracker-import project configuration.

One source metadata scan feeds PDF job creation within procurement. It reads
by indexed item ID in pages of 500, avoiding a dependency on adding Modified
indexes to read-only project libraries. Checkpoints cycle through each library
so both new and changed files are reconsidered. A rotating library order,
at most three libraries per run, at most two new jobs per library, and three
new/rejected jobs total per run bound discovery and staging work. Filtering and
known-version comparison happen as array operations, not a connector lookup or
a workflow action sequence for every source file. Large historical backlogs
take multiple unattended sweeps; this is not instantaneous or unlimited intake.
Defaults protect the approximately 6,000 daily requests shared by the owner's
flows, but actual request use, tracker imports, retries and line volumes must
be measured live before increasing throughput. There is no claim that every
possible backlog/line-count combination fits that shared allowance.

Candidates have a `PO` filename prefix followed by a digit, space, hyphen or
underscore, and a `.pdf` extension. Legacy short/mistyped PO numbers and spaced
filenames are not silently dropped: the document's header identity is checked
independently. Unknown PO templates, missing identities, OCR limitations and
discrepancies remain review findings. A filename is not proof that a document
is an approved purchase order.
Invoices, RFQs, workbooks, and other document families are not forced through
the PO PDF parser. Source files and source schemas are strictly read-only.

The first procurement run provisions and verifies:

| ERP-owned list | Purpose |
|---|---|
| ERP PDF Control | Library cursors, library rotation, schema and tracker-day checkpoints |
| ERP PDF Queue | Immutable source-version job identity, status, provenance, and failures |
| ERP PDF Reviews | Document evidence and findings, always initially NEEDS_REVIEW |
| ERP PDF Review Lines | Separately keyed candidate lines and raw evidence |

Titles enforce uniqueness. Existing incompatible field types, indexes, required
settings, uniqueness, or extra required fields stop processing visibly rather
than guessing. Provisioning runs once per UTC day/release; compact schema
verification runs before PDF writes on every procurement check. Candidate
quantities/prices/totals are exact text evidence, **not approved financial
measures**. No PDF action writes ERP PO Lines, tracker totals, reporting
commitments, or HOU OPS. Human review decisions on existing evidence records
are not overwritten by retry imports.

Jobs live under `ERP Staging/PO Automation/Jobs/<file-guid>-<modified-ticks>/`.
Procurement checks source modification time/size before and after reading,
writes an ERP-owned `input.pdf`, and publishes `manifest.json` last. The worker
validates library/project/path/size/version, snapshots input locally, runs the
reader/OCR, and retains the full report in `review.json`. It publishes a
self-contained `result.json` through a local `.pending` rename. The importer
needs no cross-file upload ordering: it consumes only that bounded result,
validates its schema and queued source binding, and imports missing evidence
rows. Partial imports resume without duplicating lines; the queue becomes
Imported only after all line writes finish. A new source modification creates
a separate review job, not an overwrite or automatic business revision merge.

Only one designated workstation should consume this queue. An OS file lock and
Task Scheduler IgnoreNew prevent overlap on that workstation; there is no
distributed lease permitting multiple worker PCs. Three failed local attempts
publish WORKER_FAILED; the results flow records WorkerFailed and fails visibly
in run history. Missing results after 24 hours also fail visibly. Diagnose
OneDrive, the queue message, local log and flow history before explicitly
requeueing an exception; do not delete evidence or change approved PO lines to
make a failed import appear successful. Each worker run attempts at most three
jobs, up to 10 MB/10 pages/200 native lines each. Evidence beyond the 50,000
character note or 1 MB result limits is rejected explicitly, never truncated.

#### One-time installation

1. Export the **current ERP Procurement Import** as a package ZIP and retain it
   as a backup. Do not use a blank flow, reporting export, or older tracker
   starter in its place.
2. Download `powershell/ERP PDF Automation.ps1` to the Windows Desktop. Run it once and
   select that export in the file picker:

   ```powershell
   Set-ExecutionPolicy -Scope Process Bypass
   & "C:\Users\TreyAnderson\OneDrive - Nessco Group\Desktop\ERP PDF Automation.ps1"
   ```

   The installer embeds the reader, worker, merge logic and both flow contracts.
   It uses the already-installed ERP Python/Tesseract environment, builds the
   ZIPs next to the installer, and registers **Nessco ERP PDF Worker** every 15
   minutes for the current signed-in Windows user without storing a password.
3. Wait for any current procurement run to finish. Import
   `ERP_Procurement_PDF_v1.0.6.zip` using **Update** on the existing ERP
   Procurement Import. Retain its current SharePoint and Excel connections.
   Run it once to provision the review/control lists and job folders.
4. Import `ERP_PDF_Results_v1.0.6.zip` using **Create as new** only for the first
   installation. If ERP PDF Results already exists, choose **Update** on that
   flow instead; do not create a duplicate consumer. Retain the existing
   SharePoint connection and enable it. This flow runs hourly.
5. Verify the scheduled task, OneDrive upload/download and both cloud run
   histories. Expect Queued -> Imported jobs, NEEDS_REVIEW document/line
   evidence, and no PDF-created ERP PO Lines. Validate the once-daily tracker
   gate and measured request consumption before accepting the deployment.

No recurring file copying or manual PowerShell launching is required after
installation. The PC must remain awake, signed in, and syncing OneDrive.
The worker is not an always-on cloud service and does not run after sign-out.
Stopping automation means disabling the scheduled task and the PDF results
flow; restore the backup procurement export to remove its PDF branch and
restore its original daily trigger. Keep the review/control records for audit.
Local logs/state are under `%LOCALAPPDATA%\NesscoERP\po-automation`.
The old manual bridge remains available but is not scheduled and its
`PO Review Results` batches are not treated as automation job manifests.

`tools/build_po_automation.py` regenerates the installer and packages using the
live export supplied as its argument. Rebuilding an exported merged flow
unwraps the recorded original tracker contract rather than nesting another
copy. Unexpected extra root actions or a different original schedule require
an explicit merge, not a destructive replacement. For package-only validation:
`-BuildOnly -StarterPackage <export.zip> -OutputDirectory <existing-folder>
-PythonPath <python.exe>` avoids task installation.

Local verification executes generated workflow expressions against an
in-memory SharePoint contract, stages actual private Tiber PDFs through the
worker, imports 43 review lines, and checks retry/idempotence, source protection,
all-library rotation/suffixes, schema failures, daily tracker gating, and a real
PowerShell ZIP-builder round trip. These are **offline contract tests**, not
proof of live connector behavior or Windows Task Scheduler execution.
Test dependencies: `python3 -m pip install -r tests/requirements-po-automation.txt`.

Version 1.0.1 improved schema failure diagnostics without relaxing validation:
`PDF Field Contract Diagnostics` captures the list name, missing expected field
signatures, unexpected required fields, and actual signatures for each list.
The top-level `PDF Fail Schema Validation` reports all failing lists as
`PDF_SCHEMA_MISMATCH` before staging or tracker work proceeds. A schema
signature is `InternalName|Type|Required|ReadOnly|Unique|Indexed`, with boolean
flags encoded as 0/1. This replaces the verification guard's opaque intentional
`int()` failure and accompanies the verified hash-field correction below.
Live field evidence identified the original mismatch: SharePoint created the
`Sha256` XML/display field with internal name `_x0053_ha256`. Version 1.0.1 uses
that verified internal name for schema lookup, signature validation and results
writes; existing fields/evidence are retained, not renamed or deleted. The
expected Text/nonrequired/writable/nonunique/nonindexed contract is unchanged.
Version 1.0.2 fixes the live PDF Results import rejection
`ActionSchemaNotSupported`: Power Automate disallows `pattern` in this Parse
JSON action. The schema now checks hash length, and the workflow explicitly
checks all 64 characters are lowercase hexadecimal before writing evidence.
No hash validation is removed. The installer embeds the corrected flow.
Version 1.0.3 fixes the procurement source-page HTTP 400 where a project library
does not expose `File_x0020_Size`. The indexed-ID query now selects
`File/Length` with `$expand=File`. Size limits, queue records, manifests and
before-read version checks all use that file-object property. No source
column is added or changed. This was the v1.0.3 correction; the current
procurement update is v1.0.6. Results and the existing worker need no update
for the subsequent source metadata fixes.
Version 1.0.4 attempted to fix a false source-change rejection:
the same PDF had list-item `Modified` of `2025-04-18T12:35:56Z` but file
`TimeLastModified` of `2025-06-17T11:15:08Z`, with matching 104,959-byte sizes.
That release expanded `ListItemAllFields/Modified` and compared it
against the scanned item's `Modified`. Its before/after reads checked file
`TimeLastModified`, length and list-item `Modified`.
The existing job identity and manifest use of list-item `Modified` is unchanged.
Further live evidence showed list-item `Modified` of `2023-05-15T13:38:45Z`
versus expanded `ListItemAllFields/Modified` of `2023-05-15T16:38:45Z` for
the same PDF, with matching 2,736,857-byte lengths. The cause of this endpoint
representation difference is not established; no timezone offset is guessed.
Version 1.0.5 supersedes the expanded-item approach: both before/after reads
use the same `/lists(guid'...')/items` collection as discovery, filtered by
indexed item ID, expanding `File/Length` and `File/TimeLastModified`.
It checks item identity, list-item `Modified`, and length against discovery,
then checks identity, item/file timestamps and length across the content read.
These replace the existing two metadata requests rather than adding requests.
Job identity, manifest timestamps and source read-only protection are unchanged.
Version 1.0.6 fixes binary corruption confirmed by the October 20 export:
all 51 staged PDFs differ from their manifest sizes and contain UTF-8 replacement
characters in binary data. One 95,077-byte source became a 165,918-byte staged
copy. The prior SharePoint HttpRequest upload used a string-valued body surface;
setting `application/octet-stream` did not preserve the PDF bytes.
The replacement uses the SharePoint connector's binary `CreateFile`/`UpdateFile`
body, explicitly decoding the content envelope with `base64ToBinary`.
Existing staged files are updated by the identifier returned from
`GetFileMetadataByPath`; new files use `CreateFile`, without assuming overwrite.
A subsequent stored-length check must pass before manifest publication and
queue/cursor advancement. Binary round-trip, retry and corrupt-upload regression
tests pass. Source reads and source-version guards are unchanged.

**October 20 recovery is still pending:** updating procurement fixes future
uploads, not the 51 existing finalized queue jobs. Do not reset scan bookmarks,
delete queue history, relax the worker byte-count check, or attempt to repair
replacement characters in place. Recovery must reread the original source with
identity/version checks, replace only ERP-owned damaged snapshots, and account
for existing `WORKER_FAILED` results/queue states before retrying the worker.
Do not overwrite imported evidence or human review work. The existing worker
and Results do not need reinstalling for the upload correction itself.
The updated procurement package is `ERP_Procurement_PDF_v1.0.6.zip`.
Its live upload and the existing-job recovery have not yet been accepted.

Only procurement needs updating; Results 1.0.3 and the installed worker can remain.
For an installation still using Results v1.0.0/v1.0.1, import the current
Results package to get the corrected hash/schema handling. An installed
Results v1.0.2 or v1.0.3 does not need updating for v1.0.5's procurement-only
fix. When a Results update is needed, update the existing flow rather than
creating another consumer. The worker need not be reinstalled.
Once both corrected packages are imported, no generator rerun or reimport is
needed for this same version. Importing alone does not establish live
acceptance: confirm the procurement schema check and a queued job's worker/
results round trip in run history.
The package is built from the original procurement export; retain
any later live customizations through an explicit merge rather than replacing
them blindly.

The selected future PO Lines integration policy is automatic reconciliation
of validated, unambiguous PDF evidence, holding unresolved findings/conflicts
for review and preserving tracker receiving/status fields. This policy is
**not implemented or enabled** by 1.0.6. A successful procurement run was
confirmed after the timestamp fix, but October 20 evidence proves the staged
PDFs were corrupted and the worker rejected them. Downstream import still
needs verification. A shared business-line identity and coordinated tracker/PDF
writer behavior must be validated before that writer is enabled, so tracker
refresh/deactivation cannot duplicate or undo PDF updates.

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
Implemented HOU ERP processing
        +-- Flow 3: tracker imports into ERP PO Lines; PDF staging/review pipeline
        +-- Flow 4: manual operational reporting from ERP lists
        |
        v
Future approved family processors / HOU OPS production integration
```

Indexing and business processing have separate outcomes. Intake may retain a
document even when its processor is unavailable; do not discard evidence or
block unrelated families. However, indexing success is not business-processing
success and does not complete the approved end-to-end pilot. Supported documents
must reach their destination records; pending, unsupported, review and failed
outcomes must remain visible. HOU ERP pilot processing does not authorize HOU OPS
production writes.

## Flow 1 — SI Projects live intake

### Current v1.0.8 scope and saved live settings

- Source: Systems Integration Projects, `600000 Projects` library/tree.
- Trigger: SharePoint file created or modified (properties only).
- October 21 saved live export: five-minute cadence, trigger concurrency **3**.
- Repository builder: trigger concurrency **1**, intended to reduce find/create
  races. This is not the saved live setting; preserve live configuration unless
  a deliberate change is tested and documented.
- Destination for maintenance: HOU ERP.
- Source files remain read-only.

**Approved target:** all 13 supplied project libraries, including Dubai, plus
working downstream PR/demand, PO and invoice population. This expansion is not
implemented by v1.0.8. See the October 21 ingestion priority for IDs, identity
compatibility and required outcomes. Separate processors may own line extraction;
their work is part of the end-to-end fix, not an exclusion from it.

### Current v1.0.8 behavior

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

The v1.0.8 builder retains these maintenance lists from v1.0.7A:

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

### Current v1.0.8 boundaries and idempotency

- No HOU OPS production writes.
- No Material Demand reads/writes in the current Flow 1 build. This describes
  its implementation, not a prohibition on the approved downstream PR processor.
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

**Live baseline:** v1.0.8 was imported and passed a live run on October 19;
the user confirmed its saved Source Document link opened the actual file.
Earlier v1.0.7A records included properties-page links and many `OTHER`
categories. Successful old events remain protected, so the new build does
not repair that backlog. These observations are not permission diagnoses;
the available exports alone do not explain missing procurement activity.

**Current build:** v1.0.8 (`V108-RELEASE-20261019-R1`) in
[`powershell/ERP Live Intake.ps1`](./powershell/ERP%20Live%20Intake.ps1), a self-contained copy of
[`LIve intake flow`](./flows/LIve%20intake%20flow). Tests enforce identical copies.
The standalone script has a UTF-8 BOM so Windows PowerShell 5.1 decodes the
inherited Unicode text correctly; source parity ignores that encoding marker.
It retains the v1.0.7A maintenance/replay state machine, source/event keys,
review-state protections and no-production-write boundary. Builder concurrency
is one; the supplied saved live export has three.

- **File-opening links:** use the validated SharePoint file GUID with
  `Doc.aspx?sourcedoc=...&action=default`, regardless of original URL length.
  When neither the trigger nor its same-site sharing link supplies a usable
  GUID, read the file's `UniqueId` from the source library by item ID (GET only).
  Missing/invalid/zero GUIDs fail explicitly; there is no properties-page fallback
  and no URL truncation. Folder/system-noise records do not invoke the lookup.
- **Classification:** ordered candidates are evaluated in bulk, filtered once,
  and the first matching family and reason are saved using four actions inside
  the classifier scope. No per-rule condition actions or per-file HTTP calls
  are added by classification. RFQs and quotations, shipping and receiving,
  review comments, document registers, workpacks, credit notes, contracts,
  AFEs and expense evidence have distinct rules. Transmittal attachments that
  cannot be identified more precisely use `TRANSMITTAL_SUPPORT`, not a false
  claim that every attachment is a transmittal cover sheet.
- **Conservative identity:** copied PR filenames are recognized; a bare filename
  such as `PR 625003-001.xlsx` loses its extension before identity parsing.
  Cross-project, nonnumeric-suffix, and explicit multi-PR candidates are rejected.
  This still creates only requisition headers, not Material Demand Lines.
- **Evidence limits:** a file category does not establish invoice amount,
  paid expense, receipt quantity, approval, or completed work. Unknowns remain
  `OTHER`; no OCR or master-parts-list claims are used to guess.

**Existing v1.0.8 builder reproduction (not the upcoming patch procedure):**
run the script as before and select the original
`ERP_Intake_SI_Projects_v1.0.6_RevA.zip` donor. Existing schema/uniqueness
attestations remain mandatory. In both Source Documents and Intake Log,
`DocumentFamily` must be Text or a Choice column that accepts the new values:
`RFQ`, `QUOTATION`, `REVIEW_COMMENTS`, `DOCUMENT_REGISTER`, `WORKPACK`,
`SHIPPING`, `RECEIVING`, `EXPENSE_SUPPORT`, `CREDIT_NOTE`, `CONTRACT`, `AFE`,
`TRANSMITTAL_SUPPORT`. Keep existing choices; do not rename fields or discard
old families. The filter panel is not proof of the column's configured choices.
Pause the import if column compatibility cannot be verified.

The script emits `ERP_Intake_SI_Projects_v1.0.8.zip` and its build audit to the
Desktop. Optional parameters `-StarterPackagePath`, `-SourceDocumentsListId`,
`-IntakeLogListId`, `-ProjectsSourceUrlField`, `-OutputDirectory` support repeatable
builds. `-SchemaContractVerified` is an explicit operator attestation of the
displayed contracts, not automatic live schema discovery.

**Verification:** the original v1.0.6 donor is not available in this
workspace. Local tests build a temporary synthetic donor, exercise the actual
builder and its regression audit, and test generated expressions. They do not
authenticate to SharePoint, prove import compatibility with the actual donor,
or run Windows PowerShell 5.1. The fresh saved v1.0.8 export supplied October 21
is available and is the baseline for the upcoming patch; merge live edits,
connections and settings rather than blindly regenerating from an old donor.
The Oct 15 data export contains 616 rows (not the
current 1,000+ live inventory); tests reduce its 370 `OTHER` records to at most
40 without forcing every document into a known type.

Remaining broad-use acceptance checks (the successful run/link test above
does not establish all of these):

1. Confirm the current schemas, new family values and required unique constraints.
2. Build from the original donor and import as **Update**, with no old run active.
3. Test approved PDF, Excel, Word and text examples, including the long-path PDF
   that previously opened properties. Confirm its saved link opens the file;
   whether it previews or downloads depends on file type and browser support.
4. Check a PR, RFQ, quotation, transmittal cover, review-comment attachment and
   unknown file. Verify header creation, family/reason, and no material-line writes.
5. Replay an unchanged event: no duplicate rows and no reset of reviewed state.
   A missing or inaccessible file must fail explicitly, not report success.

This build affects future eligible events. Successful old receipts stay protected;
the existing backlog needs a separate approved, resumable ERP-record repair.
Flow 2 remains off. Its matching link/classifier changes are built in R15 and
tested offline and subsequently exercised in one controlled live R15 run
(989 -> 1039). Broader acceptance and lock-overlap hardening are still pending.
Do not treat a local green test as runtime confirmation.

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
| Flow 1 — live intake | [`LIve intake flow`](./flows/LIve%20intake%20flow) |
| Flow 2 — reconciliation | [`Reconciliation flow`](./flows/Reconciliation%20flow) |

Do not add Flow 2 logic to the Flow 1 builder, and do not add live-intake
logic to the Flow 2 builder. Shared contracts are duplicated deliberately and
guarded by self-checks in each file, so a change to one flow cannot silently
alter the other. If a shared contract changes, update both files and re-verify
both.

Flow 2 uses staged deployment. R8 `DISCOVERY` is the proven read-only baseline.
R15 (v0.3.2) is the current SI Projects resumable backfill increment; it keeps
the R14 schedule and lock and adds Live Intake v1.0.8 links, categories and PR
rules (see **R15 source links and categories**). It reads up to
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
**Flow 2 stays turned off** until the intake cleanup and sorters
are built and tested and lock-overlap hardening is validated, so the backfill
does not use up the shared allowance or overlap an expired owner.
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
`ERP_Reconciliation_SI_Projects_v0.3.2_REPAIR_PILOT.zip` next to it for import
through **Power Automate > Import > Import Package (Legacy)**. R8 is the
historical accepted read-only discovery baseline; retain an operator backup
if available. Its old ZIP is not currently present in this workspace.

The starter is the authority for values this builder must never fabricate.
The build harvests the resolved library identifiers, the connection
reference, and the `$connections`/`$authentication` parameters. In DISCOVERY
mode it replaces the starter cadence with the weekly safety recurrence; the
current resumable mode instead uses the nightly 50-file configuration.
It removes trigger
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

### R15 source links and categories (v0.3.2, last live-tested baseline)

`V2-RECON-SOURCE-LINK-CLASSIFIER-20261019-R15` keeps R14's cadence, batch size
and lock unchanged and matches Live Intake v1.0.8:

- **Links.** Before any ERP write, each new file resolves its file GUID (the
  file's UniqueId, then a same-site `?d=w` sharing-link GUID, then a read-only
  `GET .../items(<ID>)/File?$select=UniqueId` on SI Projects). The Source
  Document URL is `_layouts/15/Doc.aspx?sourcedoc={GUID}&action=default`. An
  unresolved GUID fails the file instead of saving the properties page
  (`DispForm.aspx`). The lookup adds one action only when the GUID is missing.
- **Categories.** The same 34 ordered first-match rules as Live Intake (RFQ,
  QUOTATION, SHIPPING, RECEIVING, EXPENSE_SUPPORT, CONTRACT, AFE,
  TRANSMITTAL_SUPPORT and the others); `ClassificationReason` is looked up from
  the chosen category. New Choice values must exist on both lists before use.
- **PR numbers.** Project prefix, one hyphen, numeric suffix, no extension and
  no multi-PR filenames.
- `tests/classification_cases.py` holds the shared examples both flows must
  pass. Existing records are not changed; backlog repair is separate.

Build it the same way (save over `Reconciliation-Intake.ps1`), import as an
**Update** and keep it **off**. The R14 overlap caveat below still applies:
the run deadline cannot stop an action already in progress, so lock hardening
is required before turning Flow 2 on.

### Historical R14 action budget and lock expiry (v0.3.1; superseded by R16)

The expiry policy below records R14/R15 behavior, **not current deployment
instructions**. R16 and paired v1.1.0 prohibit age-based takeover; see the
paired ownership/recovery procedure above. Historical action estimates exclude
the new schema, actor and invoice work.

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
  lock is released if cleanup succeeds. The deadline is limited to half the
  expiry, but it is a pre-file guard rather than an in-flight cancellation.
  Writes are designed to be safe to repeat (find before create), so a later
  run redoes the page from the same cursor. **Safety limitation:** this check
  runs before a file and cannot stop a throttled action already in flight.
  An expired lock can therefore still permit overlap. Keep Flow 2 OFF until
  ownership/overlap hardening is implemented and validated.

**Deployment (keep it off).** Import the current
`ERP_Reconciliation_SI_Projects_v0.3.2_REPAIR_PILOT.zip` through Import Package
(Legacy) as an **Update** of the existing reconciliation flow, select the
existing SharePoint connection, and leave the flow **turned off**. Turn it on
only after lock-overlap hardening is validated and intake/sorter request use is
known. After those gates, the first nightly run can take over the old lock and
continue from the saved `LastItemID`. Check the owner's Power Platform request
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

#### Historical R13 deployment procedure - not authorization to enable R15

The following records the earlier controlled paging/write tests. Current R15
must stay OFF until the lock-overlap and request-budget gates above pass.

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
  checks before starting another file, but does not cancel an action already
  in flight. It does not guarantee that the old owner has stopped writing.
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
pwsh -NoLogo -NoProfile -File 'flows/Reconciliation flow'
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

Historical R12 acceptance procedure (not a current deployment instruction):
deploy the package with only one write-capable Flow 2 enabled. If importing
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
or automatically drain all eligible records. Larger-scale backfill uses the
R13+ durable checkpoint described above;
do not simply remove this historical bounded pilot's cap.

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

### Proposed reconciliation work queue - future multi-source/windowed phase

Read-only discovery does not create, read, or require a queue list. R13-R15
already use **ERP Reconciliation Control** for the single-source ID bookmark
and run lock. The following queue is a separate future design, not an existing
list or a prerequisite to recreate the implemented control list. Its proposed
contract is a HOU ERP maintenance list named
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

### Proposed hourly coordinator - not implemented or enabled

This future design is not the current nightly 50-file backfill and must not
be enabled without a verified request budget and overlap-safe ownership.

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

### Proposed queue-based all-history backfill - future extension

In this future design, backfill would be enabled by approved `BACKFILL` work units in the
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

### Discovery decision contract (R8 baseline; R15 classifier supersedes it)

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
6. R8 applies its historical 24 ordered document-family rules; the current
   R15 builder uses the 34 v1.0.8 rules and shared regression examples.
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
4. For current resumable backfill, only an exact `SUCCESS` event with matching
   SourceRecordKey establishes completion. An existing non-success event
   blocks advancement rather than being silently counted as covered.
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

Neither Flow 1's builder concurrency of one nor the saved live setting of three
serializes Flow 2 or independent library triggers. Flow 2 keeps trigger
concurrency off because enabling it prevents controlled manual recurrence
tests. Do not manually start another discovery while one is active. Safe
coexistence additionally depends on the live SharePoint unique constraints
already required by Flow 1:

- ERP Projects `ProjectNumber`.
- ERP Requisitions `Title`.
- ERP Source Documents `Title` (Source Record Key).
- ERP Intake Log `Title` (Source Event Key).
- ERP Reconciliation Control `Title` (current scope checkpoint/lock key).
- ERP Reconciliation Queue `Title` only if the future work-queue design is implemented.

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

**Current status:** R8's bulk discovery completed a controlled live run with
10,326 records. Subsequent bounded create-only pilots and R13 checkpointed
writes also ran live. R15 in [`Reconciliation flow`](./flows/Reconciliation%20flow)
now has v1.0.8 links, 34-category classification and PR identity parity.
A controlled R15 live run advanced checkpoint 989 -> 1039 and released its
owner; that does not prove all categories, PR writes or overlap safety.
Repair writes are implemented, not future-only, but
the flow must remain **OFF** until lock-overlap hardening and request-budget
validation pass. Full multi-source/windowed reconciliation and the proposed
work queue remain future scope. Historical procedures above are not current
authorization to enable it.

## Flow 3 — implemented procurement and approved downstream population work

Flow 3 already imports tracker data into HOU ERP, and its merged PDF branch
stages documents for review (not yet live-accepted). The separate broader
repository v1.3.0 inventory implementation is not confirmed deployed.
Additional family processors, including the approved PR/material-demand
processor and validated PDF-to-PO Lines writer, remain unimplemented work in
the current ingestion priority. Only mark a processor
available when that processor actually exists, has confirmed inputs and
business rules, and has been tested. Production writes to HOU OPS require
separate approval, schema/access verification, and controlled testing.

**Status:** tracker processing is live; the PDF pipeline is under live
validation. PR/material-demand and validated PDF-to-PO Lines processing are
approved pilot work, pending verified mappings and implementation. HOU OPS
production writers remain outside this approval.

## End-to-end ERP population roadmap

Ingestion (Flow 1 live intake and the Flow 2 resumable backfill) produces an
index of source documents and intake events. The required downstream stage turns those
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

Repository source-protection checks cover the following (static/local
verification, not a live tenant audit):

- Flow 1 (`LIve intake flow`): every create/update targets
  `sites/HoustonOperationsERP`; v1.0.8 can additionally read a source file GUID
  by item ID when needed for a valid file-opening link.
  `DeleteItem` is blocked by a build-time safety check.
- Flow 2 (`Flow2_RepairPilot.definition.json`): the only action on
  `sites/SystemsIntegrationProjects` actions are reads (`GetFileItems` and the
  R15 file-GUID HTTP lookup); all `PostItem` and HTTP `POST` writes target
  `sites/HoustonOperationsERP`.
- Flow 3, merged PDF procurement and PDF Results: source metadata/content
  operations are read-only; staging, list provisioning and evidence writes
  target HOU ERP. Excel script execution is restricted to ERP staging.
- Flow 4: reads ERP lists and writes only its dedicated ERP Reports and company
  OneDrive staging locations; weekly PDF recycling is confined to ERP Reports.

### Target Houston ERP capabilities

ERP Intake (Flow 1) and Reconciliation (Flow 2) are the raw data feed. Flow 3
and later processors turn that feed into large, sortable Houston ERP lists with
views, subtotals, and charts.

Constraint: no paid AI Builder is assumed. Data is obtained from structured
sources (Excel workbooks via Office Scripts, SharePoint list data, and folder
and file naming conventions), plus the authorized local Python/PyMuPDF/Tesseract
reader. Supported native PO tables yield review candidates; scanned pages yield
OCR text evidence, not reconstructed financial tables. The unattended cloud/
workstation round trip is still unverified. Unsupported documents remain
indexed/review evidence; entry at the point of work is preferable to guessing.

| Capability | Likely source (from samples) | No-AI approach | Readiness |
|---|---|---|---|
| RFQs | `Bid Files/<bid no> - <customer> <project>/` | Index from folder/file names; bid register fields entered or read from bid workbooks | Needs bid-register rules |
| Received POs (customer) | `Commercial/Contract/Purchase Order - <customer>` | Index documents; key values entered once per contract | Needs entry form |
| Parts requisitions | PR workbooks (`PRQ` sheet) | Office Script reads both PR form versions | Strong — structured Excel |
| Labor requisitions | PR lines with labor/service items; workpacks | Classify PR lines by UoM/model/description rules | Needs classification rules |
| Issued POs to vendors | PO Tracker; PO PDFs and per-PO workbooks | Office Script imports tracker; native PDF reader produces review candidates | Tracker importer live; PDF review automation not yet live-accepted; PDF reconciliation into PO Lines pending |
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

### Original phased plan (progress updated below)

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

**Status:** the tracker importer and its ERP lists are deployed; a successful
Kaskida tracker run is confirmed. Manual PDF extraction/upload also passed.
Merged PDF staging/results flows are imported but not yet live-accepted.
Planning completeness, PR/receipt cross-checks and automatic PDF-to-PO Lines
reconciliation remain pending. The tracker is not the sole financial authority.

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

### Standalone procurement v1.3.0 (repository build, not the deployed baseline)

**Deployment distinction:** the following describes the broader standalone
v1.3.0 repository implementation, not the current imported PDF merge. The
October 19 live exports contained a configured 625003 tracker import without
this project/document inventory. The PDF merge preserves that configured
tracker branch, runs hourly with a daily tracker gate, and discovers numbered
libraries for PDF review independently. Do not regenerate the deployed merged
flow with this older standalone builder or claim that ERP Procurement Documents
is being populated live without run evidence.

The standalone scheduled flow ("ERP Procurement Import", daily 06:00 Central)
built by `tools/build_procurement_import_flow.py` from the exported starter
`ERPPOTracker_*.zip`. The builder keeps the starter's flow identity, so the
output `ERP_Procurement_Import_v<version>.zip` imports as **Update**.
`Flow3_ProcurementImport.definition.json` is the reviewed snapshot. The
builder also generates **`powershell/ERP Procurement.ps1`**, a self-contained PowerShell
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
controlled run. This standalone implementation does not depend on a hard-coded project list;
that does not expand the preserved live tracker's project configuration.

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
import exceptions. In this standalone inventory build, direct PO PDFs and per-PO Excel workbooks
are indexed as documents only: their line items are not added to ERP PO Lines.
The separately merged PDF review pipeline extracts supported PDF candidates
into review lists, also without writing ERP PO Lines.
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

Content extraction is not part of this standalone inventory build. The
approved workstation reader now provides local PO PDF extraction and OCR
evidence through the merged pipeline above; no paid OCR service is assumed.
Invoice/RFQ content extraction and per-PO Excel parsing remain unimplemented
and need verified layouts/rules and representative samples.
The requested invoice candidates are invoice number,
supplier, invoice/due dates, PO number, currency, subtotal/tax/total, and line
items; RFQ candidates are RFQ number, buyer/requester, issue/response-due
dates, supplier/recipients, PO/project number, currency, and requested line
items. These remain review candidates. For PO PDFs specifically, the user
approved future automatic reconciliation of validated, unambiguous evidence
with conflicts held for review; that policy is not implemented in the current
build and must not be confused with blanket automatic posting.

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

#### Outstanding procurement review findings

The October 19 review identified additional issues that are not resolved by
the PDF schema/query/timestamp corrections:

- Standalone v1.3 list provisioning does not yet establish all required
  server-enforced unique business keys. Do not equate generated schemas with
  verified live uniqueness.
- The tracker parser's `committedTotal` can include cancelled POs and combine
  currencies without a labelled currency breakdown. Treat it as a diagnostic
  value, not a finance-authoritative total. Flow 4 separately filters cancelled
  commitments and groups currencies; that report logic is not the same sum.
- Some standalone inventory/list reads remain bounded rather than fully
  paginated, with continuation handling still requiring hardening. The newer
  PDF branch has its own indexed-ID paging and explicit queue-page guards;
  those do not fix every older standalone read.
- PDF candidates cannot safely share the tracker writer until stable line
  identity, revision ordering, provenance, conflicts and vanished-line
  deactivation are coordinated. The user approved validated-auto reconciliation,
  not the current unqualified promotion of every extracted line.

## HOU ERP — destination readiness and business-data gates

The October 20 portal build now prepares versioned destination schemas for
these areas under the user's explicit approval. Those are candidate destination
contracts, not connected importers or verified upstream business mappings.
The gates below still apply before collecting real data or automating posting.
Portal Deploy success is recorded, but provisioning a destination does not
establish a working importer, complete data or approved financial/HR use.

| Proposed HOU ERP data area | Requested outcome | Information needed before implementation |
|---|---|---|
| **Bids** | A list and schema for bids. | Define bid identity, project/customer/vendor links, lifecycle/status, required fields, source of truth, and who maintains it. |
| **Invoices** | Approved initial document register; verified financial extraction is separate. | Implement source-identified, duplicate-safe unverified registrations/backfill. Verify live fields and source-link representation. Financial amounts, approval/payment states and accounting authority need verified sources/rules; leave unverified values blank. |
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

**Required integration scope, confirmed October 22, 2026:** Microsoft Teams,
Outlook calendars, and email are required collaboration surfaces for the ERP
automation roadmap. They are not yet connected or implemented. This confirms
the desired channels, not permission to choose mailboxes, teams, channels,
calendar write behavior, or notification rules without the design and access
checks below. ERP-owned records remain the pilot's system of record; avoid
creating uncoordinated duplicate business data across collaboration tools.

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

For Teams, confirm the existing team/channel structure, project-to-team
mapping, intended audiences, and which events should be surfaced there. Decide
whether Teams is for links and notifications, actionable cards/approvals, or
another workflow; define duplicate suppression, escalation, and who owns the
connection. Do not post restricted HR, finance, or project content into a
channel based only on its name or membership assumption.

**Status:** the portal build prepares an operations-event destination and a
separate restricted Time Off holding area. Sources, category/lifecycle rules,
access delegation and calendar synchronization remain unconfirmed; no Outlook
calendar/PTO synchronization or Teams integration is implemented.

## Flow 4 - manual ERP reporting (v1.2.0 weekly report library)

[`powershell/ERP Reporting.ps1`](powershell/ERP%20Reporting.ps1) is a self-contained Windows PowerShell 5.1+ builder.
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

1. Download `powershell/ERP Reporting.ps1` and keep the original ERP Reporting export.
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
the HTML and applies exponential retries. Local package tests alone do not establish licensing, tenant policy, conversion
behavior, layout or live list compatibility. The successful live runs below
provide bounded evidence; they do not prove all failure/replacement cases.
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
- Material-demand register count only in this report build. October 20 inventory
  now supplies historical field metadata, but quantity/project/fulfilment
  interpretation and richer reporting mappings are not implemented/accepted.
  Production, milestones, invoices, actual costs, and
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

No source-site access, ERP list writes, Office Scripts, external runtime
renderers, email, permanent file deletion, or changes to Flow 1/2/3 are included.
The report does recycle the previous weekly PDF before renaming its replacement.
Failure between those steps can leave the canonical report name absent; recovery
requires inspecting the pending PDF and site recycle bin. Publication hardening
remains outstanding. Report HTML,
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

**Status:** required integration target, but mailbox access, ticket destination,
routing rules, regional ownership, and privacy/retention behavior are not yet
confirmed. No email-to-ticket flow is implemented.

## ERP Diagnostic Engine (planned)

**Status (October 23, 2026): requirements recorded; design not started; nothing built or deployed.**
The owner's full requirements are kept verbatim in
[docs/ERP_Diagnostic_Engine_Requirements.md](./docs/ERP_Diagnostic_Engine_Requirements.md).

**Update (October 26, 2026): Addendum A adopted; design still not started.**
The owner delegated additions/trims to the assistant.
[docs/ERP_Diagnostic_Engine_Addendum_A.md](./docs/ERP_Diagnostic_Engine_Addendum_A.md)
amends the original, which is preserved unchanged. Main changes:
- Flows only collect evidence; a repository Python analyzer does the
  analysis.
- Builders generate component manifests at build time.
- Adds file-integrity checkpoints, persisted-state snapshots and coverage of
  the worker, PowerShell and Office Scripts.
- Synthetic tests are never placed in source libraries.
- Defines an operator capture procedure and private package storage.
- Removes numeric confidence scores.
- Defers concurrency testing, the canary and UI diagnostics.
- Delivery is in Releases 0–3; Release 0 is repository-only.

Until Release 1 exists, report failures with the interim manual capture
template in Addendum A §A3.6: the failed action's raw Inputs/Outputs, not
screenshots alone.

**Design draft (October 26, 2026), awaiting owner review:**
[docs/ERP_Diagnostic_Engine_Design.md](./docs/ERP_Diagnostic_Engine_Design.md)
covers Phases 1–25. Release 0 is repository-only. Release 1 needs
approval for three HOU ERP diagnostic lists/libraries and answers to the
design's open questions. Nothing is built or deployed.

**Update (October 26, 2026): design decisions made; Release 0 built (offline,
no tenant changes).** The owner delegated the design ("I lean on your
expertise"); the open questions are answered in the design's *Decisions*
section, and its *Release 0 — as built* section records what was built.
Superseding two statements above: the design is no longer only a draft,
and component manifests are generated from the built ZIPs rather than by
the builders (Decision 6). Release 0 is the `tools/diag/` package:
- `python -m tools.diag analyze <package>`: finds the first failing
  checkpoint, last known good, evidence gaps, field lineage, PDF content
  problems and version drift. Classifies the run as `SAFE_STOP`,
  `PARTIAL_APPLY`, `DEFECT`, `UNKNOWN` or `PASS` and writes `summary.json`,
  `ai-analysis.md` and `human-summary.txt`.
- `manifest`, `flow-diff`, `schema-baseline` / `schema-audit` and
  `error-codes` work on the release ZIPs, owner exports and the October 20
  site inventory (schema only; list items are never read).
- *November 2 addition:* `python -m tools.diag release-gate [ZIPs]` (default:
  every ZIP in `packages/releases/`) scans each flow, including flows nested
  in bundles, for Parse JSON `pattern`, expressions of 8,192+ characters,
  case-duplicate action names, blank Set variable values, zero-argument
  `createArray()`, function names missing from Microsoft's expression
  reference, raw `<` in formatter JSON and action nesting over 8 levels
  (ERR-0029). `tests/test_release_gate.py` runs it on every current release
  and checks it still catches the archived failures. It is a static check,
  not import or tenant acceptance.
- *November 3 fix:* `error-codes` missed readable stops whose message is
  built per item with `concat()` (for example
  `concat('PORTAL STOP: ',items(...)?['spec']?['name'],' - ...')`). Four
  current Facelift/Restore codes were missing, including
  `Migrated_Canvas_Mismatch`, the stop the v1.1.8 Apply hit (ERR-0056).
  `tools/diag/flowpkg.py` now also registers a stop when its `_Details`
  expression contains a quoted stop prefix (`'PORTAL STOP:`, `'INVENTORY STOP:`,
  `'ERP PDF STOP:` or `'PAIRED INTAKE:`); the registry has 269 codes.
  A fifth incident fixture, `facelift-v118-overview-style-partial-apply`,
  replays that stop as a PARTIAL_APPLY.
- Four recorded incidents are replayed as tests (corrupted PDFs, v1.1.2
  partial apply, v1.1.7 ownership safe stop, Flow 1 `Source_Link`): 29 tests
  in `tests/test_diag_tools.py` and `tests/test_diag_incidents.py`.
- Until Release 1, report failures using
  [docs/ERP_Diagnostic_Manual_Capture.md](./docs/ERP_Diagnostic_Manual_Capture.md).

First schema-audit finding: Site Pages `Description` is read-only
(`ReadOnlyField`) in the October 20 inventory, yet Portal Deploy, facelift
v1.1.7 and Restore r2/v1.1.7 write it directly. This is consistent with the
October 23 r2 result where only Overview's Description was not retained.
Whether SharePoint ignores or rejects those writes is unverified in the
tenant; review it before the v1.1.7 apply. Release 1 (tenant lists and flow
instrumentation) still needs owner approval.

**Update (October 26, 2026) - whole chain, not one run.** The engine now maps
the entire system and takes in everything it is given:
`python -m tools.diag pipeline` maps every flow's list reads and writes,
field value expressions, triggers, named routes and the hand-offs between
intakes, processors and routers (snapshot:
[docs/ERP_Pipeline_Map.md](./docs/ERP_Pipeline_Map.md)). `analyze` reads list
rows (`records/<n> <List>.csv`), deployed export ZIPs and site inventories
from the evidence package and names the upstream writer when a value is lost
between lists. New static findings: intake v1.2.0, PROC-HANDOFFS and RECON
write ERP Intake Log `SourceEditor*` fields that only the prepared paired
Setup v1.1.0 provisions (Setup must run first); nine ERP lists postdate the
October 20 baseline (a fresh Site Inventory is recommended); no package
writes outside the ERP site. 40 diagnostic tests.

**Update (October 26, 2026) - ERP Health Check (Release 1a, built, not yet
run).** A manual, SharePoint-only flow, `ERP Health Check` v1.0.0
(`powershell/ERP Health Check.ps1` or `ERP_Health_Check_v1.0.0.zip`). It
exports to `ERP Staging/ERP-Health-<time>-<run>/` the whole ERP site (list
catalog, every schema, every row; ERP data is expendable in alpha), a
create/read/update/recycle probe on each ERP list, and the metadata of every
item in the 13 source libraries (read only). `python -m tools.diag health
<downloaded zip>` reports:
- schema drift and fields/lists the flows write but that are missing live;
- failed and stuck statuses with their error texts;
- fields never filled;
- where source files stop in the chain (not intaken / reached only Intake
  Log and the queues);
- whether the PO Tracker changed after the last import.

The flow cannot read run history (no connector action exists); add portal
run-history CSVs if needed. See the design doc, Release 1a. 50 diagnostic tests.

**Owner rule (October 26, 2026) - sandbox vs. source.** The current ERP site is
a sandbox. Its data is mass-intaken, may be wrong, stale or unusable, and is
used to refine import/processing/routing logic. The site will be sanitized and
re-imported once it is verified against the project roots. The source
libraries (SystemsIntegrationProjects project roots) hold live project work.
They are never written, moved or tampered with by any flow or diagnostic. The
Health Check reads them with GET requests only, and its writes go to
HoustonOperationsERP only.

**Update (October 26, 2026) - Flow Inventory and fidelity (Release 1b, built,
not yet run).** `ERP Flow Inventory` v1.0.0 is a manual flow. It uses only the
read operations of the Power Automate Management connector. It exports every
flow the run account owns (state, connections, trigger/action summary,
suspension estimate) and, for an environment admin, all users' flows and the
full deployed definitions. The analyzer:
- matches each deployed flow to its repository component and version (exact
  diff when definitions are available);
- reports suspended, duplicated, drifted, unmapped and not-deployed flows;
- tells whether the flow that should move stalled files onward is running.

The Health Check analyzer now also measures **ERP accuracy against the project
roots** (project number, file name, capture time, orphaned paths, and the
project register in both directions). Run history is still not available.
Details: [Design: Release 1b](./docs/ERP_Diagnostic_Engine_Design.md#release-1b--flow-inventory-and-fidelity-as-built-2026-10-26).

**Update (October 26, 2026) - Procurement data quality (Release 1c, built, not
yet run).** `ERP Health Check` v1.1.0 replaces v1.0.0, which was never
imported. It also copies the newest 30 `PO Tracker*.xlsx` workbooks into its
export folder. They are read from the source with GET only, never changed.
`tools/diag/procurement.py` then reports:
- requisitions or other records whose lookup points at a deleted record;
- vendor-name variants that split totals, and supplier values that are not
  vendors;
- PO Tracker imports that re-read the same file;
- whether missing due dates are blank in the tracker or lost by the importer.
Details: [Design: Release 1c](./docs/ERP_Diagnostic_Engine_Design.md#release-1c--procurement-data-quality-and-tracker-content-as-built-2026-10-26).

**Update (November 2, 2026) - Health Check v1.1.2, resumable source reads
(built, not imported; ERR-0004).** The 10/27 v1.1.0 run ran out of its request
budget (995 requests) before it read four source libraries and one PO Tracker
copy. v1.1.2 keeps the same 996-request cap: on the simulator fixtures one counted request
costs about 4.3 to 5.9 flow actions, so a capped run already uses most of the
approximately 6,000 daily requests every flow shares (DERIVED, not measured in
the tenant). Instead the run can be split.
- **Inputs.** *Part: ALL, ERP or SOURCE*: `ALL` (default: ERP site and source
  libraries), `ERP` (ERP site only) or `SOURCE` (source libraries only).
  *ALL/SOURCE: source library numbers*: blank for all 13, or a comma-separated
  list of 6-digit library numbers (ALL or SOURCE only). A bad Part, a list with
  Part ERP, or an unknown number stops the run with `HEALTH STOP` before
  anything is read or written.
- **Tracker reserve.** Source reads keep two requests back for each PO Tracker
  found so far, plus one more (up to 30), so a found tracker is still copied.
  Known limit: if one page finds two or more new trackers as the budget runs
  out, the extra ones can still be `NOT_READ`.
- **Resume.** `COMPLETE.json` lists the unread libraries in `resumeLibraries`.
  If it is not blank, run Part `SOURCE` with that value, on another day to
  respect the daily allowance.
- **Analysis.** `python -m tools.diag health <ALL or ERP export>
  <SOURCE export> [...] [<flows zip>]` merges the runs: each library comes from
  the latest run that read it fully, and a tracker error clears only when a
  run copied that file. The report adds `EXPORT_MERGED`, `SOURCE_PART_NOT_READ`
  and `RESUME_SOURCE_LIBRARIES` and shows a "Parts" line. Exports from
  different sites, two ALL/ERP exports, or SOURCE exports alone are refused.

Import `ERP_Health_Check_v1.1.2.zip` as **Create as new** (like earlier
versions, it is built as a new flow) and run it in place of the v1.1.0 flow.
Tests: `python3 -m unittest tests.test_health_check tests.test_diag_health`
(14 + 14). Local evidence only.

**Update (November 2, 2026) - Health analyzer, per-library intake window
(ERR-0008; analyzer only, no package change).** Each intake flow started on
its own date: the 13 flows were created on 10/21, and the libraries' first
Intake Log rows fall between 10/21 and 10/23 (600000 since 10/12). The
analyzer had counted every library's unreferenced files from the site's first
Intake Log row (10/12). The source → list chain therefore over-counted
`SOURCE_NOT_INTAKEN` for 521000–526000 (DERIVED). The analyzer now:
- starts each library's window at its own first Intake Log row, matched by
  file key or by the library number in SourceRecordKey, SourcePath or Title.
  It uses the site's first row only when the library has none, and the
  finding says so;
- ends the window when the export started, because ERP lists are read before
  the sources;
- adds the table columns "Intake start (basis)", "Not taken in", "Before intake
  start" and "Changed during export", and the INFO finding
  `SOURCE_CHANGED_BEFORE_LIBRARY_INTAKE` (outside the live window; a
  reconciliation backfill matter, not an intake miss);
- adds a change profile to each not-intaken finding (per day, top editors, top
  folders, largest same minute), and the INFERRED INFO
  `SOURCE_BULK_CHANGE_SUSPECTED` when 50 or more unreferenced files share one
  modified minute.
The trigger comparison found no difference to explain: every saved intake
trigger is the same (properties-only created-or-modified, five-minute polling,
splitOn, concurrency 3, no conditions) and points at its own library. Live
definitions are still unreadable (ERR-0005). The 10/27 numbers can't be
recomputed here because the raw export ZIP is not retained. The next Health
v1.1.2 export, analyzed with this version, will show them. Tests:
`python3 -m unittest tests.test_diag_health` (19). Local evidence only.

Goal: a permanent diagnostic, observability and repair-support engine for the
SharePoint / Power Automate ERP. Given only this repository and one exported
diagnostic package, an AI coding agent with no tenant access must be able to
find the narrowest defensible failure boundary: what failed first, its inputs
and outputs, expected versus actual, downstream symptoms, the environment and
version fingerprint, the changes since a known-good baseline, the likely
repository files, and a regression test that would prove the repair. Key rules
from the requirements:
- Report runtime status and business-validation status separately. A run that
  "Succeeded" but lost a field (for example ProjectNumber becoming null) is a
  logical failure.
- One correlation/trace ID propagated through every checkpoint.
- Field lineage, data contracts, SharePoint and connector probes, router
  diagnostics, concurrency/idempotency tests, synthetic transactions,
  known-good baselines and a diagnostic coverage map.
- Sanitized, machine-readable package output with a fixed result layout
  (Overall Status through Recommended Regression Test).
- UNKNOWN is acceptable; invented certainty is not. Missing evidence must be
  named.

Delivery order set by the requirements: first an engineering design covering
Phases 1–25 (architecture through implementation sequence). No single large
Power Automate flow is to be generated before that design is reviewed. Existing
evidence this can build on: the facelift `Workspace_Ownership_Details` /
`PresentationWarnings` reports, Flow 3 import findings, ERP Portal Audit, the
local Power Automate simulators under `tests/harness/`, and the retained
exports in `packages/exports/`. Tenant writes, schedules and new lists remain
subject to the change-control gates below.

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

AI-generated reference data, including the proposed master parts list, is
unverified candidate data. Preserve provenance and corroborate entries against
manufacturer information and actual procurement/engineering documents before
using them as authoritative mappings, quantities, prices or specifications.
Do not let candidate data silently overwrite verified ERP records.

## Historical unspecified request

An earlier request ended with “I also wanted to add this in but havent done it
yet..” without specifying an item. This is not the latest request and does not
supersede the explicit roadmap above. No additional requirement is inferred
from that unfinished sentence.

## Work log

A running record of delivered work and live status. Add a dated entry for each
release or live confirmation; keep the detailed behavior in the flow sections
above.

- **November 3, 2026 19:30 UTC - First post-template Site Inventory export is partial; template changes listed (ERR-0062, ERR-0063).**
  The owner's ERP Site Inventory v1.1.0 PAGES run
  `08584078739303334828266193270CU15` was downloaded with no
  `COMPLETE.json`. It holds the site, navigation and theme files, the
  58-list catalog, and the schema of the first 16 lists, but none of the
  Site Pages records. It was either still running or failed on ERP Invoices;
  the run status is needed (ERR-0063).

  Compared with the 10/28 SCHEMA export (OBSERVED), the template:
  - set the homepage to `SitePages/ProjectHome.aspx`;
  - changed the theme to Teal;
  - created the Events, Issue tracker list and Progress tracker list lists;
  - grew Site Pages from 28 to 31 items;
  - added Calendar, Project tracker, Issue tracker and Documents links to
    the nav. The old Documents, Pages and Site contents links are gone, and
    the old ERP list links are still there in the overflow.

  Simulated with the v1.1.10 Restore: it now stops on the changed homepage
  with 0 writes, so it is safe but undoes nothing until the homepage is
  decided. No package rebuilt; no tenant action by the assistant.

- **November 3, 2026 18:31 UTC - Facelift v1.1.10 restored and applied in the tenant; live defects logged (ERR-0058 to ERR-0061).**
  Owner-reported screenshots: Restore run `08584078856599843521618504180CU26`
  Succeeded; the Facelift Preflight (run `08584078852619131962696092516CU25`)
  Succeeded; the owner then ran the Apply (run ID not shown). The site shows
  the facelift and the "ERP Workspaces" menu, which the Apply creates only
  after every page passes its readback (DERIVED). Owner review found:
  Quick Links tiles and "Related workspaces" show icons with no names or
  links (ERR-0058; Suspected: our markup lacks the per-item HTML properties
  that SharePoint's own saved Quick Links carry, and the preview read the
  JSON instead); the menu sits in the top bar's "…" overflow (ERR-0059;
  Confirmed: the new node is appended after 13 existing ones); the metrics
  panel is empty because Portal Refresh has never published a snapshot
  (ERR-0060); and Projects lacks the project-folder link while Receiving
  repeats Procurement's list (ERR-0061). New Prevention rule 44. The owner
  is weighing a layout based on Microsoft's "Project management" site
  template; Microsoft says applying a template to an existing site creates
  a new home page and content with no automatic undo, so it must be tried on
  a test site and rebuilt in our restorable package. ERR-0056 waits only for
  the Apply run's evidence. No package rebuilt; no tenant action by the
  assistant. *18:45 UTC:* the owner reports the template was applied to HOU
  ERP itself (ERR-0062) and chose a template-style redesign as the next
  Facelift version. Before any Restore or Facelift run, the owner sends an
  ERP Site Inventory PAGES export so the redesign is built from the live,
  post-template site.
- **November 3, 2026 15:05 UTC - Facelift v1.1.10 built: the apostrophe risk is closed locally (ERR-0056).**
  The owner chose to build the fix before any Apply. v1.1.10 removes the
  apostrophe from the four privacy pages (ERP-Financial-Transactions,
  ERP-Employee-Directory, ERP-Employee-Expenses, ERP-Time-Off). They now say
  "This page inherits access from the site; it does not enforce separate
  restrictions." Every canvas comparison in Facelift and Restore now treats
  `'`, `&#39;`, `&#x27;` and `&apos;` as one character, because a library
  title written into page text at run time could still carry one. The
  simulator can re-spell `'` in each of the four ways. A new test keeps
  packaged page text to characters seen in saved live readbacks (rule 43).
  Compared with v1.1.9 (DERIVED from the ZIPs), apart from the package's own
  flow ID: the Facelift differs only in 4 version labels, 6 comparison
  expressions and the canvases of the 4 privacy pages (the other 22 pages are
  the same); the Restore in 1 version label, 8 comparison expressions, the
  same 4 canvases and 4 backup-version checks. Stop codes and messages are
  unchanged (33 Facelift, 31 Restore; registry 269 codes). Restore v1.1.10
  accepts v1.1.3–v1.1.10 backups, including the November 2 v1.1.8 backup.
  New regressions: a library titled "Owner's Files" applies and restores in
  all four spellings, and the same site stops v1.1.9 on 7 pages; the v1.1.8
  replay also runs with re-spelled apostrophes. Local results: 86 focused
  Facelift tests pass; 62 release-folder, release-gate and diagnostic tests
  pass; release gate 0 findings across 28 flow ZIPs. Full suite: 491 tests in
  751 seconds with no assertion failures and the same two known Windows Forms
  setup errors (ERR-0036), so not a clean full-suite pass. Archived the v1.1.9
  Facelift, Restore and review bundle (never imported) with unchanged bytes;
  r2 is unchanged. SHA-256:
  Facelift `ad4d8b3d28b3c75910b156905e4ad6f11814e9c430040e6a44841f60402fbe1a`;
  Restore `e118fc34d690397c10e3a6305c8b8391efa63ec904674a198f717f9285397594`;
  review `f2e3dc95d23875d9924eea3c4dc19c64238036c7b98a84387d7604516237825b`.
  How SharePoint stores an apostrophe is still not OBSERVED.
  Next (owner): import Restore v1.1.10 as Update and run it with the v1.1.8
  backup folder; after RESTORED, run the Facelift v1.1.10 Preflight, then the
  Apply, unless a page other than Overview and the four privacy pages failed
  on November 2. Never rerun v1.1.8 or v1.1.9, and never clear the lock. Not
  imported or run; no tenant actions or commits.

- **November 3, 2026 14:45 UTC - ERR-0056 logged for closure; scanner gap split out; rule 43.**
  The owner asked for the Overview failure to be logged so it does not happen
  again, and to be closed once fixed. ERR-0056 now has: a note on why it was
  missed (the Preflight writes nothing, so the Apply's readback is the first
  real test of new markup); close criteria (Restore v1.1.9 RESTORED and lock
  released, the November 2 page list checked, then a complete v1.1.9 Apply);
  and an open risk. Four pages have an apostrophe in their text
  (ERP-Financial-Transactions, ERP-Employee-Directory, ERP-Employee-Expenses,
  ERP-Time-Off). None of the 57 saved live page readbacks shows how
  SharePoint stores one, and the comparison does not treat `'` and `&#39;`
  as equal. So the v1.1.9 Apply now waits until the November 2 loop shows
  that Overview was the only failed page; Restore and the Preflight are safe
  either way. Re-checked v1.1.9 against the live Overview readback with the
  run's own list, view, site and library values: v1.1.8's rules reject it,
  v1.1.9's accept it (DERIVED). The scanner gap is now its own entry,
  ERR-0057; `error-codes` reproduces the 269-code registry byte-for-byte, and
  `analyze` on the November 2 package quotes the registry meaning. New
  Prevention rule 43: list every way SharePoint re-spells what a package
  writes and cover each one for the whole class, in the comparison and the
  simulator, before shipping. No package was rebuilt; no tenant actions or
  commits.

- **November 3, 2026 14:20 UTC - Facelift v1.1.8 Apply stopped part-way; v1.1.9 built (ERR-0056).**
  Tenant (owner-reported, November 2): the v1.1.8 Preflight passed with no site
  change (26 pages, 57 views); the Apply, run
  `08584079600920279319170262862CU20`, stopped at `Migrated_Canvas_Mismatch` on
  ERP-Overview.aspx after writing. Cause confirmed from the owner's
  `Read_Migrated_Canvas` output: SharePoint ends every inline style with `;`,
  and v1.1.8 accepted that only on the two header colours; the Overview hero
  image style is the only other inline style. v1.1.9 accepts that `;` in every
  canvas comparison in Facelift and Restore. Restore v1.1.9 accepts v1.1.3–v1.1.9
  backups, including this one. The simulator now adds `;` to every style. The
  pages v1.1.9 writes are identical to v1.1.8's. A new regression replays the
  live failure, Restore v1.1.9, a v1.1.9 Apply and a second Restore. Also fixed
  the error-code scanner, which missed four readable stops built with
  `concat()`, including this one (registry: 269 codes). Wrote a MANUAL
  diagnostic package and a sanitized incident fixture. `analyze` reports
  PARTIAL_APPLY / READBACK_MISMATCH, CP-100 to CP-110, plus the expected
  version drift (1.1.8 deployed, 1.1.9 built).
  Local results: 83 focused Facelift tests pass; 55 diagnostic, incident,
  pipeline and release-gate tests pass; 7 release-folder tests pass. Release
  gate: 0 findings. Full suite: 488 tests in 792 seconds with no assertion
  failures and the same two known Windows Forms setup errors (ERR-0036), so
  not a clean full-suite pass. Archived the v1.1.8 Facelift, Restore and review
  bundle with unchanged bytes; r2 is unchanged.
  SHA-256:
  Facelift `17a3f8ea79d2b0d6929b75c753935424ef0fbbd231ac40b7bddccc814ad6dc90`;
  Restore `ea37f652c1cdefabc6039716afab80329994d39cd5c748c205cb74a66b2b8ba4`;
  review `766f60ee90da5209589982a1c37a91559ee8aa4c7989b98001594506655403f4`.
  Next (owner): send the failure evidence; import Restore v1.1.9 and run it
  with the v1.1.8 backup folder; after RESTORED, v1.1.9 Preflight, then Apply.
  Never rerun v1.1.8 or clear its lock. Not imported or run; no tenant actions
  or commits.

- **November 2, 2026 18:07 UTC - Facelift v1.1.8 base-UI test release.**
  Owner approved the build, Description option B, native base UI before later
  owner styling, and the public hero for testing. Last loaded Restore remains r2.
  Four companion bindings now have independent Preflight/backup/Apply/Restore
  contracts; historical backups remain supported without changing frozen r2.
  Description is absent from page MERGEs; optional metadata failures warn and
  critical-state failures still stop. Newly generated summaries no longer block
  current Restore solely for cosmetic drift (ERR-0024).
  Native rendering rejects mismatched list/view/root tokens and builder drift.
  Health mockup uses PDF Queue/PDF Jobs columns; tables and open navigation stay
  within tested local viewports (ERR-0052–0055).
  Full pre-release source run: **482 tests ran, no assertion failures, two
  known Windows Forms class-setup errors (ERR-0036)**; not a clean full-suite
  pass. Earlier source/harness failures and their fixes remain in the error log.
  After packaging: six focused ZIP-parity/preview tests passed. Actual released
  definitions passed read-only Preflight, every list/view/root assertion, and
  complete/page-publish-failure/activation-failure recovery simulations.
  All **26 native pages equal generation from the shipped ZIP**; all 52 local
  pages passed **208 browser cases** at 320/390/768/1440 with navigation open,
  and 860 local-link occurrences resolve. Ten-width shell regression also
  checks that the last menu link is not clipped. HTTP(S) was blocked throughout;
  no live glyph/theme/image, permissions or SharePoint rendering acceptance.
  The versioned review bundle contains both page sets and its 55 members pass
  integrity/byte checks. Both flow ZIPs and all 28 current flow ZIPs pass the
  release gate with 0 findings; all 30 current ZIPs pass CRC. Archived v1.1.7
  Facelift/Restore and the unversioned review ZIP; all 65 pre-existing package
  hashes, including r2, are preserved. Refreshed the diagnostic code registry.
  SHA-256:
  Facelift `071005b47ab9920763b2e78ce5991c32b85c9894d877ab38a3b778a0acfca3c4`;
  Restore `d14b37a5be269ccedb1e5326ceaca496cf8ac4491553d6f60a50410956c60a3f`;
  review `6e9f264c7dafaa2ef9292185bd45075943fb74ca3e71a0197871fcb07683253d`.
  Next: owner reviews native preview, imports matching flows as Update and runs
  **Preflight only = Yes**; separate approval before Apply. Restore is recovery,
  not an installation step. ERP-hosted hero remains a go-live prerequisite;
  theme/styling is owner-managed. No tenant actions or commits. Portal v1.0.3
  remains deferred until Dispatch business-output acceptance.
  **18:25 UTC final post-archive verification:** the complete suite ran
  **485 tests in 615.829 seconds**, with no assertion failures and the same two
  Windows Forms setup errors (ERR-0036). All seven release-folder/checklist
  tests passed. All 65 old and three new ZIP hashes and bundle/output parity
  remain unchanged; the 28-flow release gate again reports 0 findings.

- **November 2, 2026 17:16 UTC - Dispatch explanation and Facelift shipping review.**
  Owner screenshot/report shows **Processors Dispatch v1.2.2 succeeded**;
  actual Dispatch_Summary counts and destination records are not supplied.
  Do not confuse it with Reconciliation v1.2.2 or treat flow success as
  PR/invoice/tracker/PDF business acceptance. Dispatch v1.2.2 changes only
  the invalid empty-array initializer and version strings from v1.2.1;
  it retains business-first 3+4 selection and guarded stale-request retirement.
  Reviewed the builder, source identity checks, downstream worker/Tracker
  paths, shared Portal/Facelift/Restore helpers and schema evidence.
  **163 existing tests passed** across nine focused suites in 416.346 seconds;
  release and archive ZIP hashes stayed unchanged. Three target ZIPs pass
  the release gate. Eight directly related Python files compile and the
  mockup generator passes `node --check`. Resolvable Dispatch writes match
  the retained schema; the four Facelift/Restore Description write warnings
  remain (ERR-0024). This is not a fresh tenant schema validation.
  **New blocker ERR-0052:** an independent actual-list binding assertion
  fails for all four companion panels after a successful simulated apply.
  Existing tests and exact package/preview parity had not caught it.
  **All 26 saved native previews match fresh in-memory package generation.**
  Offline Chromium comparison of all 26 page pairs also finds matching page
  titles, section emphasis sequence, list labels, Quick Link group headings
  and navigation; it does not establish correct list bindings or pixel parity.
  Mockups assume Nessco Tech theme, drawn icons and sample rows; the native
  preview intentionally uses neutral emphasis, icon names and no runtime rows.
  ERR-0053 records Health's incorrect sample-list contract; ERR-0054 records
  local Overview mockup overflow (468 px document at 390 px viewport).
  HTTP(S) was blocked throughout the browser review, so external images and
  live SharePoint rendering were not tested. **Hold v1.1.7 apply; recommend
  v1.1.8 plus compatible Restore**, with per-list binding tests and the
  separate Description/hero/theme decisions. Portal v1.0.3 remains deferred
  under option A until Dispatch output acceptance. No source fixes, package
  rebuilds, tenant actions or commits in this review; records only.
- **November 2, 2026 16:42 UTC - Six-task verification and Portal timing decision (local only).**
  Independently reran 18 suites: **305 tests passed**, including the six
  Reconciliation rotation tests, all five facelift suites and installer/package
  parity checks. All 30 release ZIPs passed CRC checks and retained their
  pre-test hashes; Reconciliation v1.2.2, Health Check v1.1.2 and both Facelift
  v1.1.7 hashes match the records. Health's shipped definition matches its
  builder; all 39 current/archived/bundled Intake triggers match with the
  correct per-library mapping.
  Found and fixed an offline release-gate defect (ERR-0029): malformed JSON
  was silently skipped by a broad `ValueError` catch. Only a readable
  non-flow bundle is now skipped; malformed standalone/nested flows fail.
  The focused follow-up ran **61 tests, all passed** (overlaps the 305-test
  run). Current gate: **28 flow ZIPs, zero findings**.
  Corrected the Task 6 inference below: a successful r2 rerun can skip the
  page MERGE entirely, so it does not prove Description-write acceptance.
  Facelift remains built, not applied; its Description-policy decision,
  fresh Preflight, owner apply approval and visual/access acceptance remain.
  The six-task completion claim was too broad: Portal's installer is fixed,
  but its readiness labels are not implemented. **Owner selected option A:**
  wait for Dispatch v1.2.2 acceptance, then build Portal v1.0.3 once.
  No package rebuilds, tenant actions or commits during verification.
- **November 2, 2026 - Facelift Description-write options (analysis only; no package change).**
  ERR-0024, checklist Task 6. Compared the four Site Pages Description writes
  in Facelift and Restore v1.1.7 with Restore r2, which ran live on 10/23. The
  Restore Description actions, page write and Publish have the same
  definitions as r2. r2 restored Overview through the MERGE-with-Description
  branch, so the write was most likely accepted, and SharePoint replaced the
  value after publish (DERIVED; no action output kept). The follow-up
  `ValidateUpdateListItem` steps only warn on failure. Options A (keep,
  recommended), B (drop Description from the page MERGEs, v1.1.8) and C
  (remove all four writes, v1.1.8) are in `packages/checklist.md` item 10 for
  the owner. v1.1.7 stays current; the Preflight-only rerun is still owed.
  *(16:42 correction: the branch-execution inference and unconditional
  recommendation were too strong; see the verification entry above.)*
- **November 2, 2026 - Portal installer regenerated (local only; no package change).**
  ERR-0035, checklist Task 5. `powershell/ERP Portal.ps1` was regenerated from
  `tools/build_erp_portal.py` (the shared `build_package` signature). The old
  and new installer code produce the same Deploy, Refresh and Maintenance
  packages as the shipped v1.0.2, apart from the per-build flow identity, so
  v1.0.2 stays current. The fixed test exposed a second drift:
  `mockups/ERP_Portal_Preview.html` had been missing since 10/26. It is
  restored from the builder, byte-identical to the deleted copy.
  `tests.test_erp_portal` 20/20, including the `pwsh` installer run. The
  readiness-label work (Next 7) waits for an owner decision.
- **November 2, 2026 - Intake trigger comparison and per-library intake window (local only).**
  ERR-0008, checklist Task 4. The 13 Intake v1.2.1 ZIPs and the 26 saved
  v1.2.0 definitions have the same trigger, each wired to its own library.
  Each library's first Intake Log row is on a different date (10/21–10/23;
  600000 since 10/12), so the Health analyzer's site-wide 10/12 window was
  over-counting. `tools/diag/health.py` now uses a per-library window that ends
  at the export start, reports files outside it separately, and adds change
  profiles and a bulk-change flag. 5 new and 2 updated tests in
  `tests.test_diag_health`. A global window, no export cutoff, and a threshold
  of 49 or 51 each made a test fail as intended. Added Prevention rule 39. No
  package or tenant change.
- **November 2, 2026 - Health Check v1.1.2 resumable source reads (local only).**
  Built `ERP_Health_Check_v1.1.2.zip` (SHA-256 `a8f032e7…f8d248`) for ERR-0004
  and archived v1.1.1, which was never imported. New Part (`ALL`/`ERP`/`SOURCE`)
  and source-library inputs, input stops before any read or write, a PO
  Tracker request reserve, and `resumeLibraries` in `COMPLETE.json`. The
  analyzer merges an ALL or ERP export with SOURCE exports. The 996-request cap
  is unchanged (see the update block above). 7 new flow-simulator tests and 8
  new analyzer tests. A sweep of budget start points and five deliberate
  merge-rule breaks each made a test fail as intended. Added Prevention rule 38.
  Not imported; no tenant actions.
- **November 2, 2026 - Reconciliation v1.2.2 rotation and release gate (local only).**
  Added `python -m tools.diag release-gate` (`tools/diag/release_gate.py`,
  8 tests) for ERR-0029. Built `ERP_Reconciliation_v1.2.2.zip` as an Update of
  v1.2.0 with `--reconciliation-only` and archived v1.2.0 and v1.2.1 (ERR-0047). The new
  default, AUTO, takes the unlocked control row with the oldest `Modified`.
  Claim and release always write that row, so a library with no new files
  (the 10/27 Health Check counted 0 files in 518000; not confirmed in the
  tenant), a held lock or a failing page cannot
  block the other libraries. Rows that the claim checks would stop on (a
  cursor that is not a whole number, or two rows with one library's name) are
  passed over, because those stops write nothing and would repeat. If no row
  qualifies, the run stops before any write at
  `NO_ELIGIBLE_RECONCILIATION_LIBRARY`, which is now in the error-code
  registry. 6 new tests use the 10/28 control-row snapshot. They check that
  all 13 rows get a turn over 26 runs, the passed-over rows, explicit choice,
  the empty-candidate stop, Update identity and the release gate. Four
  deliberate code breaks (removing the lock, cursor-format or duplicate-name
  filter, or the `Modified` ordering) each made a test fail. The first build,
  v1.2.1, lacked the last two filters. It was rebuilt once under the same
  number to add them, which breaks Prevention rule 25. That was corrected by
  building v1.2.2 and archiving v1.2.1, which was never handed over and must
  not be imported. `--reconciliation-only` now refuses to overwrite an
  existing version. v1.2.2 SHA-256 `557c4a6c…3db0b4b`. Wrote the manual run plan: one AUTO run per day
  after Dispatch v1.2.2 is accepted. At that rate a full pass is not feasible
  (at least 490,000 files; at least 9,800 runs), so coverage is an owner
  decision. Not imported; no tenant actions.
- **November 2, 2026 - Checklist repairs: diagnostics, Tracker and PDF worker (local only).**
  Built Health Check v1.1.1, Flow Inventory v1.0.1 and Tracker-Only v1.2.1
  from the existing builders. Health Check now supplies explicit empty-array
  variables and nonblank Set Variable expressions; Flow Inventory no longer
  uses zero-argument `createArray()` fallbacks; Tracker reset now uses
  `@string('')`. The Tracker package is an Update preserving the imported flow
  identity, built with the new `--tracker-only` path rather than rerunning the
  full handoffs builder. Archived the three superseded standalone ZIPs and
  added a bounded 60-second/5-second-poll PDF worker sync wait with late-sync
  and timeout regressions. Regenerated the embedded PDF installer, built
  standalone worker Update v1.2.1, and archived the superseded handoffs bundle.
  Refreshed [packages/checklist.md](./packages/checklist.md), including the
  exact release list. `tests.test_document_processors` and
  `tests.test_po_automation` (86 tests combined) and the
  focused Health Check, Flow Inventory and diagnostic pipeline tests (27 tests)
  pass. The first post-archive run found a Tracker donor path still pointing
  into `releases/`; it now uses `archive/`. The Flow Inventory bundle-mapping
  regression now inspects the archived bundle. Final focused run:
  `tests.test_release_folder tests.test_document_processors
  tests.test_health_check tests.test_flow_inventory tests.test_diag_pipeline
  tests.test_po_automation` — 120 tests pass. The published worker and Tracker
  ZIPs and their checksums/Update identity were verified. ERR-0001 is fixed locally;
  Health Check request-budget work (ERR-0004), Flow Inventory's HTTP 403
  workaround (ERR-0005), vendor data (ERR-0013) and tenant deployment/acceptance
  remain open. No tenant actions; these local builds are not live acceptance.
- **November 2, 2026 - Release fix checklist, archive rule and W45 report (local only).**
  Owner rule: when a release version is superseded by its fix, move it to
  `packages/archive/` in the same change. Added
  [packages/checklist.md](./packages/checklist.md): the fixes still owed on each
  of the 30 current release files, planned fix versions, an archive log and the
  exact release file list. Added `tests/test_release_folder.py` (7 tests pass;
  checked that it fails when a superseded file stays in `releases/`, a file is
  in both folders, or a newer revision is archived). Nothing needed archiving
  today; the handoffs bundle stays because it alone carries the worker update.
  Found from code (not run): a full rerun of the processor-handoffs builder
  would put the 13 Intake v1.2.0 ZIPs back into `releases/` and overwrite the
  Dispatch v1.2.2 Update ZIP with a create-new package (ERR-0028). The 10/29
  600000 run executed `Update_ERP_Project_Index`, which neither saved 600000
  ZIP contains, so the live flow is most likely the first, pre-correction
  v1.2.0 build (ERR-0032). Took in the W45 Operations Report: ERP Projects
  33 → 41, PO Lines unchanged at 654, vendor variants still present (ERR-0013),
  and requisitions 1–4 still missing from the register (ERR-0002). No tenant
  actions.
- **November 2, 2026 - Offline release audit and activity errors recorded.**
  Audited 30 release ZIPs; 14 Update donor identities/connections preserved.
  Schema audit: no missing fields, five existing Description write warnings.
  Full isolated suite: 426 tests, one known Portal installer failure and two
  known Windows Forms setup errors; no new archive regressions. Original
  package/installer bytes unchanged. This is not a fully green release gate.
  Corrected the earlier claim that failed Dispatch v1.2.1 could not write:
  waiting-worker polling can write before its initializer fails (ERR-0049).
  Owner's new evidence updates ERR-0032/0048 and adds ERR-0050 (526000 missing
  source item) and ERR-0051 (525000 queue-identity guard). Intake v1.2.1 does
  not yet prove either new incident repaired. Deployment labels trail local
  releases; live definition fingerprints and acceptance remain unverified.
- **October 28, 2026 - Dispatch v1.2.2 fix; superseded packages archived (local only).**
  The owner imported Dispatch v1.2.1. Its first run failed at
  `Initialize_RetiredRequestIds` because `createArray()` with no parameters is
  invalid on the platform (ERR-0048, Prevention rule 35). It wrote nothing.
  *(2026-11-02 correction: not established. `Sync_Waiting_Requests` runs
  before the failed initializer and can write; see ERR-0049.)*
  Built v1.2.2, which uses a literal `[]`, and added a static regression test.
  Not yet imported. Owner screenshot of ERP Reconciliation Control confirmed
  ERR-0047 (no run lock held). Superseded ZIPs moved from `packages/releases/`
  to the new `packages/archive/`. Builders and tests that use them as donors now
  read from the archive. `packages/releases/` now holds only the latest revision
  of each package (30 files).
- **October 28, 2026 - Dispatch v1.2.1 throughput revision; reconciliation gap logged (local only).**
  The 10/28 RECORDS export showed Dispatch running at its 3-per-hour cap
  (about 71 rows/day) against about 330 new rows/day. Half of PENDING was
  older versions of a file already queued, and about 38 business rows were
  waiting behind metadata. Built `ERP_Processors_Dispatch_v1.2.1.zip` (Update):
  business families are selected first (3 per run) plus 4 general rows, and
  older queued versions are retired as `SUPERSEDED` without a source read. The
  estimated cost is about the same as today. The simulator gained a real OData
  filter parser. 5 new tests; `tests.test_document_processors` 46 OK, and 123
  OK in the related suites. `flow-diff` shows only the intended changes. Owner
  report confirmed from the export: Reconciliation Control advanced only
  519000/526000/600000 (and 518000 once, without moving its cursor). It is a
  manual 50-item, one-library flow with no rotation (ERR-0047). Not deployed.
- **October 28, 2026 - Processor and dispatcher package audit (offline).**
  - Reviewed the v1.2.0 processor-handoffs release against the open processor,
    queue, PDF and tracker findings. The current release already contains the
    documented local fixes for dispatcher schema/import restrictions, bounded
    fair polling, worker-outcome synchronization, binary-safe PDF staging and
    the project-index concurrency conflict. The audit did not establish that
    processors were healthy; local tests are not live-flow evidence.
  - Validation: `python3 -m unittest tests.test_document_processors
    tests.test_po_automation tests.test_flow3_procurement_import
    tests.test_flow4_reporting` passed (119 tests). This is local structural
    and simulator evidence, not tenant acceptance.
  - Existing diagnostics already explain important failures. The 10/27 Health
    Check recorded 1,542 `PENDING` of 1,959 exported Processing Queue rows,
    54 `STALLED_BEFORE_TARGET_LISTS` findings, and Intake Log statuses of
    `NEEDS_PROCESSOR_BUILD` (1,502) / `NEEDS_MAPPING` (861). Its source-library
    chain table shows, for example, 600000 with 939 referenced files and 0
    reaching a target list. See the [Health Check report](./diagnostics/health/ERP-Health-20261027T154236Z-08584084911298665961041856549CU13/health-report.md).
    The 10/27 Flow Inventory records Dispatch Started at v1.2.0 but PDF
    Results Stopped at v1.0.6; see its
    [flow report](./diagnostics/health/ERP-Flows-20261027T191625Z-08584084783003071259142001155CU24/health-report.md).
  - The full 10/28 RECORDS inventory at 15:43 UTC is newer row evidence:
    Processing Queue 2,352 (1,863 `PENDING`, 282 `SUPERSEDED`, 186
    `REGISTERED`, 8 `WAITING_CONTENT`, 7 `WAITING_WORKER`, 5 `UNSUPPORTED`,
    1 `FAILED`); Intake Log 3,699 (1,794 `NEEDS_PROCESSOR_BUILD`, 962
    `NEEDS_MAPPING`); PDF Queue 580 (526 `Queued` / "Manifest published.
    Awaiting workstation", 50 `WorkerFailed` with the exact byte-count versus
    manifest mismatch, 4 `Rejected`). The later Site Contents screenshot
    shows 2,453 Processing Queue and 582 PDF Queue items; those are counts only.
    Source archive:
    [10/28 RECORDS inventory ZIP](./diagnostics/health/ERP-Inventory-20261028T154303Z-08584084047028355009518096721CU09.zip).
  - The same RECORDS inventory has 2 ERP Invoices, both `DOCUMENT_ONLY` /
    `UNVERIFIED` with invoice number, dates, currency and amounts empty; 206
    Document Register rows are also `DOCUMENT_ONLY` / `UNVERIFIED`. The later
    screenshot count of 3 invoices does not demonstrate extraction.
  - These findings establish that records are accumulating before business
    destinations, the PDF Results consumer was stopped in the available flow
    snapshot, and current PDF worker errors are already captured in the repo;
    no one needs to resend those worker messages or rerun the Health Check.
    They do not prove why the v1.2.0 Dispatch selection is not advancing the
    newer backlog, nor whether a later Results update was imported/enabled.
    The historical `selected: 0` run predates this observed backlog and cannot
    diagnose the current selector by itself.
  - Owner's 10/28 Site Contents screenshots show 2,453 Processing Queue items,
    2,519 Source Documents, 582 PDF Queue items, 654 PO Lines, 3 Invoices,
    5 Material Demand Lines, 0 PDF Reviews/Review Lines and 0 ERP Work Orders.
    These are list counts, not status distributions or proof of successful
    processing. They do show that "processors aren't the issue" is not a
    supported conclusion: the observed empty Dispatch run, open backlog and
    incomplete/unconfirmed deployment chain remain plausible causes. PDF
    evidence routing is not a PO Lines writer, and no Work Orders processor is
    implemented in the current package set.
  - Remaining evidence is limited to a Dispatch run after the backlog
    accumulated, plus confirmation whether the corrected v1.2.0 handoffs and
    queued PDF Results update were imported/enabled after the 10/27 Flow
    Inventory. No full Health Check rerun, queue export, or duplicate worker
    error capture is requested. No tenant action, package rebuild or deployment
    occurred.
- **October 28, 2026 - Intake error logging v1.2.1 prepared (local only).**
  - Built 13 Update-only intake watcher revisions and the
    `ERP_Intake_Error_Logging_v1.2.1.zip` bundle. Each preserves the existing
    flow identity and adds a schema preflight for the verified
    `ERP Intake Log.SourceError` field (display name `LastError`), then writes
    the failed orchestration error message, bounded to 1,000 characters, on
    future intake errors.
  - Added failure stop code
    `PAIRED INTAKE: INTAKE_LOG_DIAGNOSTIC_SCHEMA_INCOMPATIBLE`. No retry,
    schedule, connection, reconciliation, processor, or source-system behavior
    changed; the 16 existing error records are not backfilled.
  - Validation: focused package tests passed; all 13 ZIPs and the outer bundle
    passed structural, Update-mode, version, schema-field and checksum checks.
    The attempted paired-intake integration suite is blocked during Flow 1
    test setup by the known Linux/Windows Forms limit (ERR-0036); separate
    package and intake-preflight tests pass. No tenant import/run or live
    acceptance is claimed. Deploy only the 600000 Projects watcher first,
    preserve its export, verify normal operation, and await owner review before
    expanding to the other 12.
- **October 28, 2026 - RECORDS export triaged against open findings (offline).**
  - ERR-0002 is actionable: the 10/28 export shows the current 625003 project
    at ERP Projects item ID 2; four Requisitions and four Material Demand Lines
    still point to IDs 3/4. The owner must perform any data correction.
  - ERR-0003 is not a proven intake-code defect. Rows 785–787 contain project
    525007 and stored paths under its LanWin1 folder, while the 10/27 Health
    Check matched the source files by identity and found them under project
    root 525006. This suggests a source move after intake; timing and cause
    remain unverified. Do not repair those rows or change the producer without
    source history.
  - ERR-0009 is confirmed as a current logging gap: 16 Intake Log items have
    ERROR/retry states and empty `SourceError` values (display name `LastError`),
    including an item created 10/27.
    This does not establish that automatic retry is intended.
  - Site Inventory records include IDs and system timestamps, resolving the
    ID-matching blocker for these findings (ERR-0043).
  - Next useful change is a scoped, move-aware reconciliation and better error
    observability—not a broad rewrite. Full source history and full deployed
    flow definitions remain unavailable. Details recorded in [ERROR LOG.md](./ERROR%20LOG.md)
    and [CHAT HISTORY.txt](./CHAT%20HISTORY.txt).
- **October 28, 2026 - Schema baseline refreshed; duplicate evidence triaged (local only).**
  - Built a new schema baseline from the owner-run Site Inventory SCHEMA export:
    `tools/diag/registry/schema_baseline_20261028.json`.
  - Switched diagnostic defaults to the new baseline in
    `tools/diag/__main__.py` and `tools/diag/pipeline.py`; retained the
    20261020 baseline for historical tests/comparison.
  - Validation: `python3 -m unittest tests.test_diag_tools tests.test_diag_incidents tests.test_diag_pipeline`
    passed (42 tests).
  - Pipeline findings normalized after the baseline refresh: prior stale-baseline
    FAIL/WARN findings tied to ERR-0011/ERR-0027 no longer reproduce under the
    20261028 baseline.
  - Intake Contracts export copies were compared across
    `packages/exports/`, `diagnostics/pipeline/ERP output/` and
    `diagnostics/health/`: archives differ as ZIP containers but contain the
    same 57 files with identical payload bytes.
  - Duplicate-file scan completed for `samples/`, `diagnostics/`, and
    `packages/exports/`; no deletions were made pending owner approval.
- **October 28, 2026 - Repository root reorganized (local only).**
  - At the owner's request, loose root files were sorted into folders.
    Tracked files were moved with `git mv`.
  - `flows/`: the `*.definition.json` snapshots and the `LIve intake flow` /
    `Reconciliation flow` builders.
  - `schema/`: `ERP_Portal_Schema.json` and `ERP_Schema_Reference.md`.
  - `samples/erp-exports/`: the owner-dropped queue CSVs, the PO Tracker
    workbook and the October 16 report PDF.
  - `reference/company/` and `reference/data/` (new, git-ignored): company
    documents and business reference data.
  - The three Windows worker modules stay at the root (ERR-0044).
  - All builder, test, registry and doc paths were updated, and every
    relative Markdown link resolves.
  - Full suite: 417 tests, only the known ERR-0035/0036 issues.
  - Not committed.
- **October 28, 2026 - ERP Site Inventory v1.1.0 built (local only).**
  - Owner decision: update Site Inventory before running it, as the most
    functional and flexible version.
  - Built `ERP_Site_Inventory_v1.1.0.zip` and regenerated
    `powershell/ERP Site Inventory.ps1`.
  - Features: SCHEMA/PAGES/RECORDS modes, RECORDS lists chosen by name,
    input and oversize checks, and a record-request estimate that stops the
    run before any record is read when the budget can't cover it.
  - See the Site Inventory section.
  - The schema tools now reject RECORDS exports as baselines (`NO_SCHEMA`).
  - ERR-0042 corrected: a full v1.0.0 run is estimated at about 730–790 of
    996 requests, so "likely cannot complete" was overstated.
  - Local tests: 116 tests across Site Inventory, intake preflight, Health
    Check, Flow Inventory, Portal and the diagnostic engine. 1 failure, the
    known Portal installer drift (ERR-0035).
  - Not imported or run in the tenant.
- **October 28, 2026 - Release history added to the error log.** Reviewed
  every recorded package revision (README, chat history, checkpoints, git, 41
  release ZIPs) and added ERR-0015–0036 plus Prevention rules 12–28 to
  [ERROR LOG.md](./ERROR%20LOG.md). Notable: Parse JSON `pattern` import
  rejection recurred three times (ERR-0015); `ERP_Site_Facelift_Restore_v1.1.6.zip`
  is still in `packages/releases/` with an 804,843-character expression and
  cannot import (ERR-0016/0028); platform-limit checks are per-builder, not a
  release gate (ERR-0029). Full local suite: 405 tests, 1 failure (Portal
  installer not regenerated after a 10/26 shared-helper change, ERR-0035) and
  2 errors (Windows-only Flow 1 builder, ERR-0036). Pipeline audit's
  `SourceEditor*` FAILs come from the stale 10/20 baseline (ERR-0027). Analysis
  only; no code, package or tenant changes.
- **October 28, 2026 - Error log completed; pre-debug data list.** A full
  pass over chat history lines 880–4112 added ERR-0037–0041 (retained
  PortalRunLock duplicate, AADSTS650056 app consent, placeholder URL in
  instructions, README/flow failure-code mismatch, lost transcripts), ERR-0042
  (Site Inventory v1.0.0 likely to exceed its request budget now; corrected
  15:12 UTC as overstated, see the v1.1.0 entry above) and
  Prevention rules 29–31. Listed the owner-run exports still needed before
  debugging (see CHAT HISTORY 2026-10-28 14:56 UTC). No code or tenant changes.
- **October 28, 2026 - Error log started.** New [ERROR LOG.md](./ERROR%20LOG.md)
  records failed package revisions and diagnostic defects, with a template and
  Prevention rules to read before any build. Seeded with 14 entries from the
  October 27 Health Check and Flow Inventory exports. Correction: three of the
  six reported DEFECTs (`FIELD_WRITTEN_NOT_IN_LIVE_SCHEMA` for `ProjectId` /
  `RequisitionId`) are analyzer false positives — those are the REST write
  names of live Lookup columns `Project`/`Requisition` (ERR-0001). The other
  three DEFECTs stand. No tenant actions or code changes.
- **October 28, 2026 - Owner resumed work.** Owner lifted the prior work pause.
  Earlier pause statements are historical. Repository work may resume under
  existing source-protection and change-control rules; formal scope approval
  remains unverified. No authorization for assistant tenant actions or commits
  is implied.
- **October 27, 2026 - Combined diagnostic PDF.** Saved
  `diagnostics/pipeline/Diagnostic results/ERP_Diagnostic_Results_2026-10-27.pdf`
  at the owner's request: summary, evidence limitations, and full Health Check
  and Flow Inventory results. Verified all source report paragraphs/table
  cells are present in extracted PDF text and no text blocks exceed page
  bounds; 35 pages. Findings remain unconfirmed pending investigation.
- **October 27, 2026 - First tenant Health Check evidence received.** Owner
  reports a roughly two-hour run; the completed export was analyzed offline.
  Analyzer processed 55 lists and 588,047 source rows: `COMPLETE_WITH_ERRORS`,
  eight collection errors, six DEFECT findings, 133 WARN and seven INFO.
  Request-budget exhaustion left some resources unread. Findings require
  confirmation against collected evidence and deployed flows before fixes;
  this is not whole-site acceptance. Output is under
  `diagnostics/health/ERP-Health-20261027T154236Z-08584084911298665961041856549CU13/`.
  Flow Inventory export subsequently received: 29 owned flows, no full
  definitions, two HTTP 403 admin collection errors. PDF Results is reported
  Stopped; state alone does not establish a processing root cause. Combined
  report includes flow inventory and 97 chain links. Full combined CLI runs
  were terminated locally; linking completed using the saved health summary
  and independently analyzed inventory, without rereading the large ZIP.
  Earlier Health Check "not yet run" notes are historical. No backend fixes or
  assistant tenant actions. NEMS scope work remains paused pending Paul's
  feedback.
- **October 27, 2026 - NEMS executive-review revision.** Updated the current
  [Draft 1.0](./deliverables/NEMS_Scope_Document_v1.0.pdf) and
  [tracker](./deliverables/README.md) following the audit. Owner confirmed B is
  working for single-person use, not live multi-person operation. Hub integration
  remains unresolved; D16 assesses feasibility and ownership, not implementation.
  Corrected capability/status claims, data-store boundaries, exception expiry
  and approval wording; added pilot acceptance criteria and an executive
  decision summary. Conservative effort totals retained; review allowance is
  not a Policy waiting period. Formal wording, same aesthetic, 16 pages, no
  revision history. PDF content, bounds, counts, links and renders checked.
  Owner review next; no tenant actions or commits.
- **October 27, 2026 - Page-faithful Word mirror.** Paul requested the scope in
  native DOCX. The primary Word file now contains 16 full-page, page-anchored
  images rendered from the approved PDF at 300 DPI, preventing Word reflow.
  Every embedded page render was verified byte-identical to its corresponding
  PDF render. Use the separate
  [editable Word copy](./deliverables/NEMS_Scope_Document_v1.0_Editable.docx)
  for text edits; its heading navigation and logo fit were corrected. The
  image-based mirror is for exact presentation/printing, not text editing.
  Microsoft Word Print-to-PDF could not be run in this Linux environment;
  final driver output remains untested. No tenant actions or commits.
- **October 27, 2026 - NEMS scope naming correction.** Owner confirmed Bridget
  Murphy's name for the initiative: **NEMS (Nessco Enterprise Management
  System)**, superseding NIMS in earlier records. Current
  [scope Draft 1.0](./deliverables/NEMS_Scope_Document_v1.0.pdf) and
  [deliverables tracker](./deliverables/README.md) updated, including document
  ID NEMS-GOV-001. All 16 pages verified against the prior PDF: only naming
  changed; scope and proposed timelines unchanged. No revision history added.
  Current priority is scope review, then governance deliverables; new feature
  development is paused pending agreed scope. No tenant actions or commits.
- **October 27, 2026 - NEMS Draft 1.0 audit (no scope edits).** Compared all
  scope pages with the source secure-development policy and reviewed framework
  claims against builders, worker, packaging and tests. Material corrections:
  exception expiry versus deliverable deadlines; environment/approval wording;
  Reconciliation capability and processor acceptance; source-read-only versus
  ERP probe/export and OneDrive/local writes; explicit PDF-to-PO Lines gap;
  dated test evidence and the assumed twelve-week pilot floor. Fifteen focused
  local tests passed in the framework check; 438 tests discovered, full suite
  not run. Workstream B implementation was unavailable for independent review.
  Assessment: useful discussion draft, not yet signature-ready. Full findings
  returned in chat; no tenant actions or commits.
- **October 26, 2026 - Procurement data-quality diagnostics (Release 1c).**
  Owner reviewed Operations Reports W42/W44 and asked whether the diagnostics can
  gather what is needed to fix them; the owner chose to extend the flow to copy
  trackers. Health Check v1.1.0 (tracker content copy, GET only on source),
  `tools/diag/procurement.py`, `tests/test_diag_procurement.py`. Local only;
  not imported or run.
- **October 26, 2026 - ERP Flow Inventory + fidelity built (Release 1b).** Owner
  request: a flow that extracts what the assistant needs to see how the site and
  flows actually operate. Added `tools/build_flow_inventory_flow.py`,
  `powershell/ERP Flow Inventory.ps1`, `tools/diag/flows.py`, the fidelity
  check in `tools/diag/health.py`, multi-export `python -m tools.diag health`,
  and `tests/test_flow_inventory.py`. HEALTH and FLOW-INVENTORY are added to the
  component registry. 59 diagnostic tests pass. Local only; not imported or run.
- **October 26, 2026 - ERP Health Check flow built (Release 1a).** Owner
  request: an in-tenant diagnostic of the SharePoint site and flows with the
  most information possible; ERP data declared expendable. Added
  `tools/build_health_check_flow.py`, `powershell/ERP Health Check.ps1`,
  `tools/diag/health.py` (`python -m tools.diag health`),
  `tests/test_health_check.py` and `tests/test_diag_health.py`. Local tests
  only; not imported or run in the tenant.
- **October 26, 2026 - Diagnostic Engine sees the whole chain.** Owner
  requirement: the engine must not be limited to the failed run. Added
  `tools/diag/pipeline.py` (system map: lists, fields and value expressions,
  routes, hand-offs, static findings), `tools/diag/ingest.py` (list rows,
  deployed exports, inventories, any other file) and analyzer
  `pipelineContext` / `recordFindings`; `docs/ERP_Pipeline_Map.md` snapshot;
  manual capture now asks for the item's rows in every list along the chain.
  Findings: `SourceEditor*` fields need paired Setup v1.1.0 before intake
  v1.2.0; nine lists missing from the October 20 baseline; Site Pages
  `Description` read-only. 40 diagnostic tests pass. No tenant changes.
- **October 26, 2026 - ERP Diagnostic Engine Release 0 built.** Addendum A,
  the Phase 1–25 design and its Decisions were recorded; then the offline
  `tools/diag/` package was built (analyzer, manifests, flow diff, schema
  baseline/audit, error-code registry, sanitizer, JSON schemas) with the four
  seed incidents as sanitized `RECONSTRUCTED` fixtures. 29 diagnostic tests
  pass locally; all 43 local release/export manifests validate. Finding: Site
  Pages `Description` is read-only in the October 20 inventory but written by
  Portal Deploy, facelift v1.1.7 and Restore r2/v1.1.7 [tenant behavior
  unverified]. No tenant changes.
- **October 23, 2026 - ERP Diagnostic Engine requirements recorded.** The
  owner's AI-first diagnostic/observability requirements were added under
  `docs/` and summarized in "ERP Diagnostic Engine (planned)". Next deliverable:
  the Phase 1–25 engineering design. Nothing built or deployed.
- **October 23, 2026 - v1.1.7 Preflight-only stop and ownership fix.** The
  first v1.1.7 Preflight-only run stopped safely at ERP-Overview
  (`Workspace_Ownership_Unverified`, no writes): the page had been
  editor-saved before the backup, and SharePoint replaced its Description
  marker. Rebuilt v1.1.7 Facelift and Restore add the
  `editor-resaved-legacy-canvas` ownership path; real-backup checks pass for
  all 26 pages and reject human edits. r1/r2 bytes unchanged. Restored the
  October 22 Quick-action launchpad record to this README after it had been
  removed during the mockup rework.
- **October 23, 2026 - v1.1.3-r2 Restore succeeded.** Recovery from the
  October 20 partial v1.1.2 apply is complete (`RESTORED_WITH_WARNINGS`: only
  Overview's optional Description was not retained). v1.1.7 cross-flow audit
  made URL checks case-insensitive and the logo check a warning; the r2
  builder is frozen to its live bytes.
- **October 21, 2026 - paired intake v1.1.0 prepared.** Added the saved-export
  patch builder, 13 library-specific live packages, manual-first selected-library
  reconciliation, ERP-only schema setup and a checksummed root delivery bundle.
  Both paths retain project suffixes/namespace identities, record observed editor
  provenance on new event claims and register missing unverified invoice
  documents before replay skips. Canonical Reconciliation R16 removes automatic
  lock expiry/takeover; whole-page ETag ownership/cursor rules remain. Built
  locally: 76 focused tests pass, all 15 inner ZIPs/checksums validate, and the
  actual saved 600000 trigger/deployed identity are preserved exactly. Not
  imported or tenant-accepted. Remaining PR-line and PDF-to-PO
  processors remain explicit acceptance gaps.

### Current status (reviewed October 21, 2026)

| Flow | Release | Live status |
|---|---|---|
| Flow 1 - ERP Live Intake | Imported v1.1.1; queued v1.2.0 prepared | All 13 imports confirmed and successful 600000 hotfix run shown. New processor handoffs are not yet deployed/tenant-accepted. |
| Flow 2 - ERP Reconciliation | Imported v1.1.1 / canonical R16; queued v1.2.0 prepared | Manual-first 13-library selector, non-expiring ownership. Keep recurrence off; actual current page/destination acceptance remains separate. |
| ERP document processors | v1.2.0 prepared | Sample-grounded PR/invoice processing, queued tracker import and PO evidence feedback; no tenant deployment yet. PDF-to-PO Lines remains incomplete. |
| Flow 3 - ERP Procurement Import | Existing configured tracker branch + PDF merge v1.0.6 current build | Tracker import live. October 20 export confirms 51 corrupted PDF snapshots despite successful cloud scans. Binary-safe upload fix tested locally; deployment and existing-job recovery pending. Standalone v1.3.0 inventory is not confirmed deployed. |
| ERP PDF Results / workstation worker | v1.2.0 Results/worker-only update prepared | Historical hourly Results and scheduled worker runs confirmed, but no live end-to-end acceptance. New release adds fair result polling and sampled PR/invoice processing; original upload corruption still needs scoped recovery. |
| Flow 4 - ERP Reporting | v1.2.0 | Live run confirmed. Manual only, no email, weekly folder library. |
| ERP Portal | v1.0.2 Deploy / Refresh / Maintenance | Deploy success recorded October 20. Refresh and visual/access acceptance unconfirmed; no approved recurrence. |
| ERP Site Facelift / Restore | v1.1.3 connector packages; rebuilt Restore | v1.1.2 partially applied; recovery/redeployment success and actual homepage state unconfirmed. Preserve backup/lock evidence and use the dedicated Restore path. |

### Entries

- **October 22, 2026 - Live Intake project-index save conflicts.** Screenshots
  show two v1.2.0 watcher runs failing with SharePoint HTTP 400 `Save Conflict`
  at `Update_ERP_Project_Index`; both target an existing ERP Projects item.
  The processor handoff builder now removes patches from both existing-project
  resolution paths while preserving create and post-create identity validation.
  The 13 intake packages were regenerated from the retained exports and the
  configured procurement export; focused handoff tests pass. Tenant import and
  live acceptance remain pending. Existing project URL/sync metadata is no
  longer refreshed by per-file intake.

- **October 21, 2026 - Parallel-pilot README reconciliation.** Reaffirmed the
  existing absolute read-only source rule; it was not a new requirement.
  Consolidated the approved 13-library scope and end-to-end PR/demand, PO and
  invoice outcomes, recorded supplied library GUIDs and the schema reference,
  and separated saved live trigger settings from builder defaults. Corrected
  the Next list to prioritize ingestion over presentation, labelled initial
  portal deployment as historical and documented the Dubai PDF-filter gap.
  Destination test-data reset is possible later, not authorized now. This is
  documentation reconciliation only; no ingestion patch, source modification,
  flow deployment, reset or production cutover occurred.

- **October 21, 2026 - History/README reconciliation.** Reviewed the full
  README, available checkpoint summaries and retrieved recent main-chat turns.
  Preserved later facelift observations already recorded here; that separate
  session's transcript was unavailable, so no new live outcome was inferred.
  Corrected stale setup/Next instructions, distinguished original portal from
  facelift recovery, recorded the Refresh cadence recommendation as unconfigured,
  and corrected R15/worker evidence and historical package/branding references.
  The attached Portal builder matches the workspace v1.0.2 builder byte-for-byte.
  Documentation only; no flows executed, tenant changes or scheduling changes.

- **October 20, 2026 - Portal deployment and facelift recovery sequence.**
  Initial Refresh stopped before lock acquisition because Deploy had not
  created Portal Control. The first Deploy then failed on the chart formatter's
  raw less-than comparison (SharePoint XML error beneath connector 502).
  v1.0.2 retained the equivalent comparison fix, added the original PNG logo
  reference and passed 20 local portal tests. Subsequent Deploy success is
  recorded above. The separate facelift moved to the authorized SharePoint
  connector rather than requiring new PnP consent. Its v1.1.2 apply published
  two pages before failing exact URL readback; v1.1.3 encodes library URL spaces.
  Restore v1.1.3 was rebuilt to replace unsupported Parse JSON pattern checks
  with explicit validation. Completed recovery and final tenant acceptance
  remain unconfirmed; do not treat the partial apply as an automatic rollback.

- **October 20, 2026 - Inventory-based Houston ERP portal v1.0.2.** Verified
  the completed live inventory and prepared three coordinated portal flows:
  Deploy, Refresh and Maintenance. Added native workspace pages, named views,
  16 future destination schemas, five portal support lists, JSON-formatted
  metric/readiness cards, currency-separated commitments and record-distribution
  bars. Existing dependencies are checked against the actual exported list
  IDs/field types; original operational records/default views/homepage remain
  unchanged. Sensitive future destinations are restricted at creation.
  Housekeeping is approval/retention-guarded and limited to retired portal
  metrics, never existing jobs/reports/operational data. Shared durable locking
  prevents overlapping portal flows. Desktop/mobile preview rendered locally.
  This initial build milestone was followed by the deployment/recovery sequence
  above; final rendering, permissions and live Refresh acceptance remain unconfirmed.

- **October 20, 2026 - Binary snapshot corruption v1.0.6.** Examined all 51
  PDF/manifest pairs in the user's cloud export: every staged PDF has an
  incorrect byte count and binary-to-text corruption. The scheduled worker is
  running and correctly rejects these files. Replaced string-body HTTP PDF
  uploads with binary SharePoint CreateFile/UpdateFile operations and added a
  stored-length check before manifest publication. The simulator now reproduces
  the old UTF-8 corruption instead of silently decoding it correctly.
  **82 PO-related tests and 2 source-protection tests passed.** Existing jobs
  still require controlled recovery; no queue resets, source writes, worker
  guard bypass or automatic PO Lines writer were introduced.

- **October 19, 2026 - Flow review and first hardening build.** Baseline: all
  75 tests passed, but review identified navigation, classification, lock-expiry,
  procurement idempotency/summary/paging and report-publication gaps. Started
  with Live Intake v1.0.8: file-GUID resolution instead of properties-page links,
  bulk ordered classification, distinct evidence categories and conservative PR
  identity. Added generated-flow behavioral, package, platform-limit and source
  protection tests. All 94 offline tests passed at that stage; backlog repair
  remains pending. Other flows were not changed by that initial release.
  The master parts catalog was received
  but has not been validated; it is an unverified reference, not an ERP authority.
  Live Intake v1.0.8 was then imported and passed a live run; its new link
  opened the actual source file.
- **October 19, 2026 - Flow 2 R15 (v0.3.2).** Brought Reconciliation in line
  with Live Intake v1.0.8: the same 34 ordered categories, file-GUID links with a
  read-only lookup instead of the properties page, and the same conservative PR
  numbers. Reasons are looked up by category so expressions stay under the
  8,192-character limit. Shared test cases keep both flows aligned. All 97
  offline tests passed. Kept off; lock overlap hardening is still pending.

- **October 19, 2026 - Tiber PDF reader and manual Windows bridge.** Verified
  the local dependencies and native total recovery using intact same-cell
  PDF words, retained raw evidence and unresolved arithmetic findings, added
  Tiber total labels and quotation routing. The user confirmed three documents,
  43 native line candidates and JSON/HTML upload to SharePoint. This did not
  approve financial lines or prove scanned-table extraction.
- **October 19, 2026 - Connected PDF automation v1.0.0.** Built the self-contained
  Windows installer, 15-minute scheduled worker, merged procurement PDF staging
  and hourly Results importer. The intended scope was numbered project
  libraries, not only 600000/526000; the implemented naming filter does not
  include the subsequently supplied `900000 Projects Dubai` root.
  Preserved the supplied live tracker's configuration,
  connections and identity; moved its daily schedule behind an hourly gate.
  Windows task registration succeeded. Live exports proved the broader
  standalone v1.3.0 document inventory was not deployed.
- **October 19, 2026 - Live tracker replay.** The user supplied a successful
  625003 run log: 654 lines, 109 POs, zero errors, 292 warnings, 106/106
  reconciled blocks and no created/updated/deactivated rows. The parser
  reported committedTotal 2,650,546.27 and unmatched footer total 15,159.59;
  those are tracker/parser values, not verified paid cost or financial truth.
- **October 19, 2026 - PDF cloud compatibility fixes v1.0.1-v1.0.3.**
  Corrected the live `_x0053_ha256` internal field name, added useful schema
  diagnostics, moved unsupported Parse JSON `pattern` validation into workflow
  actions, and replaced unavailable `File_x0020_Size` with expanded
  `File/Length`. The user confirmed both v1.0.3 packages imported.
- **October 19, 2026 - Timestamp guards v1.0.4-v1.0.5.** Live evidence exposed
  file/item timestamp differences and then a three-hour discrepancy between
  item endpoints. v1.0.4 did not resolve the latter. v1.0.5 uses the same
  list-items collection for discovery and both metadata checks; no offset is
  guessed. 79 PO-related plus 2 source-protection tests passed locally.
  A successful procurement run was subsequently confirmed, as recorded below;
  the scheduled queue-to-review round trip remains unconfirmed.
  Updated the installer/docs, removed superseded generated PDF
  ZIPs and recorded the end-of-day handoff. No commits were made for this PDF work.
- **October 19, 2026 - Approved next PO Lines policy.** The user chose automatic
  reconciliation of validated, unambiguous PDF evidence, preserving tracker
  receiving/status fields and holding warnings/conflicts. Implementation,
  shared business identity/revision rules and tracker-writer coordination are
  still pending; current PDF flows write review evidence only.
- **October 19, 2026 - Procurement run succeeded (approximately 20:26 UTC).**
  After the v1.0.5 handoff, the user confirmed procurement worked. The screenshot
  shows overall success, PDF library scanning and rotation completed. This
  supersedes the earlier pending procurement-run status, but does not show
  per-job staging counts or prove workstation extraction/Results import.
  Updated the VP progress report to reflect this milestone.

- **October 13-15, 2026 - Flow 2 reconciliation.** Built discovery parity with
  Live Intake, then bounded write pilots (R10 25 records, R11 100, R12
  1,000 cap). R13 added a resumable ID-bookmark backfill of SI Projects
  history into the four ERP lists; it ran live and was set to hourly.
- **October 15, 2026 - Procurement data.** Built the read-only PO Tracker
  Office Script importer (schema `PO-TRACKER-IMPORT-2`) with a workbook test
  harness, then Flow 3 **ERP Procurement Import** and its `powershell/ERP Procurement.ps1`
  builder. The standalone repository build through v1.3.0 implements project
  discovery, tracker-line imports and PO/invoice/RFQ metadata inventory.
  October 19 live exports subsequently confirmed only the older configured
  tracker baseline was deployed; the broader inventory must not be labelled
  live. Source project files remain read-only.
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
  and checks a 180-minute deadline before each file. That does not stop an
  in-flight action or guarantee overlap safety. Kept off for lock hardening
  and to preserve the shared allowance.

### Next

1. Preserve the corrected v1.2.0 packages/checksum index and finish the rollout
   checklist: confirm each intake/Reconciliation update, queued procurement and
   PDF Results update, existing connections and worker-only update. Processors
   Setup already succeeded; corrected Dispatch already succeeded with
   `selected: 0`. Do not recreate either flow or rerun Setup for an empty queue.
   Specifically confirm the queued Procurement v1.2.0 and PDF Results v1.2.0
   imports and the local worker update: these are supplied, but their deployment
   and real-document acceptance are not yet confirmed. The worker is not a flow.
2. Verify a real intake/Reconciliation request reaches ERP Processing Queue,
   then test supported PR/invoice processing and the queued tracker consumer
   using the current deployment order. Verify actual destination records,
   quantities, arithmetic, source provenance, duplicate handling and preserved
   human states, plus visible pending/review/unsupported/failure outcomes.
3. Deploy the binary-safe procurement correction and perform controlled recovery
   of the 51 corrupted legacy staged PDFs and any worker-failure results. A
   successful scan did not prove valid staged bytes. Validate the full staging ->
   workstation -> Results review import and measure request use. Include Dubai
   explicitly in PDF source coverage; do not replace the configured live tracker
   branch with the standalone repository builder.
4. Implement the approved validated-auto PDF-to-PO Lines policy with shared
   business identity/revisions, conflict handling and coordinated tracker
   upsert/deactivation. Preserve receiving/status data; prevent duplicate
   commitments. Together with the PR/invoice paths, this is required for
   end-to-end pilot acceptance, not optional future indexing work.
5. Build the bounded ERP data-reconciliation capability described above:
   source/version comparison, stale/missing/conflicting/orphan-candidate
   reporting, safe scoped requeue and auditable repairs. Preserve human edits,
   approvals and receiving data; hold conflicts, never bulk-delete/reset.
   Use it with controlled historical backfill and ERP link/category repair.
   Existing source-discovery Reconciliation alone is not a stale-data cleanup.
   Compare pilot records with source evidence for coverage, accuracy, processing
   time and exceptions; continue vendor/unit/currency cleanup.
6. Tenant-validate the prepared R16/paired ownership fix and shared request use
   before considering a reconciliation schedule. The manual-first selector
   does not implement the remaining business processors or automatically revisit
   changed older IDs. Do not re-enable the historical R14/R15 expiry policy.
7. Align Portal Deploy/Refresh readiness metadata and dashboard summaries with
   the intake/processors. Replace stale claims that PR line ingestion is
   unimplemented with accurate implemented-versus-live-accepted wording; expose
   ERP Processing Queue and content-processing outcomes alongside PDF health.
   Preserve existing portal records/configuration; do not rerun Deploy merely
   to update labels. Verify counts, freshness, review/failure states and access
   using accepted destination data before enabling any Refresh recurrence.
   *(2026-11-02: the stale texts are listed in `packages/checklist.md` item 9,
   with options A–C. At 16:42 UTC the owner selected A: wait for Dispatch
   v1.2.2 acceptance, then build Portal v1.0.3 once. PR line ingestion is
   built in Processors v1.2.x but not live-accepted.)*
8. Extend Reporting to cover processor queue outcomes, invoice extraction and
   ingestion coverage. Existing PO/Requisition/Material Demand readers remain
   useful, but do not establish coverage of these new paths. Keep document-only,
   extracted, held and failed outcomes distinct; do not present extracted invoice
   amounts as approved/paid or combine currencies. Validate against known live
   records and preserve weekly publication/recovery behavior.
9. After ingestion work, resolve the recorded partial facelift before another
   presentation deployment: inspect run/homepage state, retain backup/journals
   and use v1.1.3-r2 Restore after confirming inactivity. Do not blindly
   clear its lock, import duplicates or rerun Portal Deploy as recovery.
   After recovery, any presentation work still requires the approved mockup,
   package/preview parity and an explicitly reviewed v1.1.7 package; no tenant
   apply is authorized by this local build. Keep Refresh and Maintenance manual.
   **October 23: recovery done (r2 succeeded).** Remaining: rerun v1.1.7
   Preflight only with the rebuilt ownership-fix ZIPs, then owner approval
   before any apply.
   **November 2 shipping review supersedes that next step:** hold v1.1.7
   apply for the four wrong companion bindings (ERR-0052). Authorize a
   corrected v1.1.8 and compatible Restore, then repeat package-derived
   preview/binding/rollback checks and fresh Preflight before owner approval.
   Description policy, verified ERP-hosted hero image and owner-managed theme
   selection are separate prerequisites; mockup defects are ERR-0053/0054.
   **November 2 18:07 update supersedes the build-authorization step:** v1.1.8
   Facelift/Restore and the versioned review bundle are built and locally
   verified. Owner selected Description B and the existing public hero for
   testing; base UI first, owner styling later. Review the native preview, then
   import matching existing flows and run v1.1.8 Preflight only. No Apply
   without separate approval. ERP-hosted hero and real visual/access acceptance
   remain go-live requirements; r2 remains the last owner-reported loaded Restore.
   **November 3 update supersedes that next step:** the v1.1.8 Preflight
   passed and its Apply stopped part-way on Overview (ERR-0056), so the site is
   partly changed and locked. v1.1.9 Facelift/Restore are built and locally
   verified. Next: send the failure evidence, then run Restore v1.1.9 with the
   v1.1.8 backup folder, then v1.1.9 Preflight and Apply. Never rerun v1.1.8
   or clear its lock. The ERP-hosted hero and visual/access acceptance remain
   go-live requirements.
   **November 3 15:05 update supersedes that next step:** v1.1.10 replaces
   v1.1.9 (archived, never imported); it also covers every apostrophe
   spelling (ERR-0056 open risk). Next: run Restore v1.1.10 with the v1.1.8
   backup folder; after RESTORED, v1.1.10 Preflight, then Apply, provided no
   page other than Overview and the four privacy pages stopped on November 2.
   Never rerun v1.1.8 or v1.1.9 or clear the lock. The ERP-hosted hero and
   visual/access acceptance remain go-live requirements.
10. Define/build the requested seven-area sorters: Procurement,
   Requisitions/Material Demand, Engineering, Commercial, Document Control,
   Logistics and Project Management. Dedicated lists were requested, with
   manual acceptance first and a proposed 01:00 nightly schedule afterward;
   rules/schemas and shared action use still need validation.
11. Harden weekly report publication/recovery and complete replacement/failure
   acceptance. Add sorted/new data only when its schemas and meaning are verified.
12. Add further corroborating PO/receipt sources; do not make the tracker a
    mandatory or sole authority. Keep calendars, production Gantt, P&L,
    employee/expense data and regional tickets gated on their respective
    sources, permissions and rules.
13. Produce the ERP Diagnostic Engine engineering design (Phases 1–25 in
    [docs/ERP_Diagnostic_Engine_Requirements.md](./docs/ERP_Diagnostic_Engine_Requirements.md))
    for owner review before building any diagnostic flow.
    **October 26: design done and Release 0 (offline) built.** Next: Release 1
    (HOU ERP diagnostic lists and Flow 1 instrumentation) after owner approval.
