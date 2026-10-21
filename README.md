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

## Current operational snapshot - October 21, 2026

This snapshot, the October 21 resume instructions and latest work-log entries
take precedence over historical handoffs and build/deployment instructions.
Prepared builds, successful imports and accepted live behavior are different milestones.
Reviewed against the available conversation/checkpoint history and repository
on October 21. Counts below are dated observations, not a new live-site query.
Later October 20 facelift observations recorded in this README are retained;
the accessible main-chat transcript does not include that separate conversation,
so its final restoration/import outcome must not be inferred.

| Component | Latest prepared build | Confirmed state / next gate |
|---|---|---|
| Live Intake | v1.0.8 | Live run passed; saved link opened the actual source file. Existing successful historical events are not repaired automatically. |
| Reconciliation | R15 v0.3.2 | A controlled live run advanced checkpoint 989 -> 1039 and released its owner. This is not broad-use acceptance. **Keep OFF** pending lock-overlap hardening and measured shared request use. |
| Procurement tracker branch | Existing live configured tracker importer, preserved by PDF merge | Successful Kaskida tracker run confirmed: 654 lines, 109 POs, zero errors; no row changes on that replay. Not evidence of all-project tracker discovery. |
| Procurement PDF branch | v1.0.6 current build; live acceptance pending | October 20 export proves all 51 staged PDFs have incorrect byte counts and binary-to-text corruption. v1.0.6 uses binary CreateFile/UpdateFile and checks stored length before publishing the manifest. Existing damaged jobs still need controlled recovery; successful cloud runs did not prove valid PDFs. |
| PDF Results | v1.0.6 package; installed v1.0.3 can remain | October 20 screenshots confirm hourly successful runs, but zero reviews/lines. Worker logs show repeated input-size failures. No successful live evidence import yet. |
| Workstation PDF worker | Installed by v1.0.0 installer; no reinstall needed for current cloud fixes | October 20 task/log evidence confirms scheduled execution and rejection of staged PDFs with manifest-size mismatches. Successful extraction of a cloud-staged job and Results import remain unverified. |
| Reporting | v1.2.0 | Successful manual live run and weekly folders confirmed. Same-week replacement and remaining acceptance cases still need observation. |
| Broader procurement inventory | Standalone repository v1.3.0 | Built/tested locally; supplied live exports were older tracker-only flows. Do not claim v1.3 inventory is deployed or replace the merged live flow with it. |
| ERP site inventory | v1.0.0 manual collector | October 20 live run succeeded; returned export verified with COMPLETE.json, 201 JSON files, 33 catalog lists/libraries and 402 reported connector requests without retries. No cleanup or portal deployment performed. |
| ERP portal | v1.0.2 Deploy / Refresh / Maintenance | October 20 Deploy success is recorded after clearing the inactive v1.0.0 lock. Do not import another copy or rerun setup just to refresh charts. Successful Refresh and visual/access acceptance remain unconfirmed. |
| ERP site facelift / restore | v1.1.3 standard-connector packages; rebuilt Restore ZIP | October 20 v1.1.2 apply partially wrote/published Overview and Document Control, then failed URL-encoding readback. v1.1.3 addresses that case; Restore was rebuilt after a tenant Parse JSON import rejection. Successful restore, subsequent apply and final homepage state are not confirmed. |

**Still not implemented:** PDF-to-ERP PO Lines validated-auto reconciliation,
PR workbook line import into Material Demand, seven-area internal sorters,
historical ERP-record link/category repair, and the proposed calendars,
finance/production integrations and regional ticket flows. The approved
automation policy is validated/unambiguous writes with conflicts held for
review, not indiscriminate financial posting.

## Target architecture

### October 21 ingestion priority and approved expansion

Ingestion work takes priority over presentation recovery. The user selected:

- **Live coverage:** all numbered project document libraries on
  Systems Integration Projects, including Dubai; exclude non-project and
  hidden/system libraries. This is not all SharePoint sites or every library.
- **Invoice registration:** register indexed invoice documents in ERP Invoices
  with source identity/link and explicit unverified/document-index status.
  Leave unverified amounts, payment and approval fields blank. A classified
  source document is not a validated accounting transaction.

These are approved requirements, **not yet implemented or deployed**. Obtain
a fresh saved Live Intake export before changing its package so live edits,
trigger configuration and connections are preserved. The Portal builder is
not that export.

October 21 screenshots show 1,297 Intake Log events, 1,251 Source Documents,
zero Invoices, five Requisitions, five Material Demand Lines, 654 PO Lines,
113 PDF Queue jobs, zero PDF Reviews/Review Lines and zero Portal Metrics.
These are screenshot observations, not a new transactional inventory; list
Modified timestamps or growing queue counts do not establish successful
business-data processing.

The implementation gap is confirmed in the current builder: Live Intake
classifies/indexes files and conditionally maintains requisition headers; it
does not write ERP Invoices, Material Demand Lines or PO Lines. PO Lines has
a separate configured tracker importer. PR-line ingestion and validated-auto
PDF-to-PO Lines reconciliation remain unfinished. An INVOICE Intake Log event
therefore does not currently create an Invoice-list record.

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

### October 21 resume here: presentation recovery before another deployment

The presentation steps below remain required before another facelift apply,
but are deferred while the ingestion priority above is addressed.

1. Inspect the latest **ERP Site Facelift** and **ERP Site Facelift Restore**
   run histories and the site's actual homepage. The last recorded apply was
   partial, not a completed redesign or automatic rollback. Keep every portal/
   facelift run inactive while reviewing recovery; keep Reconciliation OFF.
2. Preserve the original `SiteAssets/ERP-Facelift-<run ID>` folder and all its
   journals. For that partial v1.1.2 apply, use the **rebuilt v1.1.3 Restore**
   package and the original full server-relative backup-folder path. Update
   the existing Restore flow if present; create it only if absent. Confirm
   inactivity before running recovery. Do not blindly delete its retained lock:
   Restore validates ownership and can use the failed deployment's lock.
3. After confirmed restoration, run v1.1.3 facelift **Preflight only = Yes**,
   inspect its report, then apply with **Preflight only = No** in a quiet
   maintenance window. Do not redeploy over an unresolved partial apply.
4. After completed apply/readback, run **ERP Portal Refresh** and verify the
   homepage, logo, desktop/mobile pages, source counts and intended users'
   access. Refresh updates metrics, not the underlying procurement records.
5. Leave Maintenance manual. Any Refresh recurrence is a separate, measured
   budget decision; no 1-10 minute schedule has been enabled by these packages.

The attached/downloadable `ERP Portal.ps1` is the v1.0.2 **package builder**,
not the v1.1.3 facelift/restore or the PDF worker installer. It does not deploy
to SharePoint by itself, and rerunning it is not the next recovery step.

### Houston ERP portal v1.0.2

#### Site-wide native facelift (separate owner deployment)

**Connector replacement v1.1.3: use the existing authorized SharePoint connection.**
Do not rerun the superseded v1.0.0, v1.1.0 or v1.1.1 deployment packages. The replacement
consists of two manual Power Automate packages:

- [ERP Site Facelift v1.1.3](./ERP_Site_Facelift_v1.1.3.zip): deployment with a
  **read-only preflight by default**.
- [ERP Site Facelift Restore v1.1.3](./ERP_Site_Facelift_Restore_v1.1.3.zip):
  separate, owner-confirmed presentation recovery.

Neither package requires a new Toolkit/PnP sign-in. The connection account must
still have the SharePoint permissions for the requested operations; preflight
cannot prove write permissions. Never weaken tenant consent or authentication.

The deployment applies the actual logo, compact strong header, horizontal
navigation, six grouped workspace links, and native multi-section canvases on
the **26 portal-owned pages**. It styles ordinary portal views, operational-list
default views, and relevant visible document-library default views, preserving
existing custom formatters. Homepage activation happens after presentation
readback. Non-portal page bodies are deliberately preserved, not redesigned;
modern pages inherit the shared chrome. Hidden/system libraries and ERP Staging
are excluded. Business records, documents, list schemas, view queries/columns,
defaults, original links, existing permissions and operational flows are not
changed. The new backup folder alone receives unique caller-only permissions.

**Theme boundary:** automatic palette replacement is intentionally removed.
The connector route has no verified complete previous-palette capture, so it
does not apply a theme it cannot restore. For navy branding, use the site's
authorized **Settings > Change the look > Theme** options separately; record
the previous selection first. If no suitable theme is available, an owner/admin
must supply one. Strong page sections use the selected site's native theme.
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
3. Import deployment v1.1.3 as **Update** to the existing **ERP Site Facelift**
   only, or **Create as new** if it was never imported (disable the old copy).
   Import **ERP Site Facelift Restore** as **Create as new** only if absent;
   otherwise **Update** that existing Restore flow. Map both to the
   existing ERP SharePoint connection. **Never update ERP Portal Deploy,
   Refresh, Maintenance, Intake, Reconciliation, or another working flow.**
4. Run deployment with **Preflight only (no changes) = Yes**. It reads logo,
   publishing rules, workspace ownership/state/ETags, view bindings, lock key,
   and unpaged list/navigation metadata. A passing `Preflight_Report` means
   **no POST, lock, backup, or presentation write occurred**. Check the imported
   conditions in the designer; v1.1.2 uses structured Boolean comparisons,
   not the old raw-expression conditions.
   **Missing Description markers no longer require editing all 26 pages.**
   An unmarked page must exactly match the original generated ERP title,
   complete canvas, layout and actual list/view bindings. Only equivalent
   SharePoint punctuation-entity encodings and trailing semicolons in the two
   generated header colors are normalized. Changed content, extra controls,
   wrong bindings or a name alone cannot qualify. Existing marked pages still
   use the marker contract. Neither preflight nor apply adds/repairs Description;
   the ownership evidence and original Description are saved in the backup.
   Failed state/ownership checks expose page-specific `Workspace_State_Details`
   or `Workspace_Ownership_Details` actions in their false branch.
5. After preflight passes, run again with **Preflight only = No**. It repeats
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
   **v1.1.2 hardening:** publish readback uses the same narrow equivalent-HTML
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
  the full server-relative original v1.1.2/v1.1.3 backup-folder path and explicitly confirm
  inactivity. The restore validates private-folder access, site/schema/version,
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
  If a restore acquired a new lock and then failed, its `RunOwner` is the restore
  run; owner-reviewed reconciliation is required before another restore attempt.
  Backups and prior deployment audit entries are retained. Restoration does not
  reset the deployment's version-replay guard or undo a separately selected
  browser theme. **The v1.1.3 restore accepts v1.1.2 and v1.1.3 backups.**
  Backups from v1.1.0/v1.1.1 require their matching older recovery tools and
  owner review; they are not accepted by this restore.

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
Never rerun deployment over the partial apply or delete its lock blindly:
retain the original backup folder, inspect the failed run, and use the updated
restore after all relevant runs are inactive. Older restore packages should
not be used for this observed URL-encoding case.

Generators: `python tools/build_erp_facelift_flow.py` and
`python tools/build_erp_facelift_restore.py`. Focused tests:
`python -m unittest discover -s tests -p 'test_erp_facelift*.py'`.
Offline checks exercise structured condition branches, header/body ETags,
text/JSON/binary backups, 412/title/layout races, partial/late failures, restore
validation, all 26 unmarked legacy pages, and preservation of later edits.
Tenant attempts have already exposed import and REST-readback differences;
the v1.1.2 partial apply above is live evidence, not an offline-only build.
**Successful import of the rebuilt Restore, completed recovery/redeployment,
designer checks and final visual/access acceptance remain unconfirmed.**

**Alternative: PnP owner deployment once approved authentication is available**

The following is the older, separate PnP route, **not the optimized connector
replacement**. Do not run it alongside either connector flow. It still requires
a local PNG and tenant-approved authentication; the cloud JPG setting above
does not change its inputs. Its mocked tests do not certify live rollback or
protection against concurrent edits. Prefer the v1.1.3 connector packages for
the current rollout; review/revalidate the PnP alternative before future use.

The original Portal Deploy is additive; **it is not a site redesign**, and
`ERP_Portal_Preview.html` is not an installable SharePoint theme. The approved
facelift uses native SharePoint, covers document-library presentation as well as
ERP workspaces, and makes the redesigned overview the site's default homepage.
No SPFx package, custom-script injection, or app catalog is used.

`ERP Site Facelift.ps1` is the separate, self-contained site-owner deployment.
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
& '.\ERP Site Facelift.ps1' -ClientId $clientId -LogoPath $logo -WhatIf

# Applies the site-wide presentation and changes the default homepage.
& '.\ERP Site Facelift.ps1' -ClientId $clientId -LogoPath $logo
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
& '.\ERP Site Facelift.ps1' -ClientId $clientId `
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
- `ERP Portal.ps1`: optional self-contained Windows builder; uses the already
  installed Python interpreter and an existing ERP flow export as a read-only
  package template. It does not install a worker or require additional packages.
- `ERP_Portal_Schema.json`: versioned destination field definitions, stable
  source-identity conventions, private-area list and protected existing IDs.
- `ERP_Portal_Preview.html`: responsive design illustration, explicitly marked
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

**Deployment and acceptance**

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
`ERP Site Inventory.ps1`. It uses only the standard SharePoint connector and
reads only Houston Operations ERP. It has a manual trigger, concurrency one,
and no recurrence or workstation dependency after import.

**Deployment:** import the ZIP as **Create as new**, named **ERP Site Inventory**,
select the existing ERP SharePoint connection, then run manually once. Do not
update Procurement, Results, Intake or Reporting with this package.
No installation or generator run is needed when using the prepared ZIP.
The optional Windows builder uses the already installed Python interpreter
and an existing exported ERP flow ZIP as a read-only packaging template; it
does not execute or change that template's workflow.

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

`ERP PO Review.ps1` is a self-contained manual launcher, **not a cloud flow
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

`ERP PDF Automation.ps1` builds an **update to ERP Procurement Import**, not a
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
Projects site. It includes **all** library roots named six digits, optionally
followed by ` Projects` (case-insensitive), not a hardcoded 600000/526000 pair.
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
2. Download `ERP PDF Automation.ps1` to the Windows Desktop. Run it once and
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

**Live baseline:** v1.0.8 was imported and passed a live run on October 19;
the user confirmed its saved Source Document link opened the actual file.
Earlier v1.0.7A records included properties-page links and many `OTHER`
categories. Successful old events remain protected, so the new build does
not repair that backlog. These observations are not permission diagnoses;
the available exports alone do not explain missing procurement activity.

**Current build:** v1.0.8 (`V108-RELEASE-20261019-R1`) in
[`ERP Live Intake.ps1`](./ERP%20Live%20Intake.ps1), a self-contained copy of
[`LIve intake flow`](./LIve%20intake%20flow). Tests enforce identical copies.
The standalone script has a UTF-8 BOM so Windows PowerShell 5.1 decodes the
inherited Unicode text correctly; source parity ignores that encoding marker.
It retains the v1.0.7A maintenance/replay state machine, concurrency of one,
source/event keys, review-state protections and no-production-write boundary.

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

**Build on Windows:** run the script as before and select the original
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

**Verification:** the original Live Intake donor is not available in this
workspace. Local tests build a temporary synthetic donor, exercise the actual
builder and its regression audit, and test generated expressions. They do not
authenticate to SharePoint, prove import compatibility with the actual donor,
or run Windows PowerShell 5.1. The Oct 15 export contains 616 rows (not the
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
| Flow 1 — live intake | [`LIve intake flow`](./LIve%20intake%20flow) |
| Flow 2 — reconciliation | [`Reconciliation flow`](./Reconciliation%20flow) |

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

### R15 source links and categories (v0.3.2, current)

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

### R14 action budget and lock expiry (v0.3.1)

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

Flow 1 concurrency of one does not serialize Flow 2. Flow 2 keeps trigger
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
writes also ran live. R15 in [`Reconciliation flow`](./Reconciliation%20flow)
now has v1.0.8 links, 34-category classification and PR identity parity.
A controlled R15 live run advanced checkpoint 989 -> 1039 and released its
owner; that does not prove all categories, PR writes or overlap safety.
Repair writes are implemented, not future-only, but
the flow must remain **OFF** until lock-overlap hardening and request-budget
validation pass. Full multi-source/windowed reconciliation and the proposed
work queue remain future scope. Historical procedures above are not current
authorization to enable it.

## Flow 3 — implemented procurement and future family processing

Flow 3 already imports tracker data into HOU ERP, and its merged PDF branch
stages documents for review (not yet live-accepted). The separate broader
repository v1.3.0 inventory implementation is not confirmed deployed.
Additional family processors, such as a
verified PR/material-demand processor, remain future work. Only mark a processor
available when that processor actually exists, has confirmed inputs and
business rules, and has been tested. Production writes to HOU OPS require
separate approval, schema/access verification, and controlled testing.

**Status:** tracker processing is live; the PDF pipeline is under live
validation. PR/material-demand and HOU OPS production writers remain future
scope; do not implement them based on assumptions.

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

**Status:** the portal build prepares an operations-event destination and a
separate restricted Time Off holding area. Sources, category/lifecycle rules,
access delegation and calendar synchronization remain unconfirmed; no Outlook
calendar/PTO synchronization flow is implemented.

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

### Current status (reviewed October 21, 2026)

| Flow | Release | Live status |
|---|---|---|
| Flow 1 - ERP Live Intake | v1.0.8 | Imported and live-tested on October 19: run succeeded and the new Source Document link opened the actual file. |
| Flow 2 - ERP Reconciliation | R15 v0.3.2 resumable backfill (nightly, 50 files) | Controlled live checkpoint 989 -> 1039 succeeded and owner cleared. **Keep turned off** pending overlap/budget hardening. Report health remains NOT VERIFIED. |
| Flow 3 - ERP Procurement Import | Existing configured tracker branch + PDF merge v1.0.6 current build | Tracker import live. October 20 export confirms 51 corrupted PDF snapshots despite successful cloud scans. Binary-safe upload fix tested locally; deployment and existing-job recovery pending. Standalone v1.3.0 inventory is not confirmed deployed. |
| ERP PDF Results / workstation worker | v1.0.6 package; installed Results v1.0.3 and existing worker can remain | Hourly Results runs and scheduled worker execution confirmed. Worker rejects size mismatches; zero review records. No successful live end-to-end import yet. |
| Flow 4 - ERP Reporting | v1.2.0 | Live run confirmed. Manual only, no email, weekly folder library. |
| ERP Portal | v1.0.2 Deploy / Refresh / Maintenance | Deploy success recorded October 20. Refresh and visual/access acceptance unconfirmed; no approved recurrence. |
| ERP Site Facelift / Restore | v1.1.3 connector packages; rebuilt Restore | v1.1.2 partially applied; recovery/redeployment success and actual homepage state unconfirmed. Preserve backup/lock evidence and use the dedicated Restore path. |

### Entries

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
  and hourly Results importer. Scope is all numbered project libraries, not
  only 600000/526000. Preserved the supplied live tracker's configuration,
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
  harness, then Flow 3 **ERP Procurement Import** and its `ERP Procurement.ps1`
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

1. Resolve the recorded partial site facelift first: inspect latest run/homepage
   state, retain the original backup/journals, and use the rebuilt v1.1.3
   Restore after confirming inactivity. Do not blindly clear its lock, import
   duplicate flows or rerun Portal Deploy as a recovery shortcut. After
   confirmed recovery, preflight/apply v1.1.3 and validate pages, logo and access.
   Run Refresh after presentation acceptance and measure request consumption.
   Keep Refresh/Maintenance manual until the relevant acceptance/budget gates pass.
2. Deploy the binary-safe procurement correction and perform controlled recovery
   of the 51 corrupted legacy staged PDFs and any worker-failure results. A
   successful scan did not prove valid staged bytes. Validate the full staging ->
   workstation -> Results review import and measure request use.
3. Implement the approved validated-auto PDF-to-PO Lines policy with shared
   business identity/revisions, conflict handling and coordinated tracker
   upsert/deactivation. Preserve receiving/status data; prevent duplicate
   commitments. Validate before enabling writes.
4. Repair historical ERP links/categories through an approved resumable
   ERP-record repair; successful old Intake events are not replayed blindly.
   Continue vendor/unit/currency and import-finding cleanup.
5. Define/build the requested seven-area sorters: Procurement,
   Requisitions/Material Demand, Engineering, Commercial, Document Control,
   Logistics and Project Management. Dedicated lists were requested, with
   manual acceptance first and a proposed 01:00 nightly schedule afterward;
   rules/schemas and shared action use still need validation.
6. Harden Flow 2 ownership against expired-lock/in-flight overlap, validate
   request use, then consider enabling the current R15 (not R14) backfill.
   Do not turn it on merely because the other flows passed.
7. Implement verified PR/material-demand processing and further corroborating
   PO/receipt sources; do not make the tracker a mandatory or sole authority.
8. Harden weekly report publication/recovery and complete replacement/failure
   acceptance. Add sorted/new data only when its schemas and meaning are verified.
9. Keep proposed calendars, production Gantt, P&L, employee/expense data and
   regional tickets gated on their respective sources, permissions and rules.
