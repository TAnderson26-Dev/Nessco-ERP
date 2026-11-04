# Nessco ERP schema reference

Updated October 21, 2026. This replaces the older pasted "Flow Schema" as the
working reference; it does not modify any SharePoint list, column or flow.

## Evidence and freshness

Paired v1.1.1 changes only project-parser substring boundaries, not schema.
October 21 user evidence confirms Setup v1.1.0 succeeded, all 13 v1.1.1
watchers/manual Reconciliation were imported and the 600000 hotfix ran
successfully. Original intake Setup need not be repeated. All-library business
acceptance remains pending; the original metadata readback predates added fields.
Processor v1.2.0 below is a prepared extension, not live schema readback.

| Section | Evidence | Limit |
| --- | --- | --- |
| Existing ERP lists/libraries | October 20 completed ERP inventory; October 21 contract check for eight intake destinations | Only the eight checked destinations have newer metadata readback |
| Portal destinations/support lists | [Portal schema v1.0.2](./ERP_Portal_Schema.json); October 21 invoice readback | Invoices matches field types; other new portal lists still need fresh GUID/readback verification |
| Source libraries | October 21 completed intake contract check, 16:17 UTC | All 13 GUID/root mappings and field metadata read; one bounded item sample per library, not exhaustive document access |
| Presentation | Facelift/restore v1.1.3 builders and recorded partial v1.1.2 run | Final restore/reapply and homepage state not confirmed |

Do not infer that a list is populated, an importer is deployed or a schema is
live-verified just because it appears here. A fresh ERP inventory after the last
successful deployment is needed to certify current GUIDs, choices, lookup
targets, indexes, uniqueness, required flags, views and page state.

This reference lists application fields plus shared system fields, not every
hidden SharePoint implementation field. Existing types below are inventory
`TypeAsString` values. Preserve exact internal spelling and case.

## Sites and write boundaries

| Purpose | Canonical site |
| --- | --- |
| ERP destination; permitted automation writes | https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP |
| Project source; read-only | https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects |
| Engineering reference source; no new ingestion implied | https://nesscogroup.sharepoint.com/sites/SystemsIntegration |
| Bids reference source; no new ingestion implied | https://nesscogroup.sharepoint.com/sites/SIABids |
| Intranet reference; no ingestion implied | https://nesscogroup.sharepoint.com/sites/NesscoIntranet |

The older procurement link is a folder inside 600000 Projects, not another
source library. Tracking/session parameters from the old links are unnecessary.
Do not write to source sites, alter their metadata or substitute HOU OPS for
Houston Operations ERP.

## Source libraries: all 13 approved project stores

The canonical root/GUID mapping is maintained in the
[README source-library table](../README.md#october-21-ingestion-priority-and-approved-expansion).
It includes 518000 through 526000 Projects, 600000 Projects, 700000 Projects,
800000 Projects and `900000 Projects Dubai` (display title
`900000 Projects (Dubai)`).

These libraries do not have identical custom columns. Screenshots show Added
and Supplier Name in 523000, Sign-off status in 525000/526000, and Status,
Change Order #, Image Tags, Recorded in Actual Labor Log and Notes in 600000.
Those are display labels, not verified internal names for new bindings.

Full field metadata was collected read-only using each library GUID on October 21.
Editor Id/Title/EMail is present in all 11 nonempty samples; 518000 and Dubai
returned empty samples. Ten samples are folders; only 520000 sampled a file.
This verifies observed identity shape, not every document or historical actor.
Preserve full
project tokens such as `525004A`, `525004B`, `524000X` and `719001B`. A library
root is not an individual project number. Additional libraries need namespaced
record identities; retain existing 600000 identity/replay compatibility.

## Existing ERP list identities

All IDs in this table are from the October 20 inventory, not invented from
titles. For any row, a settings link can be formed as:
`<ERP site>/_layouts/15/ListEdit.aspx?List={<GUID>}`.
For a field use `FldEdit.aspx?List={<GUID>}&Field=<internal name>` (URL-encode
the values). Do not assume display titles and URL paths are identical.

| List/library | GUID |
| --- | --- |
| ERP Projects | `6f191c2a-5eef-43cd-af0f-c099bfae468f` |
| ERP Requisitions | `40736b0b-e410-4578-af1e-a17c9606b196` |
| ERP Material Demand Lines | `eb4a57d3-28d2-488c-afe1-e7e56396577b` |
| ERP Source Documents | `bdaa726f-bbe9-4f38-afba-3adfbc8968de` |
| ERP Intake Log | `1022edbb-b8e1-4b08-86f2-e974f97bed3c` |
| ERP Reconciliation Control | `b40b4794-cbd8-40b1-a31c-88deb463418a` |
| ERP PO Lines | `ee7b211a-dfc8-425f-8279-37a442d7625d` |
| ERP Import Exceptions | `753c52cb-00bd-43f6-9a41-4020d9349278` |
| ERP Import Runs | `8e6f9e52-9953-4090-9170-9187308139f7` |
| ERP PDF Control | `de3ef161-7b0e-4799-ab0a-b1515eca0de7` |
| ERP PDF Queue | `1329447c-e4a5-4404-9b36-49b846b953a0` |
| ERP PDF Reviews | `f4307127-bb96-4bd4-ab8d-267745c27f82` |
| ERP PDF Review Lines | `361cc9e7-4881-4000-bfe3-1d4aaadef414` |
| ERP Reports (library) | `eb29f677-213e-4c25-9b53-9f7c1ff05fb8` |
| ERP Staging (library) | `52f9eed6-04dc-46ab-955a-81ed4e07df06` |

### Shared system fields and identity

Existing lists have `Title: Text`, `Created/Modified: DateTime` and
`Author/Editor: User`. `Author` is Created By; `Editor` is Modified By.
Ordinary list attachment/content-type infrastructure is omitted below.

Inventory Title flags:

- Required, unique and indexed: Source Documents, Intake Log, PDF Control,
  PDF Queue, PDF Reviews and PDF Review Lines.
- Unique/indexed, not required: Requisitions and Reconciliation Control.
- Required, not unique/indexed: PO Lines, Import Exceptions and Import Runs.
- Not required/unique/indexed: Projects and Material Demand Lines.
- Projects instead uses `ProjectNumber` as required, unique and indexed.

Do not "correct" existing internal-name typos. The older pasted reference had
ambiguous/duplicate labels; the inventory confirms both `SourceProjectURL`
and `SourceProjectURL0` exist on Source Documents. Do not merge them.

### ERP Projects

- Text: `Title`, `ProjectNumber`, `SourceSystem`.
- URL: `SourceProjectURL`.
- DateTime: `LastSourceSync`.
- MultiChoice `ProjectStatus`: Active; On-Hold; Complete; Cancelled.
- MultiChoice `IntegrationStatus`: Not synced; Synced; Needs review; Error.

### ERP Requisitions

- Text: `Title`, `RequisitionDescription`, `SupplierNo_x002e_1`,
  `SupplierNo_x002e_2`, `Requester`, `Approver`, `Sourcesystem`.
- Lookup: `Project`.
- URL: `SourceDocumentURL`.
- DateTime: `RequestedDevlieryDate`, `LastSourceSync`.
- MultiChoice `IntegrationStatus`: Not synced; Synced; Needs Review; Error.

`RequestedDevlieryDate` and `Sourcesystem` are intentional exact internal names.

### ERP Material Demand Lines

- Text: `Title`, `SourceItemnumber`, `OUM`, `System`, `Manufacturer`, `Model`,
  `VendorPartNumber`, `SourceSystem`.
- Lookup: `Project`, `Requisition`.
- Number: `QtyRequested`.
- Note: `ItemDescription`, `Notes`.
- URL: `SourceDocumentURL`.
- DateTime: `LastSourceSync`.
- Choice `MaterialStatus`: Requested; Approved; Ordered; Partially ordered;
  Cancelled; Closed.
- Choice `IntegrationStatus`: Not Synced; Synced; Needs Review; Error.

`OUM` is the existing internal name, not `UoM`. Verify lookup targets from
metadata before creating relational records.

### ERP Source Documents

- Text: `Title` (source record key), `SourceEventKey`, `ProjectNumber`,
  `DocumentFamily`, `FunctionArea`, `SourceItemID`, `SourceVersion`,
  `AttentionStatus`, `ReviewState`, `SourceSystem`, `IngestionMode`.
- Note: `ClassificationReason`, `SourcePath`.
- URL: `SourceDocumentURL`, `SourceProjectURL`, `SourceProjectURL0`.
- DateTime: `SourceModified`, `LastSourceSync`.

### ERP Intake Log

Source-user attribution was provisioned by the user-confirmed intake Setup and
included in the imported v1.1.1 packages; all-library field-value acceptance is
not yet certified. The intended provenance
is the observed source Editor (Modified By), separate from the flow's connection
account and ERP audit fields. A reconciliation read captures the editor of the
observed source state, not a proven historical event actor. Verify source
Editor identity shape and destination fields with the manual
[intake contract check](../README.md#paired-intake-patch-prerequisite-manual-contract-check)
before adding typed attribution fields or writing values. Do not alter ERP
Author/Editor to impersonate the source editor.

The October 21 completed check now confirms Editor Id/Title/EMail on sampled
source items and no dedicated source-editor fields on Intake Log. Field
provisioning and tenant acceptance remain pending.

Prepared paired v1.1.0 Setup adds these **optional Text (255)** fields; the
current readback predates them. Source editor and evidence are added to the
default view; supporting fields remain available without crowding that view.

| Internal name | Meaning |
| --- | --- |
| `SourceEditorName` | Observed source Modified By display name |
| `SourceEditorEmail` | Observed source editor email, if available |
| `SourceEditorId` | Source-site user ID snapshot; never a destination Person lookup |
| `SourceEditorModified` | Observed source Modified UTC string |
| `SourceEditorBasis` | `LIVE_SOURCE_STATE_MATCH`, `LIVE_SOURCE_STATE_DIFFERS`, reconciliation equivalents, or `EDITOR_UNAVAILABLE` |
| `SourceEditorObservedAt` | UTC timestamp when the editor was read |

State-match codes compare source Modified with the captured event/discovery
Modified value; they do not certify who initiated the trigger. New event claims
capture the snapshot; retries/replays preserve it. Old events are not rewritten.
Setup verifies existing types/required/read-only flags and stops on conflicts.
`*_SOURCE_TIME_UNAVAILABLE` identifies missing comparison timestamps.

- Text: `Title` (source event key), `SourceRecordKey` (required),
  `IngestionMode`, `ProcessStatus`, `RetryStatus`, `SourceSystem`,
  `SourceItemID`, `FileName`, `ProjectNumer`, `DocumentFamily`,
  `FunctionalArea`, `IntakeStatus`, `WriteDisposition`.
- Note: `SourcePath`, `SourceError`.
- URL: `SourceDocumentURL`, `SourceProjectURL`.
- DateTime: `FirstSeen`, `LastSeen`, `LastReplaySeen`, `LastSourceSync`.
- Number: `RetryCount`, `ReplayCount`.
- Boolean: `ReplayDetected`.

Important differences: Intake uses `ProjectNumer` and `FunctionalArea`;
Source Documents uses `ProjectNumber` and `FunctionArea`. The error field is
`SourceError`, even if an older note calls it LastError.

### ERP Reconciliation Control

- Text: `Title`, `RunOwner`.
- Number: `LastItemID`.

Paired v1.1.0 Setup creates missing `SI_PROJECTS_<library number>` control rows
with cursor 0/empty owner for all 13 libraries; it preserves existing rows,
including `SI_PROJECTS_600000`. R16 never steals a nonempty owner because of age.
Each selected library commits its raw indexed-ID page only after successful work.

### ERP PO Lines

- Text: `Title`, `ProjectNumber`, `PoNumber`, `PoStatus`, `LineStatus`,
  `LineType`, `Supplier`, `RaisedBy`, `PurchaseCurrency`, `SystemName`,
  `PartNumber`, `UoM`, `GrNumber`, `StoresShelf`, `HsCode`, `Eccn`,
  `CountryOfOrigin`, `SourceFile`, `RowHash`, `LastWrittenRun`.
- Note: `ItemDescription`, `DueDateText`, `ReceivedDateText`, `LineComments`,
  `BlockTitle`, `ExceptionCodes`.
- Number: `QtyOrdered`, `QtyReceived`, `QtyBackordered`, `UnitPrice`,
  `LineTotal`, `SourceRow`.
- DateTime: `PoDate`, `DueDate`, `ReceivedDate`, `LastWrittenAt`.
- Boolean: `Importable`, `IsActive`.
- Choice: `purchase_x0020_orders_x0020_test` (no choices in inventory;
  existing field, not an approved importer mapping).
- `ProjectNumber` is indexed.

The tracker importer writes these rows. PDF review evidence does not yet
automatically reconcile into PO Lines; preserve receiving/status information.

### ERP Import Exceptions

- Text: `Title`, `ProjectNumber`, `Severity`, `ExceptionCode`, `LineKey`,
  `SourceFile`, `ImportState`, `LastWrittenRun`.
- Note: `Message`.
- Number: `SourceRow`.
- Boolean: `IsOpen`.
- DateTime: `LastWrittenAt`.
- `ProjectNumber` is indexed.

### ERP Import Runs

- Text: `Title`, `ProjectNumber`, `Importer`, `RunStatus`, `SourceFile`.
- Number: `LineCount`, `ImportableLineCount`, `PoCount`, `CommittedTotal`,
  `ErrorCount`, `WarningCount`, `LinesCreated`, `LinesUpdated`,
  `LinesDeactivated`, `ExceptionsCreated`, `ExceptionsUpdated`,
  `ExceptionsClosed`.
- Note: `Details`.
- `ProjectNumber` is indexed.

### PDF automation lists

| List | Fields grouped by inventory type |
| --- | --- |
| ERP PDF Control | Text: `Title`, `SourceModified`; Number: `LastId` |
| ERP PDF Queue | Text: `Title`, `JobState`, `ProjectNumber`, `SourceName`, `SourceModified`, `SourceUniqueId`, `SourceLibraryId`; Note: `SourcePath`, `JobFolder`, `ResultMessage`; Number: `SourceBytes`, `SourceItemId` |
| ERP PDF Reviews | Text: `Title`, `JobKey`, `ProjectNumber`, `SourceName`, `SourceModified`, `_x0053_ha256`, `Route`, `ReviewState`; Note: `SourcePath`, `EvidenceJson` |
| ERP PDF Review Lines | Text: `Title`, `JobKey`, `ProjectNumber`, `ReviewState`, `ItemNumber`, `PartNumber`, `Qty`, `UnitPrice`, `LineTotal`, `UoM`; Note: `ItemDescription`, `EvidenceJson` |

Queue `JobState` and `SourceItemId` are indexed; both review lists index
`JobKey`. The live hash field is `_x0053_ha256`, not `Sha256`. PDF review
quantities and amounts are Text evidence, not verified numeric financial data.
PDF `SourceModified` is Text, unlike Source Documents' DateTime.

### ERP Reports and ERP Staging

Both are document libraries, not transaction lists. Application-visible fields
include `FileLeafRef: File` (required), `Title: Text`,
`_ExtendedDescription: Note`, and the shared audit fields.
Reports holds report snapshots and protected reporting state; Staging holds
inventory and PDF job artifacts. Folder/file protocols are not extra list
columns. Do not delete artifacts or infer financial authority from them.

## New portal schema: v1.0.2 contracts

These 21 lists were defined by Portal Deploy: five support lists plus 16 future
business destinations. Deploy success was recorded, but the older inventory
does not contain their live GUIDs. Resolve by title and validate metadata before
writing; do not fabricate settings URLs with guessed GUIDs.

The machine-readable provisioning details (types, precision/date format and
requested indexes) remain in [ERP_Portal_Schema.json](./ERP_Portal_Schema.json).
This document supplements that contract; it does not replace it.

All 21 lists require a unique indexed Text `Title` identity through deployment.
Shared SharePoint system fields still apply. Codes below match builder kinds:
`text` = Text; `note` = plain Note; `number4` = Number with four decimals;
`datetime` = DateTime; `date` = DateTime displayed date-only;
`bool` = Boolean. These are requested contracts, not new live readback.

### Five support lists

| List | Fields |
| --- | --- |
| ERP Portal Control | text: `SnapshotKey`, `PreviousSnapshot`, `PortalVersion`, `WelcomePageBefore`, `RunOwner`; datetime: `AsOf`, `StartedAt` |
| ERP Portal Metrics | text: `SnapshotKey`, `MetricGroup`, `MetricLabel`, `DisplayValue`, `Status`; number4: `MetricValue`, `Denominator`; note: `Coverage`; datetime: `AsOf` |
| ERP Portal Modules | text: `ModuleKey`, `Workspace`, `ConnectionState`, `Destination`, `DestinationUrl`, `ContractVersion`; note: `ReadinessGate` |
| ERP Portal Maintenance | text: `SnapshotKey`, `ProposedAction`, `Decision`, `ExecutionState`; note: `Reason`; datetime: `RequestedAt` |
| ERP Portal Audit | text: `Operation`, `RunKey`, `Outcome`; note: `Detail`; datetime: `OccurredAt` |

`SnapshotKey` is requested indexed where present. PortalRunLock is a control
record/identity, not a new column. It is durable; failed runs may retain it.
Do not clear locks without validating ownership and run inactivity.

### Common fields on all 16 business destinations

In addition to `Title`:

- text: `ProjectNumber`, `ExternalKey`, `SourceSystem`, `SourceUniqueId`,
  `SourceVersion`, `SourceRowKey`, `RowHash`, `LastWrittenRun`,
  `ValidationState`, `RecordStatus`, `OwnerReference`.
- note: `SourcePath`.
- datetime: `SourceModified`, `LastIngestedAt`.
- bool: `IsActive`.

`ProjectNumber`, `ExternalKey` and `ValidationState` are requested indexed.
`Title` must carry an agreed namespaced identity; `ExternalKey` alone is not
declared globally unique. SourceSystem/ExternalKey revision and collision rules
must be agreed for each writer. ValidationState/RecordStatus are Text, not
pre-approved Choice vocabularies.

### Destination-specific fields

Each row adds these fields to the common fields above:

| List | Additional fields |
| --- | --- |
| ERP Bids | text: `BidNumber`, `CustomerReference`, `BidType`, `Currency`; datetime: `DueAt`; number4: `Amount` |
| ERP Invoices | text: `InvoiceNumber`, `PoNumber`, `PartyReference`, `InvoiceDirection`, `Currency`, `ApprovalState`, `PaymentState`; date: `InvoiceDate`, `DueDate`; number4: `NetAmount`, `TaxAmount`, `GrossAmount` |
| ERP Work Orders | text: `WorkOrderNumber`, `EquipmentReference`, `AssignedTeam`; datetime: `PlannedStart`, `PlannedEnd`, `ActualStart`, `ActualEnd`; note: `ExitEvidence` |
| ERP Shipments | text: `ShipmentNumber`, `PoNumber`, `Carrier`, `TrackingNumber`, `OriginReference`, `DestinationReference`; datetime: `ExpectedAt`, `DispatchedAt`, `DeliveredAt` |
| ERP Receipts | text: `ReceiptNumber`, `PoNumber`, `PoLineKey`, `ShipmentKey`, `PartNumber`, `UoM`; number4: `Quantity`; datetime: `ExpectedAt`, `ReceivedAt`; note: `ConditionNotes` |
| ERP Engineering | text: `DocumentNumber`, `Revision`, `Discipline`, `DocumentType`, `ApprovalState`; datetime: `ReviewDueAt` |
| ERP Commercial | text: `ReferenceNumber`, `RecordType`, `CounterpartyReference`, `Currency`; date: `EffectiveDate`; number4: `Amount` |
| ERP Document Register | text: `DocumentNumber`, `Revision`, `DocumentFamily`, `FunctionArea`, `SourceDocumentKey`, `ApprovalState`; datetime: `ReviewDueAt` |
| ERP Project Tasks | text: `TaskNumber`, `Stage`, `PredecessorKey`; datetime: `PlannedStart`, `PlannedEnd`, `ActualStart`, `ActualEnd`; number4: `PercentComplete`; note: `ExitCriteria`, `ExitEvidence` |
| ERP Project Risks | text: `RiskNumber`, `Category`, `Likelihood`, `Impact`; note: `Mitigation`; datetime: `ReviewAt` |
| ERP Calendar | text: `EventType`, `TimeZoneId`, `LocationReference`, `RelatedRecordKey`, `DateConfidence`; datetime: `StartsAt`, `EndsAt` |
| ERP Financial Transactions | text: `TransactionNumber`, `TransactionType`, `AccountCode`, `Currency`, `ApprovalState`, `AuthorityReference`; date: `AccountingDate`; number4: `Amount` |
| ERP Employee Directory | text: `EmployeeReference`, `DisplayName`, `RoleTitle`, `Department`, `ManagerReference` |
| ERP Employee Expenses | text: `ExpenseNumber`, `EmployeeReference`, `Category`, `Currency`, `ApprovalState`; date: `ExpenseDate`; number4: `Amount` |
| ERP Time Off | text: `EmployeeReference`, `ApprovalState`; datetime: `StartsAt`, `EndsAt` |
| ERP Service Tickets | text: `TicketNumber`, `Region`, `Priority`, `AssignedTeam`; datetime: `OpenedAt`, `DueAt`, `ClosedAt`; note: `Resolution` |

Financial Transactions, Employee Directory, Employee Expenses and Time Off are
private-list contracts. Validate restrictive access before storing sensitive
records; do not treat this document as proof of effective permissions.

### Invoice writer status

Invoice document registration is implemented in imported paired v1.1.1. Initial records
must retain document provenance and explicit unverified/document-index status.
Do not guess invoice numbers, amounts, currency, approval or payment state.
The original portal invoice contract has `SourcePath` but no dedicated
`SourceDocumentURL`; intake Setup explicitly added/validated that extension.
Document events/versions must not create duplicate invoice registrations.

October 21 readback identifies ERP Invoices as
`5c747d95-8584-488f-ab2e-bf633225346b`. Every portal-defined invoice field matches
its expected type; Title is required/unique/indexed. The absence of a URL
column is confirmed, not merely inferred from the builder. The check also
confirms Material Demand lookup targets (Projects/ProjectNumber and
Requisitions/Title), and that Material Demand and PO Lines Title keys are not
unique/indexed. Duplicate-safe writer coordination remains necessary.

User-confirmed paired v1.1.0 Setup adds optional **URL** `SourceDocumentURL` to ERP
Invoices and validates its internal name/type/required/read-only flags. This is
an explicit intake extension to the unchanged portal v1.0.2 contract, not a
claim that the October 21 metadata already contained it. The writer uses the
namespaced source-record key as unique Title/ExternalKey/SourceRowKey, records
`DOCUMENT_ONLY` / `UNVERIFIED`, and leaves financial/approval/payment fields
unset. Existing registrations are checked, not updated. Missing rows can be
created despite an older successful Intake event. No schema/data reset occurs.

### Prepared processor v1.2.0 extension

No tenant execution of this Setup or these writers is claimed. The
[processor builder](../tools/build_document_processors.py) and
[current deployment order](../README.md#processor-handoffs-v120) define:

- **ERP Processing Queue**: required unique indexed Text `Title` = namespaced
  source-event key, not the source-record key. Text: `Status` (indexed),
  `DocumentFamily`, `SourceRecordKey`, `ProjectNumber`, `SourceLibraryId`,
  `SourceLibraryRoot`, `SourceItemId`, `SourceUniqueId`, `SourceModified`,
  `SourceVersion`, `SourceName`, `RunOwner`, `LegacyJobKey`, `ProcessorVersion`.
  Plain Note: `SourcePath`, `SourceDocumentURL`, `StagedSourcePath`, `LastError`.
  DateTime: `LastCheckedAt` (indexed). SourceModified is intentionally Text here
  to retain event identity precision; it is DateTime on the Document Register.
- **ERP Document Register**: adds optional URL `SourceDocumentURL`; validates
  all written portal-contract fields. Title/ExternalKey/SourceRowKey use the
  source-event key; SourceDocumentKey uses stable source-record identity.
  Creates per-event `DOCUMENT_ONLY` / `UNVERIFIED` records, not approvals.
- **ERP Material Demand Lines**: Setup makes Title required unique/indexed
  before enabling the new writer. Existing duplicate titles block Setup;
  nothing is deleted/merged. New line key is
  `SI_PR|PR <fullProject>-<number>|item=<printedItemNumber>`. Exact copies in
  different source folders do not create another demand line; conflicting
  copies/legacy identities are held. Exact Project/Requisition lookup
  targets are validated. `OUM`, `SourceItemnumber` and other existing internal
  spellings are retained. Existing changed line content is held as a visible
  failure, not blindly overwritten or deleted; MaterialStatus is untouched.
  The complete existing requisition line set is checked before enrichment:
  removed/legacy rows or incomplete paging require review, not false completion.
  Canonical positive item numbers prevent padded copies creating new identities.
  SharePoint null and empty optional text compare equivalently on replay.
- **ERP Requisitions**: same `PR <fullProject>-<number>` identity as intake;
  create if missing, then fill only empty description/supplier/requester/
  approver-reference fields using an exact ETag. Existing fields are preserved.
  No requisition approval workflow is executed.
- **ERP Invoices**: verified issued-layout results can enrich empty
  DOCUMENT_ONLY/UNVERIFIED registrations, with `RecordStatus=EXTRACTED` and
  `ValidationState=EXTRACTED_CHECKED`. Exact ETag; identical replay is a no-op.
  Changed/manual financial values require review. ApprovalState/PaymentState
  are never written. Blank net/tax values are not inferred as zero.
- **ERP PDF Control**: reuses existing Number `LastId` in the unique
  `_ResultsCursor` row for fair bounded result polling. No new PDF field.
- **Worker protocol**: existing `ERP-PO-AUTOMATION-1` PDF evidence remains
  compatible. PR/invoice snapshots use `ERP-DOCUMENT-CONTENT-1` and `input.bin`
  in ERP-owned job folders. Manifest published last; byte count and before/
  after source metadata checks precede processing. Results commit atomically.
  Cloud result validation uses Draft 4 discriminated branches, including strict
  READY headers and positive PR quantities. Source moves while waiting supersede
  the snapshot. Invalid committed results/state are reported per job without
  overwriting them or starving later worker jobs.

Queue statuses are Text: PENDING, PROCESSING, WAITING_CONTENT, WAITING_TRACKER,
WAITING_WORKER, COMPLETED, REGISTERED, NEEDS_REVIEW, UNSUPPORTED, SUPERSEDED,
FAILED. These are not interchangeable with Intake Log status. PO PDFs remain
review evidence; no validated PDF-to-PO Lines writer is implemented.

### Additional procurement contract, not confirmed deployed

The standalone procurement v1.3.0 builder also defines `ERP Procurement Documents`.
This is distinct from both Live Intake Source Documents and ERP Invoices.
See [the procurement builder](../tools/build_procurement_import_flow.py) for
provisioning details:

- text: `Title`, `ProjectNumber`, `DocumentType`, `ClassificationStatus`,
  `SourceUniqueId`, `SourceName`, `FileType`, `LastWrittenRun`.
- note: `SourcePath`.
- datetime: `SourceModified`, `LastWrittenAt`.
- bool: `IsActive`.

Its presence in repository code is not evidence it was deployed with the
older tracker/PDF merged live flow.

## Facelift versus data schema

Portal Deploy provisions the destination/support lists and workspace views.
Facelift changes native Site Pages content, navigation, formatting and potentially
the homepage; it does not rename/retype the business-list columns above.

- Original portal logo default:
  `/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png`.
- Later facelift logo default:
  `/sites/HoustonOperationsERP/SiteAssets/Nessco-Logo.jpg`.
- Facelift backup/journal folders use `/SiteAssets/ERP-Facelift-<runID>`.
- Site Pages canvas, navigation nodes, view formatting, run journals and report
  JSON protocols are separate structures, not new business-list columns.
- The original `CollabHome.aspx` link is not proof of the current homepage.
  Verify `RootFolder.WelcomePage` in a fresh inventory/readback.

## Next live verification

1. Use the existing ERP Site Inventory flow after any active portal runs finish.
   Return its new completed export to refresh destination GUIDs, full fields,
   views and presentation state. This collector reads ERP metadata/records and
   writes its export only to ERP Staging; it does not inventory the source site.
2. Verify the 13 source libraries separately, read-only, through the intended
   SharePoint connection. Do not redirect the existing ERP collector to a source
   site where it might attempt export-folder writes.
3. Reconcile differences explicitly. Never silently rename legacy fields,
   retype columns or infer missing IDs from this document.
4. Update this reference and the matching builder contract together whenever an
   intentional schema change is deployed and verified.
