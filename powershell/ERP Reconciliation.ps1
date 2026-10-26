$ErrorActionPreference = "Stop"

# ============================================================
# ERP RECONCILIATION / INVENTORY - FLOW 2
# ============================================================
# SEPARATION RULE:
# This file is the ONLY home for Flow 2 work.
# Do not add Flow 2 logic to the Flow 1 live intake builder, and do not
# add live-intake logic here. Flow 1 and Flow 2 are separately owned,
# separately deployed, and separately versioned.
#
# Flow 1 = live SharePoint trigger, fast path, serialized to one run.
# Flow 2 = member-safe discovery first, then approved reconciliation.
#
# SCOPE APPROVED FOR THE FIRST RELEASE:
# - Phase 1 DISCOVERY is read-only and uses Power Automate selectors.
# - Phase 2 REPAIR adds hourly reconciliation and resumable backfill only
#   after destination and queue permissions are verified.
# - Sources: SI Projects "600000 Projects", SI&A Bids "SIA Projects"
#   (approved SI&A tree), and SI&A Bids "AMS"
#   (approved After Market Sales / US-AMS tree).
# - CREATE MISSING RECORDS ONLY. No updates to existing records.
# - No deletes. No source mutations. No HOU OPS writes.
# - No Material Demand reads or writes.
# ============================================================

$flowName = "ERP Reconciliation - SI Projects + SIA Bids v0.3.2 PILOT"
$buildRevision = "v0.3.2-REPAIR-PILOT"
$releaseId = "V2-RECON-SOURCE-LINK-CLASSIFIER-20261019-R15"
$deploymentPhase = "REPAIR_PILOT"
$sharePointPaginationLimit = 5000
$repairPilotRecordLimit = 1000
$resumableBackfillEnabled = $true
$backfillValidationOnly = $false
$backfillCheckpointListTitle = "ERP Reconciliation Control"

# Up to this many pilot slots go to records carrying a requisition number,
# so requisition candidates are preferred inside the bounded pilot.
$repairPilotRequisitionPreference = 5

$repairPilotTakeExpression =
    "@take(union(" +
    "take(body('Filter_Repair_Pilot_Requisition_Records'),$repairPilotRequisitionPreference)," +
    "body('Filter_Repair_Pilot_Records'))," +
    "$repairPilotRecordLimit)"

$repairPilotCounterVariables =
    @(
        "PilotRecordsProcessed",
        "PilotEventsAlreadyRecorded",
        "PilotEventsAlreadyRecordedNotSuccess",
        "PilotProjectsCreated",
        "PilotSourceDocumentsCreated",
        "PilotRequisitionsCreated",
        "PilotIntakeEventsCreated",
        "PilotCollisionsResolved"
    ) |
    ForEach-Object {
        [pscustomobject]@{
            Name = $_
            InitAction = "Initialize_" + $_
        }
    }

$erpMaintenanceSite =
    "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP"

$erpProjectsListId =
    "6f191c2a-5eef-43cd-af0f-c099bfae468f"

$erpRequisitionsListId =
    "40736b0b-e410-4578-af1e-a17c9606b196"

$erpSourceDocumentsListId =
    "bdaa726f-bbe9-4f38-afba-3adfbc8968de"

$erpIntakeLogListId =
    "1022edbb-b8e1-4b08-86f2-e974f97bed3c"

$erpProjectsSourceProjectUrlField =
    "SourceProjectURL"

# ============================================================
# STARTER PACKAGE (OPTIONAL)
# ============================================================
# Flow 2 has no legacy export of its own, so a deployable package is
# produced by remodelling a starter export exactly the way the Flow 1
# builder remodels its known-good RevA package.
#
# Create the starter once in Power Automate:
#   Scheduled cloud flow, Recurrence = 1 week, named anything.
#   Three SharePoint "Get files (properties only)" actions chosen from
#   the designer dropdowns; the builder identifies them by the exported
#   library IDs, not by action order:
#     1. SystemsIntegrationProjects / 600000 Projects
#     2. SIABids / SIA Projects  (SI&A)
#     3. SIABids / AMS            (After Market Sales / US-AMS)
#   Save, then Export > Package (.zip).
#
# The starter supplies the values this builder must never fabricate:
# the resolved library identifiers, the connection references, and the
# package manifest. Leave the path empty to be prompted on Windows, or
# set FLOW2_STARTER_PACKAGE. With no starter the builder still emits the
# definition JSON and simply skips packaging.
# Look beside the script first ($PSScriptRoot is empty when an extensionless
# file is run with pwsh -File), then the current directory. If neither holds
# the starter, leave the path empty so FLOW2_STARTER_PACKAGE or the Windows
# file picker is used instead of failing on e.g. C:\WINDOWS\system32.
$flow2StarterFileName =
    "ERPReconciliationStarter_20261013183727.zip"

$flow2StarterPackage =
    @($PSScriptRoot, (Get-Location).Path) |
    Where-Object {
        -not [string]::IsNullOrWhiteSpace($_)
    } |
    ForEach-Object {
        Join-Path $_ $flow2StarterFileName
        Join-Path (Join-Path $_ "packages/exports") $flow2StarterFileName
        Join-Path (Join-Path $_ "ERP Zip files") $flow2StarterFileName
    } |
    Where-Object {
        Test-Path -LiteralPath $_ -PathType Leaf
    } |
    Select-Object -First 1

if (-not $flow2StarterPackage) {
    $flow2StarterPackage = ""
}

$description = @"
Reconciliation / inventory / backfill companion to ERP Intake Flow 1.
Houston Operations ERP is the maintenance, mapping, audit, and
reconciliation layer. Houston Operations production remains untouched.
Build: $buildRevision - controlled $repairPilotRecordLimit-record SI Projects repair pilot
"@

if ($resumableBackfillEnabled) {
    $description = "Resumable SI Projects backfill. Dedicated control-list checkpoint and exclusive run owner. ValidationOnly=$backfillValidationOnly. Business lists remain create-missing-only."
}

$description = $description.Trim()

Write-Host ""
Write-Host ("Flow 2 builder release: " + $releaseId) -ForegroundColor Green
Write-Host ("Flow: " + $flowName) -ForegroundColor Green
Write-Host ""
Write-Host "Flow 2 is SEPARATE from the Flow 1 live intake builder." -ForegroundColor Cyan
Write-Host "This script must never modify the Flow 1 package or definition." -ForegroundColor Cyan

# ============================================================
# DEPLOYMENT PHASE / WRITE AUTHORITY CONTRACT
# ============================================================
# DISCOVERY uses the member's existing SharePoint connection and performs
# no target writes. REPAIR remains the approved future create-only behavior.
# A phase change must be explicit and must satisfy the deployment gates.

if ($deploymentPhase -notin @("DISCOVERY", "REPAIR_PILOT", "REPAIR")) {
    throw "CONTRACT: Deployment phase must be DISCOVERY, REPAIR_PILOT, or REPAIR."
}

if ($resumableBackfillEnabled -and $deploymentPhase -ne "REPAIR_PILOT") {
    throw "CONTRACT: Resumable backfill currently supports SI Projects REPAIR_PILOT only."
}

$reconDiscoveryReadOnly = $deploymentPhase -eq "DISCOVERY"
$reconCreateMissingRecords = $deploymentPhase -in @("REPAIR_PILOT", "REPAIR")
$reconUpdateExistingRecords = $false
$reconDeleteRecords = $false
$reconWriteToHoustonOperations = $false
$reconWriteMaterialDemand = $false
$reconSourceSystemsReadOnly = $true
$reconQueueRequired = $deploymentPhase -eq "REPAIR"

if ($reconDiscoveryReadOnly -and $reconCreateMissingRecords) {
    throw "CONTRACT: DISCOVERY must not create maintenance records."
}

if (
    $deploymentPhase -in @("REPAIR_PILOT", "REPAIR") -and
    -not $reconCreateMissingRecords
) {
    throw "CONTRACT: Repair phases must be able to create missing maintenance records."
}

if ($reconUpdateExistingRecords) {
    throw "CONTRACT: Flow 2 is create-only. Updating existing records is not approved."
}

if ($reconDeleteRecords) {
    throw "CONTRACT: Flow 2 must never delete records."
}

if ($reconWriteToHoustonOperations) {
    throw "CONTRACT: Flow 2 must never write to Houston Operations production."
}

if ($reconWriteMaterialDemand) {
    throw "CONTRACT: Material Demand is out of scope for Flow 2."
}

if (-not $reconSourceSystemsReadOnly) {
    throw "CONTRACT: Source systems must remain read-only."
}

# ============================================================
# CADENCE / BATCHING POLICY
# ============================================================
# DISCOVERY is weekly and read-only as a safety default. Import the flow in
# the off state, start one controlled manual run, and restore a schedule only
# after that run succeeds. Do not enable trigger concurrency: Power Automate
# skips manually requested recurrence runs when that control is active.

$recurrenceFrequency = "Week"
$recurrenceInterval = 1
$activeTriggerMode = "MANUAL_FIRST_WEEKLY_SAFETY"

# Resumable backfill cadence (R14). Each new file costs about 44-55 Power
# Platform actions. The owner's Power Automate for Office 365 licence allows
# about 6,000 actions per 24 hours, SHARED with every other flow. R13's hourly
# 200-file pages (about 9,000-10,600 actions each) exhausted it, throttled all
# flows, and left a 23-hour run that was cancelled while holding the lock.
# R14 runs once nightly with 50 files (about 2,300-2,800 actions), leaving
# roughly half the daily allowance for Live Intake, Procurement, and Reporting.
$backfillRecurrenceFrequency = "Day"
$backfillRecurrenceInterval = 1
$backfillTimeZone = "Central Standard Time"
$backfillRunHourLocal = 2

# Lock recovery. The control-row lock stores "<run name>|<claimed UTC>".
# A lock older than the expiry is treated as abandoned (for example, a
# cancelled run) and may be taken over by the next run with an ETag claim.
# Each file first checks the run deadline, so a slow or throttled run stops
# writing long before its lock can expire. A legacy R13 lock without a
# timestamp is treated as abandoned.
$backfillLockExpiryHours = 12
$backfillRunDeadlineMinutes = 180

if ($backfillRecurrenceFrequency -notin @("Hour", "Day")) {
    throw "CONTRACT: Backfill recurrence must be Hour or Day."
}
if ($backfillRecurrenceInterval -lt 1) {
    throw "CONTRACT: Backfill recurrence interval must be at least 1."
}
if ($backfillRunDeadlineMinutes -lt 30 -or
    $backfillRunDeadlineMinutes * 2 -gt $backfillLockExpiryHours * 60) {
    throw "CONTRACT: Run deadline must be at least 30 minutes and at most half the lock expiry."
}

# Overlap guards against delayed SharePoint indexing and a missed run.
# Reprocessing the overlap is safe because discovery is idempotent.
$reconWindowOverlapHours = 2

# Sized to the shared daily action allowance; see the cadence notes above.
$backfillBatchSize = 50

if ($backfillBatchSize -lt 1 -or $backfillBatchSize -gt 1000) {
    throw "CONTRACT: Backfill page size must be between 1 and 1000."
}

if ($backfillCheckpointListTitle -notmatch '^[A-Za-z0-9 _-]+$') {
    throw "CONTRACT: Control-list title must contain only letters, digits, spaces, underscores, or hyphens."
}

# Stale PROCESSING work may be reclaimed only after a real threshold.
$queueStaleMinutes = 60
$maxQueueAttempts = 5

if ($reconWindowOverlapHours -lt 2) {
    throw "CONTRACT: Hourly reconciliation requires at least a 2-hour overlap."
}

Write-Host ""
Write-Host "Flow 2 policy:" -ForegroundColor Cyan
Write-Host ("  Deployment phase = " + $deploymentPhase)
Write-Host ("  Active trigger mode = " + $activeTriggerMode)
Write-Host ("  DISCOVERY safety recurrence = every $recurrenceInterval $recurrenceFrequency")
if ($resumableBackfillEnabled) {
    Write-Host ("  Backfill package recurrence = every $backfillRecurrenceInterval $backfillRecurrenceFrequency")
}
Write-Host "  Trigger concurrency = OFF (manual test compatible)"
Write-Host "  Classification processing = BULK SELECT (no per-file loop)"
Write-Host ("  Repair pilot limit = " + $repairPilotRecordLimit + " SI Projects records")
Write-Host ("  Window overlap = $reconWindowOverlapHours hours")
Write-Host ("  Backfill batch size = $backfillBatchSize items")
Write-Host ("  Queue stale threshold = $queueStaleMinutes minutes")
Write-Host ("  Max queue attempts = $maxQueueAttempts")
Write-Host (
    "  Write authority = " +
    $(if ($reconDiscoveryReadOnly) {
        "READ-ONLY DISCOVERY"
    }
    else {
        "CREATE MISSING ONLY"
    })
)
Write-Host ("  Reconciliation queue required = " + $reconQueueRequired)

# ============================================================
# CANONICAL IDENTITY CONTRACT (SHARED WITH FLOW 1)
# ============================================================
# Flow 2 MUST produce byte-identical keys to Flow 1 for the same source
# item, or reconciliation will create duplicate business records.
#
# Flow 1 live intake produces, for SI Projects:
#   SI_PROJECTS|600000_PROJECTS|<SharePoint library item ID>
#
# SI&A Bids uses one namespace per resolved library because a SharePoint item
# ID is unique only within its own library:
#   SIA_BIDS|SIA_PROJECTS|<SharePoint library item ID>
#   SIA_BIDS|AMS|<SharePoint library item ID>
#
# Event key format for both sources:
#   <SourceRecordKey>|v=<version-or-NA>|m=<modified>

$flow1SourceRecordKeyScope = "SI_PROJECTS|600000_PROJECTS|"
$siaSourceRecordKeyScope = "SIA_BIDS|SIA_PROJECTS|"
$amsSourceRecordKeyScope = "SIA_BIDS|AMS|"

function New-SourceRecordKeyExpression {

    param(
        [Parameter(Mandatory = $true)]
        [string]$ScopePrefix,

        # Power Automate expression (no leading @) that yields the
        # SharePoint library item ID for the current reconciled item.
        [Parameter(Mandatory = $true)]
        [string]$ItemIdExpression
    )

    if ($ScopePrefix -notmatch '\|$') {
        throw "Source record key scope must end with a pipe separator."
    }

    if ($ItemIdExpression.StartsWith("@")) {
        throw "Pass the item ID as a bare expression without a leading @."
    }

    return "@if(empty($ItemIdExpression),'',concat('$ScopePrefix',string($ItemIdExpression)))"
}

function New-SourceEventKeyExpression {

    param(
        # Expression yielding the already-computed Source Record Key.
        [Parameter(Mandatory = $true)]
        [string]$RecordKeyExpression,

        [Parameter(Mandatory = $true)]
        [string]$VersionExpression,

        [Parameter(Mandatory = $true)]
        [string]$ModifiedExpression
    )

    foreach ($expression in @($RecordKeyExpression, $VersionExpression, $ModifiedExpression)) {
        if ($expression.StartsWith("@")) {
            throw "Pass identity components as bare expressions without a leading @."
        }
    }

    return "@if(empty($RecordKeyExpression),''," +
        "concat($RecordKeyExpression," +
        "'|v=',if(empty($VersionExpression),'NA',$VersionExpression)," +
        "'|m=',string($ModifiedExpression)))"
}

# Compatibility guard: the SI Projects scope token must not drift from the
# value Flow 1 already persisted, or existing records become unreachable.
$siProjectsProbeKey =
    New-SourceRecordKeyExpression `
        $flow1SourceRecordKeyScope `
        "outputs('Source_Item_ID')"

if ($siProjectsProbeKey -notmatch [regex]::Escape("SI_PROJECTS|600000_PROJECTS|")) {
    throw "REGRESSION: SI Projects record-key scope no longer matches Flow 1."
}

if ($flow1SourceRecordKeyScope -eq $siaSourceRecordKeyScope) {
    throw "REGRESSION: SI&A Bids must not share the SI Projects key namespace."
}

if (
    $amsSourceRecordKeyScope -eq $siaSourceRecordKeyScope -or
    $amsSourceRecordKeyScope -eq $flow1SourceRecordKeyScope
) {
    throw "REGRESSION: AMS must use its own SharePoint library key namespace."
}

# ============================================================
# SOURCE SCOPE DEFINITIONS
# ============================================================
# Root paths were confirmed from user-provided SharePoint browser evidence.
# Power Automate resolves each source with the member's existing SharePoint
# connection, site URL, and library display-name selector. A GUID is an
# optional deployment override, not a discovery prerequisite.

$reconSourceScopes = @(
    [pscustomobject]@{
        ScopeToken = "SI_PROJECTS_600000"
        SiteUrl = "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects"
        LibraryDisplayName = "600000 Projects"
        RecordKeyScope = $flow1SourceRecordKeyScope
        SourceSystem = "Systems Integration Projects"
        ApprovedRoots = @("600000 Projects")
        LibraryId = ""
        ResolutionMode = "DESIGNER_SELECTOR"
    },
    [pscustomobject]@{
        ScopeToken = "SIA_BIDS_SIA_PROJECTS"
        SiteUrl = "https://nesscogroup.sharepoint.com/sites/SIABids"
        LibraryDisplayName = "SIA Projects"
        RecordKeyScope = $siaSourceRecordKeyScope
        SourceSystem = "SIA Bids"
        ApprovedRoots = @("SIA Projects/SI&A")
        LibraryId = ""
        ResolutionMode = "DESIGNER_SELECTOR"
    },
    [pscustomobject]@{
        ScopeToken = "SIA_BIDS_AMS"
        SiteUrl = "https://nesscogroup.sharepoint.com/sites/SIABids"
        LibraryDisplayName = "AMS"
        RecordKeyScope = $amsSourceRecordKeyScope
        SourceSystem = "SIA Bids"
        ApprovedRoots = @("After Market Sales/US-AMS")
        LibraryId = ""
        ResolutionMode = "DESIGNER_SELECTOR"
    }
)

function Get-ReconLibraryReference {

    param(
        [Parameter(Mandatory = $true)]
        [pscustomobject]$Scope
    )

    if (
        -not [string]::IsNullOrWhiteSpace($Scope.LibraryId) -and
        $Scope.LibraryId -notmatch
            '^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$'
    ) {
        throw (
            "CONTRACT: Optional library GUID is invalid for " +
            $Scope.ScopeToken +
            ". Leave it empty to use the Power Automate selector."
        )
    }

    if (-not [string]::IsNullOrWhiteSpace($Scope.LibraryId)) {
        return [pscustomobject]@{
            Mode = "VERIFIED_GUID"
            Value = $Scope.LibraryId
        }
    }

    if ([string]::IsNullOrWhiteSpace($Scope.LibraryDisplayName)) {
        throw (
            "CONTRACT: Designer resolution requires a library display name for " +
            $Scope.ScopeToken +
            "."
        )
    }

    return [pscustomobject]@{
        Mode = "DESIGNER_SELECTOR"
        Value = $Scope.LibraryDisplayName
    }
}

Write-Host ""
Write-Host "Approved Flow 2 source scopes:" -ForegroundColor Yellow

foreach ($scope in $reconSourceScopes) {

    Write-Host ("  " + $scope.ScopeToken)
    Write-Host ("    Site: " + $scope.SiteUrl)
    Write-Host ("    Library: " + $scope.LibraryDisplayName)
    Write-Host ("    Record key scope: " + $scope.RecordKeyScope)

    $libraryReference =
        Get-ReconLibraryReference $scope

    Write-Host (
        "    Resolution: {0} -> {1}" -f `
            $libraryReference.Mode, `
            $libraryReference.Value
    )

    foreach ($root in $scope.ApprovedRoots) {
        Write-Host ("    Approved root: " + $root)
    }
}

# ============================================================
# SI&A BID FOLDER / TEMPLATE SCHEMA
# ============================================================
# Evidence boundary:
# - Root paths were observed in SharePoint.
# - The project template below was mapped from ZIP entry names only.
# - No ZIP member was extracted or opened.
# - This is a path/template contract, NOT proof of SharePoint internal
#   field names, connector output, permissions, or workbook cell schemas.

$siaBidProjectFolderPattern =
    '^\d{2}-\d{4}\s+-\s+.+$'

$siaBidObservedFileExtensions =
    @(".xlsx", ".docx", ".msg")

$siaBidStageSchema = @(
    [pscustomobject]@{
        Code = "00"
        Folder = "00 Admin & Control"
        AccessClass = "STANDARD"
        Children = @(
            "00.1 Responsibility Matrix",
            "00.2 Contacts & Kick-off Notes"
        )
        Templates = @(
            "[ProjNo]_Bid Programme.xlsx",
            "[ProjNo]_Responsibility Matrix (RACI).xlsx",
            "[ProjNo]_Contacts & Portal Register.xlsx",
            "[ProjNo]_Kick-off Notes.docx"
        )
    },
    [pscustomobject]@{
        Code = "01"
        Folder = "01 Client Enquiry"
        AccessClass = "STANDARD"
        Children = @(
            "01.1 Original Package (read-only)",
            "01.2 Tender Bulletins (TB)",
            "01.3 Client Correspondence"
        )
        Templates = @(
            "[ProjNo]_Tender Bulletin Register.xlsx"
        )
    },
    [pscustomobject]@{
        Code = "02"
        Folder = "02 NDA, PQQ & Registration"
        AccessClass = "STANDARD"
        Children = @(
            "02.1 NDA",
            "02.2 Pre-Qualification Questionnaire",
            "02.3 Vendor & Project Registration"
        )
        Templates = @()
    },
    [pscustomobject]@{
        Code = "03"
        Folder = "03 Approvals"
        AccessClass = "STANDARD"
        Children = @(
            "03.1 Bid-No-Bid",
            "03.2 Internal Reviews",
            "03.3 Commercial Approval",
            "03.4 Submission Approval"
        )
        Templates = @(
            "[ProjNo]_Bid-No-Bid Form.xlsx"
        )
    },
    [pscustomobject]@{
        Code = "04"
        Folder = "04 Clarifications"
        AccessClass = "STANDARD"
        Children = @(
            "04.1 Pre-Bid",
            "04.2 Post-Bid"
        )
        Templates = @(
            "[ProjNo]_Pre-Bid Clarification Register.xlsx",
            "[ProjNo]_Post-Bid Clarification Register.xlsx"
        )
    },
    [pscustomobject]@{
        Code = "05"
        Folder = "05 Technical"
        AccessClass = "STANDARD"
        Children = @(
            "05.1 Basis of Bid",
            "05.2 Compliance Matrix",
            "05.3 Assumptions, Exclusions & Technical Deviations",
            "05.4 Technical Bid (Working Space)",
            "05.5 Superseded"
        )
        Templates = @()
    },
    [pscustomobject]@{
        Code = "06"
        Folder = "06 Vendors"
        AccessClass = "MIXED"
        Children = @(
            "06.1 RFQs Issued",
            "06.2 Quotations Received (restricted)",
            "06.3 Evaluations (restricted)"
        )
        Templates = @(
            "[ProjNo]_Vendor RFQ Tracker.xlsx"
        )
    },
    [pscustomobject]@{
        Code = "07"
        Folder = "07 Commercial (restricted)"
        AccessClass = "RESTRICTED"
        Children = @(
            "07.1 T&Cs Review",
            "07.2 Commercial Deviations",
            "07.3 Cost Build-up & Bid Summary",
            "07.4 Commercial Bid (Working Space)",
            "07.5 Superseded"
        )
        Templates = @(
            "[ProjNo]_Bid Summary.xlsx"
        )
    },
    [pscustomobject]@{
        Code = "08"
        Folder = "08 Submission (restricted)"
        AccessClass = "RESTRICTED"
        Children = @(
            "08.1 Rev00_YYYY-MM-DD",
            "08.2 Rev01_YYYY-MM-DD (as required)"
        )
        Templates = @()
    },
    [pscustomobject]@{
        Code = "09"
        Folder = "09 Bid Outcome"
        AccessClass = "STANDARD"
        Children = @(
            "09.1 PO-LOI or Regret Letter",
            "09.2 Handover Pack",
            "09.3 Lessons Learned"
        )
        Templates = @(
            "[ProjNo]_Lessons Learned.docx"
        )
    }
)

# The observed 08.2 revision folder repeats 08.1.x child numbering.
# Preserve what exists in SharePoint; do not silently rename or normalize it.
$siaBidSubmissionLeafSchema = @(
    "08.1.1 Technical Bid",
    "08.1.2 Commercial Bid",
    "08.1.3 Techno-Commercial Bid",
    "08.1.4 Submission Receipt"
)

$expectedSiaBidStageCodes =
    0..9 |
    ForEach-Object {
        $_.ToString("00")
    }

$actualSiaBidStageCodes =
    @($siaBidStageSchema | ForEach-Object { $_.Code })

if (
    (Compare-Object `
        $expectedSiaBidStageCodes `
        $actualSiaBidStageCodes)
) {
    throw "REGRESSION: SI&A bid stage schema must contain stages 00 through 09 exactly once."
}

if (
    @($actualSiaBidStageCodes | Select-Object -Unique).Count -ne
    $actualSiaBidStageCodes.Count
) {
    throw "REGRESSION: SI&A bid stage schema contains a duplicate stage code."
}

$restrictedSiaBidStageCodes =
    @(
        $siaBidStageSchema |
        Where-Object {
            $_.AccessClass -eq "RESTRICTED"
        } |
        ForEach-Object {
            $_.Code
        }
    )

if (
    $restrictedSiaBidStageCodes -notcontains "07" -or
    $restrictedSiaBidStageCodes -notcontains "08"
) {
    throw "REGRESSION: SI&A Commercial and Submission stages must remain permission-sensitive."
}

Write-Host ""
Write-Host "Observed SI&A bid folder/template schema:" -ForegroundColor Cyan
Write-Host ("  Project folder pattern: " + $siaBidProjectFolderPattern)
Write-Host ("  Observed file extensions: " + ($siaBidObservedFileExtensions -join ", "))

foreach ($stage in $siaBidStageSchema) {
    Write-Host (
        "  {0} [{1}] - {2} child folders; {3} named templates" -f `
            $stage.Folder, `
            $stage.AccessClass, `
            $stage.Children.Count, `
            $stage.Templates.Count
    )
}

# ============================================================
# ERP RECONCILIATION QUEUE SCHEMA CONTRACT
# ============================================================
# Proposed HOU ERP control list for REPAIR only. DISCOVERY does not create,
# read, or require this list.

$reconQueueSchemaContract = @(
    [pscustomobject]@{ InternalName = "Title"; CompatibleType = "Single line text"; CreateSupplied = "YES"; Unique = "YES" },
    [pscustomobject]@{ InternalName = "SourceScope"; CompatibleType = "Single line text or compatible Choice"; CreateSupplied = "YES"; Unique = "NO" },
    [pscustomobject]@{ InternalName = "Mode"; CompatibleType = "Single line text or compatible Choice"; CreateSupplied = "YES"; Unique = "NO" },
    [pscustomobject]@{ InternalName = "RootPath"; CompatibleType = "Single line or multiple lines of text"; CreateSupplied = "YES"; Unique = "NO" },
    [pscustomobject]@{ InternalName = "Status"; CompatibleType = "Single line text or compatible Choice"; CreateSupplied = "YES"; Unique = "NO" },
    [pscustomobject]@{ InternalName = "WindowStartUTC"; CompatibleType = "Date and Time"; CreateSupplied = "NO"; Unique = "NO" },
    [pscustomobject]@{ InternalName = "WindowEndUTC"; CompatibleType = "Date and Time"; CreateSupplied = "NO"; Unique = "NO" },
    [pscustomobject]@{ InternalName = "LastItemID"; CompatibleType = "Number"; CreateSupplied = "YES"; Unique = "NO" },
    [pscustomobject]@{ InternalName = "MaxItemID"; CompatibleType = "Number"; CreateSupplied = "NO"; Unique = "NO" },
    [pscustomobject]@{ InternalName = "AttemptCount"; CompatibleType = "Number"; CreateSupplied = "YES"; Unique = "NO" },
    [pscustomobject]@{ InternalName = "NextAttemptUTC"; CompatibleType = "Date and Time"; CreateSupplied = "NO"; Unique = "NO" },
    [pscustomobject]@{ InternalName = "StartedUTC"; CompatibleType = "Date and Time"; CreateSupplied = "NO"; Unique = "NO" },
    [pscustomobject]@{ InternalName = "CompletedUTC"; CompatibleType = "Date and Time"; CreateSupplied = "NO"; Unique = "NO" },
    [pscustomobject]@{ InternalName = "LastError"; CompatibleType = "Multiple lines of text"; CreateSupplied = "NO"; Unique = "NO" }
)

function Write-ReconSchemaContract {

    param(
        [string]$ListName,
        [object[]]$Contract
    )

    Write-Host ""
    Write-Host ("Schema contract: " + $ListName) -ForegroundColor Yellow
    Write-Host "  InternalName | CompatibleType | CreateSupplied | Unique"

    foreach ($field in $Contract) {
        Write-Host (
            "  {0} | {1} | {2} | {3}" -f `
                $field.InternalName, `
                $field.CompatibleType, `
                $field.CreateSupplied, `
                $field.Unique
        )
    }
}

if ($reconQueueRequired) {
    Write-ReconSchemaContract `
        "ERP Reconciliation Queue" `
        $reconQueueSchemaContract
}
else {
    Write-Host ""
    Write-Host "ERP Reconciliation Queue: DEFERRED IN DISCOVERY" -ForegroundColor Green
}

$reconQueueStatuses = @("PENDING", "PROCESSING", "COMPLETE", "FAILED")
$reconQueueModes = @("HOURLY", "BACKFILL")
$reconIngestionModes = @("RECONCILIATION", "BACKFILL")

Write-Host ""
if ($reconQueueRequired) {
    Write-Host ("Queue Status values: " + ($reconQueueStatuses -join ", "))
    Write-Host ("Queue Mode values: " + ($reconQueueModes -join ", "))
    Write-Host ("IngestionMode values written by Flow 2: " + ($reconIngestionModes -join ", "))
    Write-Host ""
    Write-Host "Flow 2 must not write IngestionMode = LIVE. That value belongs to Flow 1." -ForegroundColor Yellow
}

if ($reconIngestionModes -contains "LIVE") {
    throw "CONTRACT: Flow 2 must not claim the LIVE ingestion mode."
}

# ============================================================
# WORK-UNIT KEY CONTRACT
# ============================================================
# The queue Title must be deterministic so a duplicate coordinator run
# collides on the unique constraint instead of creating parallel work.

function New-ReconWorkUnitKey {

    param(
        [Parameter(Mandatory = $true)]
        [ValidateSet("HOURLY", "BACKFILL")]
        [string]$Mode,

        [Parameter(Mandatory = $true)]
        [string]$ScopeToken,

        [Parameter(Mandatory = $true)]
        [string]$RootPath,

        [string]$WindowStartUtc = "",
        [string]$WindowEndUtc = ""
    )

    if ([string]::IsNullOrWhiteSpace($ScopeToken)) {
        throw "Work-unit key requires a source scope token."
    }

    if ([string]::IsNullOrWhiteSpace($RootPath)) {
        throw "Work-unit key requires a verified root path."
    }

    $normalizedRoot =
        $RootPath.Trim().Trim("/").ToUpperInvariant().Replace(" ", "_")

    if ($Mode -eq "HOURLY") {

        if (
            [string]::IsNullOrWhiteSpace($WindowStartUtc) -or
            [string]::IsNullOrWhiteSpace($WindowEndUtc)
        ) {
            throw "HOURLY work units require an explicit, fixed UTC window."
        }

        return "HOURLY|$ScopeToken|$normalizedRoot|$WindowStartUtc|$WindowEndUtc"
    }

    return "BACKFILL|$ScopeToken|$normalizedRoot"
}

# Self-check the key contract before anything is deployed.
$probeHourlyKey =
    New-ReconWorkUnitKey `
        -Mode "HOURLY" `
        -ScopeToken "SI_PROJECTS_600000" `
        -RootPath "600000 Projects" `
        -WindowStartUtc "2026-10-13T14:00:00Z" `
        -WindowEndUtc "2026-10-13T16:00:00Z"

$probeBackfillKey =
    New-ReconWorkUnitKey `
        -Mode "BACKFILL" `
        -ScopeToken "SIA_BIDS_SIA_PROJECTS" `
        -RootPath "SIA Projects/SI&A"

if ($probeHourlyKey -eq $probeBackfillKey) {
    throw "REGRESSION: Hourly and backfill work units must not share a key."
}

if ($reconQueueRequired) {
    Write-Host ""
    Write-Host "Work-unit key examples:" -ForegroundColor Cyan
    Write-Host ("  " + $probeHourlyKey)
    Write-Host ("  " + $probeBackfillKey)
}
else {
    Write-Host ""
    Write-Host "Queue work-unit keys: SELF-CHECKED BUT DEFERRED FOR THIS PHASE" -ForegroundColor Green
}

# ============================================================
# PER-ITEM DECISION CONTRACT
# ============================================================
# The active decision contract depends on deployment phase. DISCOVERY has no
# target connector actions and reports only through Power Automate run output.

if ($reconDiscoveryReadOnly) {
    $reconItemDecisionOrder = @(
        "VALIDATE_SOURCE_IDENTITY",
        "BUILD_SOURCE_RECORD_KEY",
        "BUILD_SOURCE_EVENT_KEY",
        "CLASSIFY_SOURCE_PATH_AND_FILE",
        "CAPTURE_DISCOVERY_RESULT_IN_RUN_OUTPUT",
        "SUMMARIZE_DISCOVERY_COUNTS"
    )
}
elseif ($deploymentPhase -eq "REPAIR_PILOT") {
    $reconItemDecisionOrder = @(
        "VERIFY_UNIQUE_KEYS_AND_RECONCILIATION_CHOICES",
        "SELECT_UP_TO_${repairPilotRecordLimit}_SI_PROJECTS_RECORDS",
        "FIND_EXISTING_INTAKE_EVENT",
        "FIND_OR_CREATE_MISSING_PROJECT",
        "REFETCH_AND_VALIDATE_PROJECT_IDENTITY",
        "FIND_OR_CREATE_MISSING_SOURCE_DOCUMENT",
        "REFETCH_AND_VALIDATE_SOURCE_DOCUMENT_IDENTITY",
        "FIND_OR_CREATE_MISSING_REQUISITION_WHEN_UNAMBIGUOUS",
        "FIND_OR_CREATE_MISSING_INTAKE_EVENT_LAST",
        "REFETCH_AND_VALIDATE_INTAKE_EVENT_IDENTITY"
    )
}
else {
    $reconItemDecisionOrder = @(
        "VALIDATE_SOURCE_IDENTITY",
        "BUILD_SOURCE_RECORD_KEY",
        "BUILD_SOURCE_EVENT_KEY",
        "FIND_EXISTING_INTAKE_EVENT",
        "FIND_EXISTING_SOURCE_DOCUMENT",
        "SKIP_WHEN_EVENT_ALREADY_COVERED",
        "CREATE_MISSING_SOURCE_DOCUMENT",
        "CREATE_MISSING_PROJECT_WHEN_UNAMBIGUOUS",
        "CREATE_MISSING_REQUISITION_WHEN_UNAMBIGUOUS",
        "CREATE_MISSING_INTAKE_EVENT",
        "LOG_DISCREPANCY_WITHOUT_UPDATING",
        "CHECKPOINT_QUEUE_ITEM"
    )
}

foreach ($decision in $reconItemDecisionOrder) {
    if ($decision -match "UPDATE_EXISTING|DELETE_") {
        throw "CONTRACT: Create-only reconciliation cannot update or delete records."
    }
}

if (
    $deploymentPhase -eq "REPAIR" -and
    $reconItemDecisionOrder[-1] -ne "CHECKPOINT_QUEUE_ITEM"
) {
    throw "CONTRACT: Queue checkpoint must be the final per-item decision."
}

if (
    $deploymentPhase -eq "REPAIR" -and
    [array]::IndexOf($reconItemDecisionOrder, "FIND_EXISTING_INTAKE_EVENT") -gt
    [array]::IndexOf($reconItemDecisionOrder, "CREATE_MISSING_INTAKE_EVENT")
) {
    throw "CONTRACT: Existing-event lookup must precede any create."
}

if (
    $reconDiscoveryReadOnly -and
    @(
        $reconItemDecisionOrder |
        Where-Object {
            $_ -match "CREATE_|UPDATE_|DELETE_|CHECKPOINT_"
        }
    ).Count -gt 0
) {
    throw "CONTRACT: DISCOVERY decision order contains a write operation."
}

Write-Host ""
Write-Host ("Per-item " + $deploymentPhase + " decision order:") -ForegroundColor Cyan

foreach ($decision in $reconItemDecisionOrder) {
    Write-Host ("  " + $decision)
}

# ============================================================
# REQUIRED LIVE EVIDENCE BEFORE PACKAGE GENERATION
# ============================================================
# Flow 2 coexists with Flow 1 without a shared concurrency lock.
# Safety depends entirely on verified SharePoint unique constraints
# and verified source-connector behavior.

$reconRequiredUniqueConstraints = @(
    "ERP Projects -> ProjectNumber",
    "ERP Requisitions -> Title",
    "ERP Source Documents -> Title (Source Record Key)",
    "ERP Intake Log -> Title (Source Event Key)",
    "ERP Reconciliation Queue -> Title (work-unit key)"
)

if ($deploymentPhase -eq "REPAIR") {
    Write-Host ""
    Write-Host "Required unique constraints for safe Flow 1 / Flow 2 coexistence:" -ForegroundColor Yellow

    foreach ($constraint in $reconRequiredUniqueConstraints) {
        Write-Host ("  " + $constraint)
    }
}
elseif ($deploymentPhase -eq "REPAIR_PILOT") {
    Write-Host ""
    Write-Host "Target unique constraints and IngestionMode (Text or exact RECONCILIATION choice): VERIFIED AT RUNTIME BEFORE WRITES" -ForegroundColor Yellow
}
else {
    Write-Host ""
    Write-Host "Target unique constraints: NOT REQUIRED BY READ-ONLY DISCOVERY" -ForegroundColor Green
}

$discoveryRuntimeChecks = @(
    "Power Automate designer resolves each site and library by display name",
    "Member connection can list files in each approved non-restricted root",
    "Connector output contains ID, path, filename, Modified, folder flag, and version or equivalent",
    "One controlled sample from each source produces the expected record and event keys"
)

if ($reconDiscoveryReadOnly) {
    $discoveryRuntimeChecks +=
        "No SharePoint create, update, delete, or HTTP write action exists"
}
elseif ($deploymentPhase -eq "REPAIR_PILOT") {
    $discoveryRuntimeChecks += @(
        "All four unique-key constraints pass the automated preflight",
        "Both IngestionMode fields accept RECONCILIATION (Text or exact Choice)",
        "Exactly one sequential loop processes no more than $repairPilotRecordLimit SI Projects records",
        "No update or delete action exists"
    )
}

$repairBlockedEvidence = @(
    "Verified ERP Reconciliation Queue list or an approved durable checkpoint alternative",
    "Verified queue internal names/types/Choice values and unique work-unit key",
    "Confirmed connector filter/order support by ID and Modified for each library",
    "Confirmed inventory volume and throttling limits per library",
    "Confirmed Flow 2 connection account access to restricted SI&A paths",
    "Confirmed target unique constraints and create permissions",
    "Confirmed IngestionMode accepts RECONCILIATION and BACKFILL"
)

Write-Host ""
Write-Host "Flow 2 contract self-checks: PASS" -ForegroundColor Green
Write-Host ""
Write-Host "$deploymentPhase configuration uses verified source selectors and target list IDs." -ForegroundColor Green
Write-Host ""
Write-Host "Runtime checks for the first controlled $deploymentPhase run:" -ForegroundColor Yellow

foreach ($item in $discoveryRuntimeChecks) {
    Write-Host ("  CHECK: " + $item) -ForegroundColor Yellow
}

Write-Host ""
Write-Host "REPAIR remains disabled until these items are verified:" -ForegroundColor Yellow

foreach ($item in $repairBlockedEvidence) {
    Write-Host ("  BLOCKED: " + $item) -ForegroundColor Yellow
}

# ============================================================
# DISCOVERY DEFINITION BUILD
# ============================================================
# The builder always emits a definition JSON and remodels a verified starter
# package when supplied. Source actions use the member's resolved designer
# selections; no GUID is fabricated and no target write action is emitted.

# Mirrors the ordered first-match rules in Live Intake v1.0.8.
$flow1ClassificationRules = @(
    [pscustomobject]@{ Family = "PURCHASE_ORDER"; Reason = "Matched purchase-order naming pattern"; FileContains = @("purchase order", "po request", " - po - ", "-po-"); FileStarts = @("po4", "po "); Tokens = @(); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "PURCHASE_REQUISITION"; Reason = "Matched purchase-requisition naming pattern"; FileContains = @("purchase requisition", "prq", "pr form", " - pr - ", "-pr-", " pr for ", "new pr form"); FileStarts = @("pr ", "prq ", "copy of pr "); Tokens = @(); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "RFQ"; Reason = "Matched request-for-quotation filename"; FileContains = @("request for quotation", "request for quote"); FileStarts = @(); Tokens = @("rfq"); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "QUOTATION"; Reason = "Matched supplier quotation filename"; FileContains = @("quotation", "quote", "nessco_qt-", "nessco_qt_", " qt0", " qt2"); FileStarts = @("qt0", "qt2", "q-"); Tokens = @(); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "BOM_MTO"; Reason = "Matched BOM/MTO/material-take-off context"; FileContains = @("bill of material", "material take off", "material take-off"); FileStarts = @(); Tokens = @("bom", "mto"); PathContains = @("/boms/"); Extra = "" },
    [pscustomobject]@{ Family = "TBE"; Reason = "Matched technical bid evaluation"; FileContains = @("technical bid evaluation"); FileStarts = @(); Tokens = @("tbe"); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "REVIEW_COMMENTS"; Reason = "Matched document review comments or comments-response sheet"; FileContains = @("reviewcomments", "review comments", "comments response", "comment response"); FileStarts = @(); Tokens = @("crs"); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "DOCUMENT_REGISTER"; Reason = "Matched supplier document register"; FileContains = @("supplier document register"); FileStarts = @(); Tokens = @("sdr", "smdr"); PathContains = @("/_supplier document register (sdr)/"); Extra = "" },
    [pscustomobject]@{ Family = "TRANSMITTAL"; Reason = "Matched transmittal cover-sheet filename"; FileContains = @("transmittal"); FileStarts = @(); Tokens = @("trn"); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "CLARIFICATION_RFI_TQ"; Reason = "Matched clarification/RFI/TQ/exception record"; FileContains = @("clarification", "exceptions", "pre&post bid", "prepost bid"); FileStarts = @(); Tokens = @("rfi", "tq"); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "BID_PROPOSAL"; Reason = "Matched bid/proposal/commercial submission"; FileContains = @("commercial bid form", "proposal approval", "proposal", "tender", " bid "); FileStarts = @(); Tokens = @(); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "COMPARISON_EVALUATION"; Reason = "Matched comparison/evaluation record"; FileContains = @("comparison", "comparrison", "evaluation"); FileStarts = @(); Tokens = @(); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "PROCUREMENT_STATUS_PROGRESS"; Reason = "Matched procurement-status/vendor-progress record"; FileContains = @("procurement status", "vendor progress", "expediting"); FileStarts = @(); Tokens = @(); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "WORK_ORDER"; Reason = "Matched work-order naming pattern"; FileContains = @("work order"); FileStarts = @(); Tokens = @("wo"); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "SERVICE_REPORT"; Reason = "Matched service-report record"; FileContains = @("service report", "field service report"); FileStarts = @(); Tokens = @("fsr"); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "SERVICE_REQUEST_CALLOUT"; Reason = "Matched service request/callout/site-support record"; FileContains = @("service request", "callout", "call out", "site support", "onsite support"); FileStarts = @(); Tokens = @(); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "TEST_FAT_SAT"; Reason = "Matched FAT/SAT/test record using bounded tokens"; FileContains = @("factory acceptance test", "site acceptance test", "test procedure", "test protocol"); FileStarts = @(); Tokens = @("fat", "sat"); PathContains = @("/fat procedures/"); Extra = "" },
    [pscustomobject]@{ Family = "DATASHEET"; Reason = "Matched equipment datasheet"; FileContains = @("datasheet", "data sheet"); FileStarts = @(); Tokens = @(); PathContains = @("/equipment datasheets/"); Extra = "" },
    [pscustomobject]@{ Family = "MANUAL_IOM"; Reason = "Matched manual/IOM record"; FileContains = @("manual"); FileStarts = @(); Tokens = @("iom"); PathContains = @("/ioms/"); Extra = "" },
    [pscustomobject]@{ Family = "SDRL_SDDR_SUBMITTAL"; Reason = "Matched SDRL/SDDR/submittal record"; FileContains = @("submittal"); FileStarts = @(); Tokens = @("sdrl", "sddr"); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "DRAWING"; Reason = "Matched drawing/layout record"; FileContains = @("drawing", "layout"); FileStarts = @(); Tokens = @("dwg"); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "WORKPACK"; Reason = "Matched workpack filename (not proof of an issued work order)"; FileContains = @("workpack", "work pack"); FileStarts = @(); Tokens = @(); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "CHANGE_ORDER"; Reason = "Matched change/variation record"; FileContains = @("change order", "change request", "variation"); FileStarts = @(); Tokens = @(); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "RECEIVING"; Reason = "Matched goods-received or delivery evidence; quantities require extraction"; FileContains = @("goods received", "goods receipt", "packing slip", "delivery note", "proof of delivery"); FileStarts = @(); Tokens = @("grn"); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "SHIPPING"; Reason = "Matched shipping or dispatch evidence (not proof of receipt)"; FileContains = @("packing list", "bill of lading", "waybill", "shipment", "shipping"); FileStarts = @(); Tokens = @(); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "EXPENSE_SUPPORT"; Reason = "Matched expense or receipt evidence; no amount or paid status inferred"; FileContains = @("expense report", "combined receipts", "hotel charges"); FileStarts = @(); Tokens = @(); PathContains = @(); Extra = "and(contains(outputs('Source_Path_Lower'),'/commercial/invoicing/'),or(contains(outputs('Source_Path_Lower'),' expenses'),contains(outputs('Source_File_Name_Lower'),'receipt')))" },
    [pscustomobject]@{ Family = "CREDIT_NOTE"; Reason = "Matched credit note or credit request; approval and amount not inferred"; FileContains = @("credit note", "credit request"); FileStarts = @(); Tokens = @(); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "INVOICE"; Reason = "Matched invoice record"; FileContains = @("invoice"); FileStarts = @(); Tokens = @(); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "CONTRACT"; Reason = "Matched commercial contract folder or contract filename"; FileContains = @("contract", "mutual nda"); FileStarts = @(); Tokens = @(); PathContains = @("/commercial/contract/"); Extra = "" },
    [pscustomobject]@{ Family = "AFE"; Reason = "Matched authorization-for-expenditure context; approval and spend not inferred"; FileContains = @(); FileStarts = @(); Tokens = @("afe"); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "SCHEDULE_MANPOWER"; Reason = "Matched schedule/manpower record"; FileContains = @("schedule", "manpower"); FileStarts = @(); Tokens = @(); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "CERTIFICATE_COMPLIANCE"; Reason = "Matched certificate/compliance record"; FileContains = @("certificate", "certification", "compliance"); FileStarts = @(); Tokens = @(); PathContains = @(); Extra = "" },
    [pscustomobject]@{ Family = "PHOTO_IMAGE"; Reason = "Image located in project Photos context"; FileContains = @(); FileStarts = @(); Tokens = @(); PathContains = @(); Extra = "and(equals(outputs('File_Type'),'IMAGE'),contains(outputs('Source_Path_Lower'),'/photos/'))" },
    [pscustomobject]@{ Family = "TRANSMITTAL_SUPPORT"; Reason = "File in a transmittal package; exact document type requires review"; FileContains = @(); FileStarts = @(); Tokens = @(); PathContains = @("/transmittals/", "/transmittal/", "/_transmittals/"); Extra = "" }
)

function New-ClassificationExpression {

    param(
        [Parameter(Mandatory = $true)]
        [object[]]$Rules,

        [Parameter(Mandatory = $true)]
        [ValidateSet("Family", "Reason")]
        [string]$Result,

        [string]$FileNameReference = "outputs('Source_File_Name_Lower')",

        [string]$FileTokensReference = "outputs('Source_File_Name_Tokens')",

        [string]$PathReference = "outputs('Source_Path_Lower')",

        [string]$FileTypeReference = "outputs('File_Type')"
    )

    $fallback =
        if ($Result -eq "Family") {
            "OTHER"
        }
        else {
            "No verified classifier rule matched"
        }

    $expression = "'$fallback'"

    for ($index = $Rules.Count - 1; $index -ge 0; $index--) {

        $rule = $Rules[$index]
        $conditions = @()

        foreach ($value in $rule.FileContains) {
            $conditions +=
                "contains($FileNameReference,'$value')"
        }

        foreach ($value in $rule.FileStarts) {
            $conditions +=
                "startsWith($FileNameReference,'$value')"
        }

        foreach ($value in $rule.Tokens) {
            $conditions +=
                "contains($FileTokensReference,' $value ')"
        }

        foreach ($value in $rule.PathContains) {
            $conditions +=
                "contains($PathReference,'$value')"
        }

        if (-not [string]::IsNullOrWhiteSpace($rule.Extra)) {
            $conditions +=
                $rule.Extra.
                    Replace(
                        "outputs('File_Type')",
                        $FileTypeReference
                    ).
                    Replace(
                        "outputs('Source_Path_Lower')",
                        $PathReference
                    ).
                    Replace(
                        "outputs('Source_File_Name_Lower')",
                        $FileNameReference
                    )
        }

        if ($conditions.Count -eq 0) {
            throw "Classifier rule $($rule.Family) has no conditions."
        }

        $condition =
            if ($conditions.Count -eq 1) {
                $conditions[0]
            }
            else {
                "or(" + ($conditions -join ",") + ")"
            }

        $value =
            if ($Result -eq "Family") {
                $rule.Family
            }
            else {
                $rule.Reason.Replace("'", "''")
            }

        $expression =
            "if($condition,'$value',$expression)"
    }

    return ("@" + $expression)
}

function New-RunAfter {

    param(
        [string]$ActionName,
        [string[]]$Statuses = @("Succeeded")
    )

    $result = [ordered]@{}

    if (-not [string]::IsNullOrWhiteSpace($ActionName)) {
        $result[$ActionName] = $Statuses
    }

    return $result
}

function New-Compose {

    param(
        $Value,
        [string]$After = ""
    )

    return [ordered]@{
        runAfter = New-RunAfter $After
        type     = "Compose"
        inputs   = $Value
    }
}

function New-SPGetItems {

    param(
        [string]$ListId,
        [string]$Filter,
        [int]$Top = 1,
        [string]$After = ""
    )

    $parameters = [ordered]@{
        dataset = $erpMaintenanceSite
        table   = $ListId
    }

    if (-not [string]::IsNullOrWhiteSpace($Filter)) {
        $parameters['$filter'] = $Filter
    }

    if ($Top -gt 0) {
        $parameters['$top'] = $Top
    }

    return [ordered]@{
        runAfter = New-RunAfter $After
        type     = "OpenApiConnection"

        inputs = [ordered]@{
            host = [ordered]@{
                apiId          = "/providers/Microsoft.PowerApps/apis/shared_sharepointonline"
                connectionName = "shared_sharepointonline"
                operationId    = "GetItems"
            }

            parameters     = $parameters
            authentication = "@parameters('$authentication')"
        }
    }
}

function New-SPHttpGet {

    param(
        [string]$Uri,
        [string]$After = "",
        [string]$Dataset = $erpMaintenanceSite
    )

    return [ordered]@{
        runAfter =
            New-RunAfter $After

        type =
            "OpenApiConnection"

        inputs =
            [ordered]@{
                host =
                    [ordered]@{
                        apiId =
                            "/providers/Microsoft.PowerApps/apis/shared_sharepointonline"

                        connectionName =
                            "shared_sharepointonline"

                        operationId =
                            "HttpRequest"
                    }

                parameters =
                    [ordered]@{
                        dataset =
                            $Dataset

                        "parameters/method" =
                            "GET"

                        "parameters/uri" =
                            $Uri

                        "parameters/headers" =
                            [ordered]@{
                                Accept =
                                    "application/json;odata=nometadata"
                            }
                    }

                authentication =
                    "@parameters('$authentication')"
            }
    }
}

function ConvertTo-PAFormValue {

    param(
        $Value,
        [string]$FieldName = ""
    )

    if ($null -eq $Value) {
        return ""
    }

    if ($Value -is [bool]) {
        return $(if ($Value) { "1" } else { "0" })
    }

    if (
        $Value -is [byte] -or
        $Value -is [sbyte] -or
        $Value -is [int16] -or
        $Value -is [uint16] -or
        $Value -is [int32] -or
        $Value -is [uint32] -or
        $Value -is [int64] -or
        $Value -is [uint64] -or
        $Value -is [single] -or
        $Value -is [double] -or
        $Value -is [decimal]
    ) {
        return [Convert]::ToString(
            $Value,
            [System.Globalization.CultureInfo]::InvariantCulture
        )
    }

    $textValue = [string]$Value

    if ($textValue.StartsWith("@")) {
        $dateFields = @(
            "FirstSeen",
            "LastSeen",
            "LastReplaySeen",
            "LastSourceSync",
            "SourceModified"
        )

        if ($dateFields -contains $FieldName) {
            return (
                "@formatDateTime(convertTimeZone(" +
                $textValue.Substring(1) +
                ",'UTC','Central Standard Time'),'M/d/yyyy h:mm tt')"
            )
        }

        return "@string(" + $textValue.Substring(1) + ")"
    }

    return $textValue
}

function New-SPValidateFormValues {

    param(
        [System.Collections.IDictionary]$Fields
    )

    $formValues = @()

    foreach ($key in $Fields.Keys) {
        $formValues += [ordered]@{
            FieldName  = [string]$key
            FieldValue = ConvertTo-PAFormValue $Fields[$key] ([string]$key)
        }
    }

    return $formValues
}

function New-SPHttpCreateItem {

    param(
        [string]$ListId,
        [string]$ListRootUrl,
        [System.Collections.IDictionary]$Fields,
        [string]$ActionTag,
        [string]$After = ""
    )

    if ([string]::IsNullOrWhiteSpace($ActionTag)) {
        throw "New-SPHttpCreateItem requires a unique ActionTag."
    }

    $bodyActionName = "Build_" + $ActionTag + "_Body"
    $requestActionName = "Send_" + $ActionTag + "_Request"
    $fieldErrorActionName = "Inspect_" + $ActionTag + "_Field_Errors"
    $validationActionName = "Validate_" + $ActionTag + "_Response"

    $payload = [ordered]@{
        listItemCreateInfo = [ordered]@{
            FolderPath = [ordered]@{
                DecodedUrl = $ListRootUrl
            }

            UnderlyingObjectType = 0
        }

        formValues        = @(New-SPValidateFormValues $Fields)
        bNewDocumentUpdate = $false
    }

    $scopeActions = [ordered]@{}
    $scopeActions[$bodyActionName] = New-Compose $payload
    $scopeActions[$requestActionName] = [ordered]@{
        runAfter = New-RunAfter $bodyActionName
        type     = "OpenApiConnection"

        inputs = [ordered]@{
            host = [ordered]@{
                apiId          = "/providers/Microsoft.PowerApps/apis/shared_sharepointonline"
                connectionName = "shared_sharepointonline"
                operationId    = "HttpRequest"
            }

            parameters = [ordered]@{
                dataset              = $erpMaintenanceSite
                "parameters/method"  = "POST"
                "parameters/uri"     = "_api/web/lists(guid'$ListId')/AddValidateUpdateItemUsingPath"

                "parameters/headers" = [ordered]@{
                    Accept         = "application/json;odata=nometadata"
                    "Content-Type" = "application/json;odata=nometadata"
                }

                "parameters/body" =
                    "@string(coalesce(json(string(outputs('$bodyActionName')))?['inputs'],outputs('$bodyActionName')))"
            }

            authentication = "@parameters('$authentication')"
        }
    }

    $scopeActions[$fieldErrorActionName] = [ordered]@{
        runAfter = New-RunAfter $requestActionName
        type     = "Query"

        inputs = [ordered]@{
            from =
                "@coalesce(body('$requestActionName')?['value'],json('[]'))"

            where =
                "@or(equals(item()?['HasException'],true),not(empty(item()?['ErrorMessage'])))"
        }
    }

    $scopeActions[$validationActionName] = [ordered]@{
        runAfter  = New-RunAfter $fieldErrorActionName
        type      = "If"
        expression = "@equals(length(body('$fieldErrorActionName')),0)"

        actions = [ordered]@{
            ($ActionTag + "_Field_Validation_Passed") =
                New-Compose "SHAREPOINT_FIELD_VALIDATION_PASSED"
        }

        else = [ordered]@{
            actions = [ordered]@{
                ($ActionTag + "_Field_Validation_Failed") =
                    New-Compose "@int('SHAREPOINT_FIELD_VALIDATION_FAILED')"
            }
        }
    }

    return [ordered]@{
        runAfter = New-RunAfter $After
        type     = "Scope"
        actions  = $scopeActions
    }
}

function New-SPCreateItem {

    param(
        [string]$ListId,
        [System.Collections.IDictionary]$Fields,
        [string]$After = "",
        [string]$ActionTag = ""
    )

    if ($ListId -eq $erpIntakeLogListId) {
        return New-SPHttpCreateItem `
            $ListId `
            "$erpMaintenanceSite/Lists/ERP Intake Log" `
            $Fields `
            $ActionTag `
            $After
    }

    if ($ListId -eq $erpSourceDocumentsListId) {
        return New-SPHttpCreateItem `
            $ListId `
            "$erpMaintenanceSite/Lists/ERP Source Documents" `
            $Fields `
            $ActionTag `
            $After
    }

    $parameters = [ordered]@{
        dataset = $erpMaintenanceSite
        table   = $ListId
    }

    foreach ($key in $Fields.Keys) {
        $parameters["item/$key"] = $Fields[$key]
    }

    return [ordered]@{
        runAfter = New-RunAfter $After
        type     = "OpenApiConnection"

        inputs = [ordered]@{
            host = [ordered]@{
                apiId          = "/providers/Microsoft.PowerApps/apis/shared_sharepointonline"
                connectionName = "shared_sharepointonline"
                operationId    = "PostItem"
            }

            parameters     = $parameters
            authentication = "@parameters('$authentication')"
        }
    }
}

function New-PassthroughSelect {

    param(
        [Parameter(Mandatory = $true)]
        [string[]]$Fields
    )

    $select = [ordered]@{}

    foreach ($field in $Fields) {
        $select[$field] = "@item()?['$field']"
    }

    return $select
}

function New-PilotIncrement {

    param(
        [string]$VariableName,
        [string]$After = ""
    )

    return [ordered]@{
        runAfter =
            New-RunAfter $After

        type =
            "IncrementVariable"

        inputs =
            [ordered]@{
                name =
                    $VariableName

                value =
                    1
            }
    }
}

function New-PilotCountIf {

    param(
        [string]$ActionName,
        [string]$Condition,
        [string]$VariableName,
        [string]$After = ""
    )

    return [ordered]@{
        runAfter =
            New-RunAfter $After

        type =
            "If"

        expression =
            $Condition

        actions =
            [ordered]@{
                ("Increment_" + $ActionName) =
                    New-PilotIncrement $VariableName
            }

        else =
            [ordered]@{
                actions =
                    [ordered]@{}
            }
    }
}

function New-PilotPostItemOutcome {

    param(
        [string]$FindAction,
        [string]$CreateAction,
        [string]$ResolvedAction
    )

    $createStatus =
        "coalesce(actions('$CreateAction')?['status'],'')"

    return (
        "@if(greater(length(coalesce(body('$FindAction')?['value'],json('[]'))),0),'EXISTING'," +
        "if(equals($createStatus,'Succeeded'),'CREATED'," +
        "if(and(" +
        "or(equals($createStatus,'Failed'),equals($createStatus,'TimedOut'))," +
        "greater(length(coalesce(body('$ResolvedAction')?['value'],json('[]'))),0))," +
        "'COLLISION_RESOLVED','UNRESOLVED')))"
    )
}

function New-PilotRestOutcome {

    param(
        [string]$FindAction,
        [string]$ActionTag
    )

    $sendAction =
        "Send_" + $ActionTag + "_Request"

    $inspectAction =
        "Inspect_" + $ActionTag + "_Field_Errors"

    $sendStatus =
        "coalesce(actions('$sendAction')?['status'],'')"

    $statusCode =
        "coalesce(actions('$sendAction')?['outputs']?['statusCode'],0)"

    $fieldErrors =
        "coalesce(actions('$inspectAction')?['outputs']?['body'],json('[]'))"

    $created =
        "and(" +
        "equals($sendStatus,'Succeeded')," +
        "contains(createArray(200,201),$statusCode)," +
        "equals(length($fieldErrors),0))"

    # Flow 1 collision evidence: a non-success request with no field errors,
    # or exactly one field error and it is on the unique Title column.
    $collision =
        "or(" +
        "and(" +
        "or(equals($sendStatus,'Failed'),equals($sendStatus,'TimedOut'))," +
        "equals(length($fieldErrors),0))," +
        "and(" +
        "equals(length($fieldErrors),1)," +
        "equals(toLower(string(coalesce(first($fieldErrors)?['FieldName'],''))),'title')))"

    $outcome =
        "if($created,'CREATED',if($collision,'COLLISION_RESOLVED','UNRESOLVED'))"

    if (-not [string]::IsNullOrWhiteSpace($FindAction)) {
        $outcome =
            "if(greater(length(coalesce(body('$FindAction')?['value'],json('[]'))),0),'EXISTING',$outcome)"
    }

    return "@" + $outcome
}

function New-PilotResolutionGate {

    param(
        [string]$Entity,
        [string]$ResolvedAction,
        [string]$OutcomeAction,
        [string]$IdentityExpression,
        [string]$CreatedVariable,
        [string]$FailureCode,
        [System.Collections.IDictionary]$Diagnostics
    )

    $outcome =
        "outputs('$OutcomeAction')"

    $diagnosticsBody =
        [ordered]@{
            entity =
                $Entity

            outcome =
                "@$outcome"

            resolvedCount =
                "@length(coalesce(body('$ResolvedAction')?['value'],json('[]')))"

            sourceRecordKey =
                "@items('For_each_Repair_Pilot_Record')?['sourceRecordKey']"

            sourceEventKey =
                "@items('For_each_Repair_Pilot_Record')?['sourceEventKey']"
        }

    foreach ($key in $Diagnostics.Keys) {
        $diagnosticsBody[$key] =
            $Diagnostics[$key]
    }

    return [ordered]@{
        runAfter =
            New-RunAfter $OutcomeAction

        type =
            "If"

        expression =
            "@and($IdentityExpression,not(equals($outcome,'UNRESOLVED')))"

        actions =
            [ordered]@{
                ("Pilot_" + $Entity + "_Resolved") =
                    New-Compose "@first(body('$ResolvedAction')?['value'])?['ID']"

                ("Count_Pilot_" + $Entity + "_Created") =
                    New-PilotCountIf `
                        ("Pilot_" + $Entity + "_Created") `
                        "@equals($outcome,'CREATED')" `
                        $CreatedVariable `
                        ("Pilot_" + $Entity + "_Resolved")

                ("Count_Pilot_" + $Entity + "_Collision") =
                    New-PilotCountIf `
                        ("Pilot_" + $Entity + "_Collision") `
                        "@equals($outcome,'COLLISION_RESOLVED')" `
                        "PilotCollisionsResolved" `
                        ("Count_Pilot_" + $Entity + "_Created")
            }

        else =
            [ordered]@{
                actions =
                    [ordered]@{
                        ("Pilot_" + $Entity + "_Resolution_Diagnostics") =
                            New-Compose $diagnosticsBody

                        ("Fail_Pilot_" + $Entity + "_Resolution") =
                            New-Compose `
                                "@int('$FailureCode')" `
                                ("Pilot_" + $Entity + "_Resolution_Diagnostics")
                    }
            }
    }
}

function New-RepairPilotLoop {

    $item =
        "items('For_each_Repair_Pilot_Record')"

    $projectUrl =
        "@concat(" +
        "'https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects/600000%20Projects/'," +
        "uriComponent($($item)?['projectFolder']))"

    $sourceRawLink =
        "coalesce($($item)?['sourceRawLink'],'')"

    $sourceUniqueIdGuidExpression =
        "toLower(replace(replace(replace(coalesce($($item)?['sourceUniqueId'],''),'{',''),'}',''),'-',''))"

    $sourceUniqueIdNonHexExpression =
        $sourceUniqueIdGuidExpression

    foreach ($hexCharacter in "0123456789abcdef".ToCharArray()) {
        $sourceUniqueIdNonHexExpression =
            "replace($sourceUniqueIdNonHexExpression,'$hexCharacter','')"
    }

    $sourceLinkGuidFromRawLinkExpression =
        "toLower(replace(replace(replace(if(contains($sourceRawLink,'?d=w'),first(split(last(split($sourceRawLink,'?d=w')),'&')),if(contains($sourceRawLink,'&d=w'),first(split(last(split($sourceRawLink,'&d=w')),'&')),'')),'{',''),'}',''),'-',''))"

    # Same identity order as Live Intake v1.0.8: file GUID, same-site
    # sharing-link GUID, then a read-only lookup by library item ID.
    $sourceGuidCandidateExpression =
        "@if(and(equals(length($sourceUniqueIdGuidExpression),32),empty($sourceUniqueIdNonHexExpression))," +
        "$sourceUniqueIdGuidExpression," +
        "if(startsWith($sourceRawLink,'https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects/'),$sourceLinkGuidFromRawLinkExpression,''))"

    $candidateGuidNonHex =
        "outputs('Pilot_Source_GUID_Candidate')"

    foreach ($hexCharacter in "0123456789abcdef".ToCharArray()) {
        $candidateGuidNonHex =
            "replace($candidateGuidNonHex,'$hexCharacter','')"
    }

    $candidateGuidValid =
        "and(equals(length(outputs('Pilot_Source_GUID_Candidate')),32),empty($candidateGuidNonHex),not(equals(outputs('Pilot_Source_GUID_Candidate'),'00000000000000000000000000000000')))"

    $resolvedGuidNonHex =
        "outputs('Pilot_Source_File_GUID')"

    foreach ($hexCharacter in "0123456789abcdef".ToCharArray()) {
        $resolvedGuidNonHex =
            "replace($resolvedGuidNonHex,'$hexCharacter','')"
    }

    $sourceDocumentUrl =
        "@if(and(equals(length(outputs('Pilot_Source_File_GUID')),32),empty($resolvedGuidNonHex),not(equals(outputs('Pilot_Source_File_GUID'),'00000000000000000000000000000000')))," +
        "concat('https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects/_layouts/15/Doc.aspx?sourcedoc=%7B'," +
        "substring(outputs('Pilot_Source_File_GUID'),0,8),'-'," +
        "substring(outputs('Pilot_Source_File_GUID'),8,4),'-'," +
        "substring(outputs('Pilot_Source_File_GUID'),12,4),'-'," +
        "substring(outputs('Pilot_Source_File_GUID'),16,4),'-'," +
        "substring(outputs('Pilot_Source_File_GUID'),20,12),'%7D&action=default')," +
        "int('SOURCE_FILE_GUID_NOT_RESOLVED'))"

    $restDiagnostics = {
        param([string]$ActionTag)

        [ordered]@{
            createStatus =
                "@actions('Send_$($ActionTag)_Request')?['status']"

            createStatusCode =
                "@actions('Send_$($ActionTag)_Request')?['outputs']?['statusCode']"

            fieldErrors =
                "@coalesce(actions('Inspect_$($ActionTag)_Field_Errors')?['outputs']?['body'],json('[]'))"
        }
    }

    # ---------------------------------------------------------------
    # Maintenance chain. Runs only when the intake event is absent, so
    # an already-recorded event can never trigger list writes.
    # ---------------------------------------------------------------

    $maintenance =
        [ordered]@{}

    # Source file identity is resolved before any ERP write. A library
    # display form is never published as the source-document URL.
    $maintenance["Pilot_Source_GUID_Candidate"] =
        New-Compose $sourceGuidCandidateExpression

    $readSourceIdentity =
        New-SPHttpGet `
            "_api/web/lists/getbytitle('600000 Projects')/items(@{$($item)?['sourceItemId']})/File?`$select=UniqueId" `
            "" `
            "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects"

    $readSourceIdentity.inputs["retryPolicy"] =
        [ordered]@{ type = "exponential"; count = 2; interval = "PT10S" }

    $maintenance["Resolve_Pilot_Source_File_Identity"] =
        [ordered]@{
            type = "If"
            runAfter = New-RunAfter "Pilot_Source_GUID_Candidate"
            expression = "@and(not($candidateGuidValid),isInt(string($($item)?['sourceItemId'])))"
            actions = [ordered]@{ Read_Pilot_Source_File_Identity = $readSourceIdentity }
            else = [ordered]@{ actions = [ordered]@{} }
        }

    $maintenance["Pilot_Source_File_GUID"] =
        New-Compose (
            "@if($candidateGuidValid,outputs('Pilot_Source_GUID_Candidate')," +
            "toLower(replace(replace(replace(coalesce(body('Read_Pilot_Source_File_Identity')?['UniqueId'],''),'{',''),'}',''),'-','')))"
        ) "Resolve_Pilot_Source_File_Identity"

    $maintenance["Pilot_Source_Document_URL"] =
        New-Compose $sourceDocumentUrl "Pilot_Source_File_GUID"

    # Project
    $maintenance["Find_Pilot_Project"] =
        New-SPGetItems `
            $erpProjectsListId `
            "ProjectNumber eq '@{$($item)?['projectNumber']}'" `
            1 `
            "Pilot_Source_Document_URL"

    $maintenance["Create_Pilot_Project_If_Missing"] =
        [ordered]@{
            runAfter =
                New-RunAfter "Find_Pilot_Project"

            type =
                "If"

            expression =
                "@equals(length(body('Find_Pilot_Project')?['value']),0)"

            actions =
                [ordered]@{
                    Create_Pilot_Project =
                        New-SPCreateItem `
                            $erpProjectsListId `
                            $(
                                $projectFields =
                                    [ordered]@{
                                        Title =
                                            "@coalesce($($item)?['projectName'],$($item)?['projectFolder'],$($item)?['projectNumber'])"

                                        ProjectNumber =
                                            "@$($item)?['projectNumber']"

                                        SourceSystem =
                                            "Systems Integration Projects"

                                        LastSourceSync =
                                            "@utcNow()"
                                    }

                                $projectFields[$erpProjectsSourceProjectUrlField] =
                                    $projectUrl

                                $projectFields
                            )
                }

            else =
                [ordered]@{
                    actions =
                        [ordered]@{
                            Pilot_Project_Already_Exists =
                                New-Compose "NO_WRITE_EXISTING_PROJECT"
                        }
                }
        }

    $resolvedProject =
        New-SPGetItems `
            $erpProjectsListId `
            "ProjectNumber eq '@{$($item)?['projectNumber']}'" `
            1

    $resolvedProject.runAfter =
        New-RunAfter `
            "Create_Pilot_Project_If_Missing" `
            @("Succeeded", "Failed", "TimedOut")

    $maintenance["Find_Pilot_Project_Resolved"] =
        $resolvedProject

    $maintenance["Pilot_Project_Create_Outcome"] =
        New-Compose `
            (New-PilotPostItemOutcome "Find_Pilot_Project" "Create_Pilot_Project" "Find_Pilot_Project_Resolved") `
            "Find_Pilot_Project_Resolved"

    $maintenance["Validate_Pilot_Project_Resolved"] =
        New-PilotResolutionGate `
            "Project" `
            "Find_Pilot_Project_Resolved" `
            "Pilot_Project_Create_Outcome" `
            (
                "and(" +
                "equals(length(body('Find_Pilot_Project_Resolved')?['value']),1)," +
                "equals(coalesce(first(body('Find_Pilot_Project_Resolved')?['value'])?['ProjectNumber'],''),$($item)?['projectNumber']))"
            ) `
            "PilotProjectsCreated" `
            "ERP_PROJECT_CREATE_OR_COLLISION_UNRESOLVED" `
            ([ordered]@{
                createStatus =
                    "@actions('Create_Pilot_Project')?['status']"
            })

    # Source document
    $maintenance["Find_Pilot_Source_Document"] =
        New-SPGetItems `
            $erpSourceDocumentsListId `
            "Title eq '@{$($item)?['sourceRecordKey']}'" `
            1 `
            "Validate_Pilot_Project_Resolved"

    $maintenance["Create_Pilot_Source_Document_If_Missing"] =
        [ordered]@{
            runAfter =
                New-RunAfter "Find_Pilot_Source_Document"

            type =
                "If"

            expression =
                "@equals(length(body('Find_Pilot_Source_Document')?['value']),0)"

            actions =
                [ordered]@{
                    Create_Pilot_Source_Document =
                        New-SPCreateItem `
                            $erpSourceDocumentsListId `
                            ([ordered]@{
                                Title =
                                    "@$($item)?['sourceRecordKey']"

                                SourceEventKey =
                                    "@$($item)?['sourceEventKey']"

                                ProjectNumber =
                                    "@$($item)?['projectNumber']"

                                DocumentFamily =
                                    "@$($item)?['documentFamily']"

                                FunctionArea =
                                    "@$($item)?['functionalArea']"

                                ClassificationReason =
                                    "@$($item)?['classificationReason']"

                                SourceDocumentURL =
                                    "@outputs('Pilot_Source_Document_URL')"

                                SourceProjectURL =
                                    $projectUrl

                                SourceSystem =
                                    "Systems Integration Projects"

                                IngestionMode =
                                    "RECONCILIATION"

                                SourceItemID =
                                    "@$($item)?['sourceItemId']"

                                SourceVersion =
                                    "@$($item)?['sourceVersion']"

                                SourceModified =
                                    "@$($item)?['sourceModified']"

                                SourcePath =
                                    "@$($item)?['sourcePath']"

                                AttentionStatus =
                                    "NEW"

                                ReviewState =
                                    "UNRESOLVED"

                                LastSourceSync =
                                    "@utcNow()"
                            }) `
                            "" `
                            "Create_Pilot_Source_Document"
                }

            else =
                [ordered]@{
                    actions =
                        [ordered]@{
                            Pilot_Source_Document_Already_Exists =
                                New-Compose "NO_WRITE_EXISTING_SOURCE_DOCUMENT"
                        }
                }
        }

    $resolvedSourceDocument =
        New-SPGetItems `
            $erpSourceDocumentsListId `
            "Title eq '@{$($item)?['sourceRecordKey']}'" `
            1

    $resolvedSourceDocument.runAfter =
        New-RunAfter `
            "Create_Pilot_Source_Document_If_Missing" `
            @("Succeeded", "Failed", "TimedOut")

    $maintenance["Find_Pilot_Source_Document_Resolved"] =
        $resolvedSourceDocument

    $maintenance["Pilot_Source_Document_Create_Outcome"] =
        New-Compose `
            (New-PilotRestOutcome "Find_Pilot_Source_Document" "Create_Pilot_Source_Document") `
            "Find_Pilot_Source_Document_Resolved"

    $maintenance["Validate_Pilot_Source_Document_Resolved"] =
        New-PilotResolutionGate `
            "Source_Document" `
            "Find_Pilot_Source_Document_Resolved" `
            "Pilot_Source_Document_Create_Outcome" `
            (
                "and(" +
                "equals(length(body('Find_Pilot_Source_Document_Resolved')?['value']),1)," +
                "equals(coalesce(first(body('Find_Pilot_Source_Document_Resolved')?['value'])?['Title'],''),$($item)?['sourceRecordKey']))"
            ) `
            "PilotSourceDocumentsCreated" `
            "ERP_SOURCE_DOCUMENT_CREATE_OR_COLLISION_UNRESOLVED" `
            (& $restDiagnostics "Create_Pilot_Source_Document")

    # Requisition (only when the discovery record carries an unambiguous number)
    $requisition =
        [ordered]@{}

    $requisition["Find_Pilot_Requisition"] =
        New-SPGetItems `
            $erpRequisitionsListId `
            "Title eq '@{$($item)?['requisitionNumberCandidate']}'" `
            1

    $requisition["Create_Pilot_Requisition_If_Missing"] =
        [ordered]@{
            runAfter =
                New-RunAfter "Find_Pilot_Requisition"

            type =
                "If"

            expression =
                "@equals(length(body('Find_Pilot_Requisition')?['value']),0)"

            actions =
                [ordered]@{
                    Create_Pilot_Requisition =
                        New-SPCreateItem `
                            $erpRequisitionsListId `
                            ([ordered]@{
                                Title =
                                    "@$($item)?['requisitionNumberCandidate']"

                                "Project/Id" =
                                    "@first(body('Find_Pilot_Project_Resolved')?['value'])?['ID']"

                                Sourcesystem =
                                    "Systems Integration Projects"

                                SourceDocumentURL =
                                    "@outputs('Pilot_Source_Document_URL')"

                                LastSourceSync =
                                    "@utcNow()"
                            })
                }

            else =
                [ordered]@{
                    actions =
                        [ordered]@{
                            Pilot_Requisition_Already_Exists =
                                New-Compose "NO_WRITE_EXISTING_REQUISITION"
                        }
                }
        }

    $resolvedRequisition =
        New-SPGetItems `
            $erpRequisitionsListId `
            "Title eq '@{$($item)?['requisitionNumberCandidate']}'" `
            1

    $resolvedRequisition.runAfter =
        New-RunAfter `
            "Create_Pilot_Requisition_If_Missing" `
            @("Succeeded", "Failed", "TimedOut")

    $requisition["Find_Pilot_Requisition_Resolved"] =
        $resolvedRequisition

    $requisition["Pilot_Requisition_Create_Outcome"] =
        New-Compose `
            (New-PilotPostItemOutcome "Find_Pilot_Requisition" "Create_Pilot_Requisition" "Find_Pilot_Requisition_Resolved") `
            "Find_Pilot_Requisition_Resolved"

    $requisition["Validate_Pilot_Requisition_Resolved"] =
        New-PilotResolutionGate `
            "Requisition" `
            "Find_Pilot_Requisition_Resolved" `
            "Pilot_Requisition_Create_Outcome" `
            (
                "and(" +
                "equals(length(body('Find_Pilot_Requisition_Resolved')?['value']),1)," +
                "equals(coalesce(first(body('Find_Pilot_Requisition_Resolved')?['value'])?['Title'],''),$($item)?['requisitionNumberCandidate']))"
            ) `
            "PilotRequisitionsCreated" `
            "ERP_REQUISITION_CREATE_OR_COLLISION_UNRESOLVED" `
            ([ordered]@{
                createStatus =
                    "@actions('Create_Pilot_Requisition')?['status']"
            })

    $maintenance["Maintain_Pilot_Requisition_If_Unambiguous"] =
        [ordered]@{
            runAfter =
                New-RunAfter "Validate_Pilot_Source_Document_Resolved"

            type =
                "If"

            expression =
                "@not(empty($($item)?['requisitionNumberCandidate']))"

            actions =
                $requisition

            else =
                [ordered]@{
                    actions =
                        [ordered]@{
                            Pilot_Requisition_Not_Unambiguous =
                                New-Compose "NO_WRITE_NO_UNAMBIGUOUS_REQUISITION"
                        }
                }
        }

    # Intake event is written last: it is the completion marker for the
    # record. If anything above fails, no event exists and the next run
    # retries; rows already created are then found and reported EXISTING.
    $maintenance["Create_Pilot_Intake_Event"] =
        New-SPCreateItem `
            $erpIntakeLogListId `
            ([ordered]@{
                Title =
                    "@$($item)?['sourceEventKey']"

                SourceRecordKey =
                    "@$($item)?['sourceRecordKey']"

                IngestionMode =
                    "RECONCILIATION"

                FirstSeen =
                    "@utcNow()"

                LastSeen =
                    "@utcNow()"

                ProcessStatus =
                    "SUCCESS"

                RetryStatus =
                    "NONE"

                RetryCount =
                    0

                ReplayDetected =
                    $false

                ReplayCount =
                    0

                SourceSystem =
                    "Systems Integration Projects"

                SourceItemID =
                    "@$($item)?['sourceItemId']"

                FileName =
                    "@$($item)?['fileName']"

                SourceDocumentURL =
                    "@outputs('Pilot_Source_Document_URL')"

                SourceProjectURL =
                    $projectUrl

                ProjectNumer =
                    "@$($item)?['projectNumber']"

                DocumentFamily =
                    "@$($item)?['documentFamily']"

                FunctionalArea =
                    "@$($item)?['functionalArea']"

                SourcePath =
                    "@$($item)?['sourcePath']"

                LastSourceSync =
                    "@utcNow()"
            }) `
            "Maintain_Pilot_Requisition_If_Unambiguous" `
            "Create_Pilot_Intake_Event"

    $resolvedIntake =
        New-SPGetItems `
            $erpIntakeLogListId `
            "Title eq '@{$($item)?['sourceEventKey']}'" `
            1

    $resolvedIntake.runAfter =
        New-RunAfter `
            "Create_Pilot_Intake_Event" `
            @("Succeeded", "Failed", "TimedOut")

    $maintenance["Find_Pilot_Intake_Event_Resolved"] =
        $resolvedIntake

    $maintenance["Pilot_Intake_Event_Create_Outcome"] =
        New-Compose `
            (New-PilotRestOutcome "" "Create_Pilot_Intake_Event") `
            "Find_Pilot_Intake_Event_Resolved"

    $maintenance["Validate_Pilot_Intake_Event_Resolved"] =
        New-PilotResolutionGate `
            "Intake_Event" `
            "Find_Pilot_Intake_Event_Resolved" `
            "Pilot_Intake_Event_Create_Outcome" `
            (
                "and(" +
                "equals(length(body('Find_Pilot_Intake_Event_Resolved')?['value']),1)," +
                "equals(coalesce(first(body('Find_Pilot_Intake_Event_Resolved')?['value'])?['Title'],''),$($item)?['sourceEventKey'])," +
                "equals(coalesce(first(body('Find_Pilot_Intake_Event_Resolved')?['value'])?['SourceRecordKey'],''),$($item)?['sourceRecordKey'])," +
                "not(empty(first(body('Find_Pilot_Intake_Event_Resolved')?['value'])?['ProcessStatus'])))"
            ) `
            "PilotIntakeEventsCreated" `
            "ERP_INTAKE_EVENT_CREATE_OR_COLLISION_UNRESOLVED" `
            (& $restDiagnostics "Create_Pilot_Intake_Event")

    # ---------------------------------------------------------------
    # Per-record envelope.
    # ---------------------------------------------------------------

    $existingEvent =
        "first(body('Find_Pilot_Intake_Event')?['value'])"

    $actions =
        [ordered]@{}

    $actions["Count_Pilot_Record_Processed"] =
        New-PilotIncrement "PilotRecordsProcessed"

    $actions["Find_Pilot_Intake_Event"] =
        New-SPGetItems `
            $erpIntakeLogListId `
            "Title eq '@{$($item)?['sourceEventKey']}'" `
            1 `
            "Count_Pilot_Record_Processed"

    $actions["Gate_Pilot_Record_On_Intake_Event"] =
        [ordered]@{
            runAfter =
                New-RunAfter "Find_Pilot_Intake_Event"

            type =
                "If"

            expression =
                "@equals(length(body('Find_Pilot_Intake_Event')?['value']),0)"

            actions =
                $maintenance

            else =
                [ordered]@{
                    actions =
                        [ordered]@{
                            Pilot_Event_Already_Recorded =
                                New-Compose ([ordered]@{
                                    outcome =
                                        "EVENT_ALREADY_RECORDED"

                                    intakeEventId =
                                        "@$($existingEvent)?['ID']"

                                    processStatus =
                                        "@$($existingEvent)?['ProcessStatus']"

                                    sourceEventKey =
                                        "@$($item)?['sourceEventKey']"
                                })

                            Count_Pilot_Event_Already_Recorded =
                                New-PilotIncrement `
                                    "PilotEventsAlreadyRecorded" `
                                    "Pilot_Event_Already_Recorded"

                            Count_Pilot_Event_Recorded_Not_Success =
                                New-PilotCountIf `
                                    "Pilot_Event_Recorded_Not_Success" `
                                    "@not(contains(toUpper(string(coalesce($($existingEvent)?['ProcessStatus'],''))),'SUCCESS'))" `
                                    "PilotEventsAlreadyRecordedNotSuccess" `
                                    "Count_Pilot_Event_Already_Recorded"
                        }
                }
        }

    $loopRunAfter =
        New-RunAfter "Take_Repair_Pilot_Records"

    $loopRunAfter[$repairPilotCounterVariables[-1].InitAction] =
        @("Succeeded")

    return [ordered]@{
        runAfter =
            $loopRunAfter

        type =
            "Foreach"

        foreach =
            "@outputs('Take_Repair_Pilot_Records')"

        runtimeConfiguration =
            [ordered]@{
                concurrency =
                    [ordered]@{
                        repetitions =
                            1
                    }
            }

        actions =
            $actions
    }
}

function New-DiscoveryDefinition {

    param(
        [Parameter(Mandatory = $true)]
        [object[]]$Scopes
    )

    $sourceActions = [ordered]@{}
    $sourceResultActionNames = @()
    $sourceReadStatuses = [ordered]@{}

    foreach ($scope in $Scopes) {

        for ($rootIndex = 0; $rootIndex -lt $scope.ApprovedRoots.Count; $rootIndex++) {

            $root = $scope.ApprovedRoots[$rootIndex]

            $actionName =
                if ($scope.ScopeToken -eq "SI_PROJECTS_600000") {
                    "Get_SI_Projects_Files"
                }
                elseif ($root -like "*After Market Sales*") {
                    "Get_SIA_Bids_AMS_Files"
                }
                else {
                    "Get_SIA_Bids_SIA_Files"
                }

            if ($sourceActions.Contains($actionName)) {
                throw "REGRESSION: Duplicate source action name: $actionName"
            }

            $normalizeActionName =
                "Normalize_" + $actionName

            $tagActionName =
                "Tag_" + $actionName

            $approvedPathExpression =
                if ($scope.ScopeToken -eq "SIA_BIDS_SIA_PROJECTS") {
                    "@or(contains(concat('/',toLower(coalesce(item()?['{Path}'],item()?['Path'],item()?['FileRef'],'')),'/'),'/si&a/'),contains(concat('/',toLower(coalesce(item()?['{Path}'],item()?['Path'],item()?['FileRef'],'')),'/'),'/si%26a/'))"
                }
                else {
                    $true
                }

            $sourceResultActionNames +=
                $tagActionName

            $sourceReadStatuses[$actionName] =
                "@actions('$actionName').status"

            $sourceActions[$actionName] = [ordered]@{
                runAfter = [ordered]@{}
                type = "OpenApiConnection"
                runtimeConfiguration = [ordered]@{
                    paginationPolicy = [ordered]@{
                        minimumItemCount = $sharePointPaginationLimit
                    }
                }
                inputs = [ordered]@{
                    host = [ordered]@{
                        apiId = "/providers/Microsoft.PowerApps/apis/shared_sharepointonline"
                        connectionName = "shared_sharepointonline"
                        operationId = "GetFileItems"
                    }
                    parameters = [ordered]@{
                        dataset = $scope.SiteUrl
                        table = $scope.LibraryDisplayName
                        '$filter' = "FSObjType eq 0"
                    }
                }
            }

            $sourceActions[$normalizeActionName] = [ordered]@{
                runAfter = [ordered]@{
                    $actionName = @(
                        "Succeeded",
                        "Failed",
                        "TimedOut",
                        "Skipped"
                    )
                }
                type = "Compose"
                inputs =
                    "@if(equals(actions('$actionName').status,'Succeeded')," +
                    "coalesce(body('$actionName')?['value'],json('[]'))," +
                    "json('[]'))"
            }

            $sourceActions[$tagActionName] = [ordered]@{
                runAfter = [ordered]@{
                    $normalizeActionName = @("Succeeded")
                }
                type = "Select"
                inputs = [ordered]@{
                    from = "@outputs('$normalizeActionName')"
                    select = [ordered]@{
                        sourceScope = $scope.RecordKeyScope
                        sourceScopeToken = $scope.ScopeToken
                        sourceRoot = $root
                        sourceSite = $scope.SiteUrl
                        sourceItemId = "@string(coalesce(item()?['ID'],item()?['ItemId'],''))"
                        fileName = "@coalesce(item()?['{FilenameWithExtension}'],item()?['Name'],'')"
                        sourcePath = "@coalesce(item()?['{Path}'],item()?['Path'],item()?['FileRef'],'')"
                        sourceCreated = "@coalesce(item()?['Created'],'')"
                        sourceModified = "@coalesce(item()?['Modified'],item()?['Last_x0020_Modified'],'')"
                        sourceVersion = "@coalesce(item()?['{VersionNumber}'],item()?['OData__UIVersionString'],'')"
                        sourceUniqueId = "@coalesce(item()?['{UniqueId}'],item()?['UniqueId'],'')"
                        sourceRawLink = "@coalesce(item()?['{Link}'],item()?['Link to item'],'')"
                        isFolder = "@equals(coalesce(item()?['{IsFolder}'],if(equals(string(coalesce(item()?['FSObjType'],0)),'1'),true,false)),true)"
                        isApprovedPath = $approvedPathExpression
                    }
                }
            }
        }
    }

    $mergeRunAfter = [ordered]@{}

    foreach ($sourceResultActionName in $sourceResultActionNames) {
        $mergeRunAfter[$sourceResultActionName] = @("Succeeded")
    }

    $sourceActions["Merge_Source_Files"] = [ordered]@{
        runAfter = $mergeRunAfter
        type = "Compose"
        inputs =
            "@union(" +
            (($sourceResultActionNames |
                ForEach-Object {
                    "body('$_')"
                }) -join ",") +
            ")"
    }

    $sourceActions["Filter_Eligible_Source_Files"] = [ordered]@{
        runAfter = [ordered]@{
            Merge_Source_Files = @("Succeeded")
        }
        type = "Query"
        inputs = [ordered]@{
            from = "@outputs('Merge_Source_Files')"
            where = "@and(equals(coalesce(item()?['isApprovedPath'],false),true),equals(coalesce(item()?['isFolder'],false),false),not(empty(item()?['sourceItemId'])),not(empty(item()?['sourceModified'])),not(startsWith(toLower(item()?['fileName']),'~$')),not(startsWith(toLower(item()?['fileName']),'._')),not(endsWith(toLower(item()?['fileName']),'.tmp')),not(endsWith(toLower(item()?['fileName']),'.temp')),not(equals(toLower(item()?['fileName']),'thumbs.db')),not(equals(toLower(item()?['fileName']),'desktop.ini')),not(equals(toLower(item()?['fileName']),'.ds_store')))"
        }
    }

    $baseFields = @(
        "sourceScope",
        "sourceScopeToken",
        "sourceItemId",
        "fileName",
        "fileNameLower",
        "sourcePath",
        "sourcePathLower",
        "sourceModified",
        "sourceVersion",
        "sourceUniqueId",
        "sourceRawLink",
        "sourceDocumentUrl",
        "fileExtension",
        "fileNameTokens",
        "sourceRecordKey",
        "sourceEventKey"
    )

    $baseSelect = [ordered]@{
        sourceScope = "@item()?['sourceScope']"
        sourceScopeToken = "@item()?['sourceScopeToken']"
        sourceItemId = "@item()?['sourceItemId']"
        fileName = "@item()?['fileName']"
        fileNameLower = "@toLower(item()?['fileName'])"
        sourcePath = "@item()?['sourcePath']"
        sourcePathLower = "@toLower(item()?['sourcePath'])"
        sourceModified = "@item()?['sourceModified']"
        sourceVersion = "@item()?['sourceVersion']"
        sourceUniqueId = "@item()?['sourceUniqueId']"
        sourceRawLink = "@item()?['sourceRawLink']"
        sourceDocumentUrl = "@item()?['sourceRawLink']"
        fileExtension = "@if(contains(toLower(item()?['fileName']),'.'),last(split(toLower(item()?['fileName']),'.')),'')"
        fileNameTokens = "@concat(' ',replace(replace(replace(replace(replace(toLower(item()?['fileName']),'-',' '),'_',' '),'.',' '),'(',' '),')',' '),' ')"
        sourceRecordKey = "@if(empty(item()?['sourceItemId']),'',concat(item()?['sourceScope'],string(item()?['sourceItemId'])))"
        sourceEventKey = "@if(empty(item()?['sourceItemId']),'',concat(item()?['sourceScope'],string(item()?['sourceItemId']),'|v=',if(empty(item()?['sourceVersion']),'NA',item()?['sourceVersion']),'|m=',string(item()?['sourceModified'])))"
    }

    $sourceActions["Select_Discovery_Base"] = [ordered]@{
        runAfter = [ordered]@{
            Filter_Eligible_Source_Files = @("Succeeded")
        }
        type = "Select"
        inputs = [ordered]@{
            from = "@body('Filter_Eligible_Source_Files')"
            select = $baseSelect
        }
    }

    $projectSelect =
        New-PassthroughSelect $baseFields

    $projectSelect["projectFolderCandidate"] =
        "@if(equals(item()?['sourceScopeToken'],'SI_PROJECTS_600000'),if(contains(item()?['sourcePathLower'],'600000 projects/'),first(split(last(split(item()?['sourcePathLower'],'600000 projects/')),'/')),if(startsWith(item()?['sourcePathLower'],'/'),if(greater(length(split(item()?['sourcePathLower'],'/')),1),first(skip(split(item()?['sourcePathLower'],'/'),1)),''),first(split(item()?['sourcePathLower'],'/')))),if(contains(item()?['sourcePathLower'],'after market sales/us-ams/'),first(skip(split(last(split(item()?['sourcePathLower'],'after market sales/us-ams/')),'/'),1)),if(contains(item()?['sourcePathLower'],'si&a/'),first(skip(split(last(split(item()?['sourcePathLower'],'si&a/')),'/'),1)),'')))"

    $projectSelect["projectFolderSourceName"] =
        "@if(equals(item()?['sourceScopeToken'],'SI_PROJECTS_600000'),if(contains(item()?['sourcePath'],'600000 Projects/'),first(split(last(split(item()?['sourcePath'],'600000 Projects/')),'/')),if(startsWith(item()?['sourcePath'],'/'),if(greater(length(split(item()?['sourcePath'],'/')),1),first(skip(split(item()?['sourcePath'],'/'),1)),''),first(split(item()?['sourcePath'],'/')))),if(contains(item()?['sourcePath'],'SIA Projects/After Market Sales/US-AMS/'),first(skip(split(last(split(item()?['sourcePath'],'SIA Projects/After Market Sales/US-AMS/')),'/'),1)),if(contains(item()?['sourcePath'],'SIA Projects/SI&A/'),first(skip(split(last(split(item()?['sourcePath'],'SIA Projects/SI&A/')),'/'),1)),if(contains(item()?['sourcePathLower'],'after market sales/us-ams/'),first(skip(split(last(split(item()?['sourcePath'],'After Market Sales/US-AMS/')),'/'),1)),item()?['sourcePath']))))"

    $sourceActions["Select_Discovery_Project_Context"] = [ordered]@{
        runAfter = [ordered]@{
            Select_Discovery_Base = @("Succeeded")
        }
        type = "Select"
        inputs = [ordered]@{
            from = "@body('Select_Discovery_Base')"
            select = $projectSelect
        }
    }

    $projectFields =
        $baseFields + @(
            "projectFolderCandidate",
            "projectFolderSourceName"
        )

    $projectIdentitySelect =
        New-PassthroughSelect $projectFields

    $projectIdentitySelect["projectDisplayNameCandidate"] =
        "@if(empty(item()?['projectFolderSourceName']),'',if(and(or(equals(item()?['sourceScopeToken'],'SIA_BIDS_SIA_PROJECTS'),equals(item()?['sourceScopeToken'],'SIA_BIDS_AMS')),startsWith(toUpper(item()?['projectFolderSourceName']),'US-AMS')),trim(substring(item()?['projectFolderSourceName'],length(first(split(item()?['projectFolderSourceName'],' '))))),if(contains(item()?['projectFolderSourceName'],' - '),trim(last(split(item()?['projectFolderSourceName'],' - '))),item()?['projectFolderSourceName'])))"

    $projectIdentitySelect["projectNumberFromFolder"] =
        "@if(equals(item()?['sourceScopeToken'],'SI_PROJECTS_600000'),if(greaterOrEquals(length(item()?['projectFolderCandidate']),6),substring(item()?['projectFolderCandidate'],0,6),''),if(startsWith(toUpper(item()?['projectFolderSourceName']),'US-AMS'),first(split(item()?['projectFolderSourceName'],' ')),if(contains(item()?['projectFolderSourceName'],' - '),trim(first(split(item()?['projectFolderSourceName'],' - '))),'')))"

    $projectIdentitySelect["projectNumberFromFile"] =
        "@if(greaterOrEquals(length(item()?['fileNameLower']),6),substring(item()?['fileNameLower'],0,6),'')"

    $sourceActions["Select_Discovery_Project_Identity"] = [ordered]@{
        runAfter = [ordered]@{
            Select_Discovery_Project_Context = @("Succeeded")
        }
        type = "Select"
        inputs = [ordered]@{
            from = "@body('Select_Discovery_Project_Context')"
            select = $projectIdentitySelect
        }
    }

    $identityFields =
        $projectFields + @(
            "projectDisplayNameCandidate",
            "projectNumberFromFolder",
            "projectNumberFromFile"
        )

    $contextSelect =
        New-PassthroughSelect $identityFields

    $contextSelect["derivedProjectNumber"] =
        "@if(equals(item()?['sourceScopeToken'],'SI_PROJECTS_600000'),if(and(equals(length(item()?['projectNumberFromFolder']),6),isInt(item()?['projectNumberFromFolder'])),item()?['projectNumberFromFolder'],if(and(equals(length(item()?['projectNumberFromFile']),6),isInt(item()?['projectNumberFromFile'])),item()?['projectNumberFromFile'],'')),item()?['projectNumberFromFolder'])"

    $contextSelect["procurementState"] =
        "@if(contains(item()?['sourcePathLower'],'/procurement/open/'),'OPEN',if(contains(item()?['sourcePathLower'],'/procurement/closed/'),'CLOSED',if(contains(item()?['sourcePathLower'],'/procurement/'),'PROCUREMENT_OTHER','NOT_PROCUREMENT')))"

    $contextSelect["transactionFolderCandidate"] =
        "@if(contains(item()?['sourcePathLower'],'/procurement/open/'),first(split(last(split(item()?['sourcePathLower'],'/procurement/open/')),'/')),if(contains(item()?['sourcePathLower'],'/procurement/closed/'),first(split(last(split(item()?['sourcePathLower'],'/procurement/closed/')),'/')),if(contains(item()?['sourcePathLower'],'/procurement/'),first(split(last(split(item()?['sourcePathLower'],'/procurement/')),'/')),'')))"

    $contextSelect["requisitionNumberRawFromFile"] =
        "@if(contains(item()?['fileNameLower'],'pr '),trim(first(split(first(split(last(split(item()?['fileNameLower'],'pr ')),'.')),' '))),'')"

    $contextSelect["fileType"] =
        "@if(or(equals(item()?['fileExtension'],'xlsx'),equals(item()?['fileExtension'],'xlsm'),equals(item()?['fileExtension'],'xls')),'EXCEL',if(equals(item()?['fileExtension'],'pdf'),'PDF',if(or(equals(item()?['fileExtension'],'docx'),equals(item()?['fileExtension'],'doc')),'WORD',if(or(equals(item()?['fileExtension'],'pptx'),equals(item()?['fileExtension'],'ppt')),'POWERPOINT',if(or(equals(item()?['fileExtension'],'csv'),equals(item()?['fileExtension'],'txt'),equals(item()?['fileExtension'],'xml'),equals(item()?['fileExtension'],'json')),'DATA',if(or(equals(item()?['fileExtension'],'jpg'),equals(item()?['fileExtension'],'jpeg'),equals(item()?['fileExtension'],'png'),equals(item()?['fileExtension'],'tif'),equals(item()?['fileExtension'],'tiff')),'IMAGE',if(or(equals(item()?['fileExtension'],'zip'),equals(item()?['fileExtension'],'rar'),equals(item()?['fileExtension'],'7z')),'ARCHIVE','OTHER')))))))"

    $contextSelect["functionalArea"] =
        "@if(contains(item()?['sourcePathLower'],'/procurement/'),'PROCUREMENT',if(or(contains(item()?['sourcePathLower'],'/commercial/'),contains(item()?['sourcePathLower'],'/bids/'),contains(item()?['sourcePathLower'],'/bid/')),'COMMERCIAL',if(or(contains(item()?['sourcePathLower'],'/documentation/'),contains(item()?['sourcePathLower'],'/transmittals/'),contains(item()?['sourcePathLower'],'/transmittal/')),'DOCUMENT_CONTROL',if(or(contains(item()?['sourcePathLower'],'/engineering/'),contains(item()?['sourcePathLower'],'/design/')),'ENGINEERING',if(contains(item()?['sourcePathLower'],'/implementation/'),'IMPLEMENTATION',if(or(contains(item()?['sourcePathLower'],'/project management/'),contains(item()?['sourcePathLower'],'/project controls/')),'PROJECT_MANAGEMENT',if(contains(item()?['sourcePathLower'],'/photos/'),'PHOTOS','PROJECT_GENERAL')))))))"

    $sourceActions["Select_Discovery_Derived_Context"] = [ordered]@{
        runAfter = [ordered]@{
            Select_Discovery_Project_Identity = @("Succeeded")
        }
        type = "Select"
        inputs = [ordered]@{
            from = "@body('Select_Discovery_Project_Identity')"
            select = $contextSelect
        }
    }

    $contextFields =
        $identityFields + @(
            "derivedProjectNumber",
            "procurementState",
            "transactionFolderCandidate",
            "requisitionNumberRawFromFile",
            "fileType",
            "functionalArea"
        )

    $classifiedSelect =
        New-PassthroughSelect $contextFields

    $classifiedSelect["transactionPOCandidate"] =
        "@if(or(startsWith(item()?['transactionFolderCandidate'],'po '),startsWith(item()?['transactionFolderCandidate'],'po4')),first(split(item()?['transactionFolderCandidate'],' ')),'')"

    $classifiedSelect["transactionPRContextPresent"] =
        "@or(startsWith(item()?['transactionFolderCandidate'],'pr '),contains(item()?['transactionFolderCandidate'],' pr '),contains(item()?['transactionFolderCandidate'],'- pr '),contains(item()?['transactionFolderCandidate'],'-pr '))"

    $classifiedSelect["transactionPRCandidate"] =
        "@if(or(startsWith(item()?['transactionFolderCandidate'],'pr '),contains(item()?['transactionFolderCandidate'],' pr '),contains(item()?['transactionFolderCandidate'],'- pr '),contains(item()?['transactionFolderCandidate'],'-pr ')),if(contains(item()?['transactionFolderCandidate'],'pr '),trim(first(split(last(split(item()?['transactionFolderCandidate'],'pr ')),' - '))),item()?['transactionFolderCandidate']),'')"

    $classifiedSelect["documentFamily"] =
        New-ClassificationExpression `
            $flow1ClassificationRules `
            "Family" `
            "item()?['fileNameLower']" `
            "item()?['fileNameTokens']" `
            "item()?['sourcePathLower']" `
            "item()?['fileType']"

    # Families are unique, so the reason is looked up once instead of
    # repeating every rule condition (keeps both under the 8,192 limit).
    $classificationReasonMap =
        "{" + (@(
            foreach ($rule in $flow1ClassificationRules) {
                '"' + $rule.Family + '":"' + $rule.Reason + '"'
            }
        ) -join ",") + "}"

    $sourceActions["Select_Discovery_Classification"] = [ordered]@{
        runAfter = [ordered]@{
            Select_Discovery_Derived_Context = @("Succeeded")
        }
        type = "Select"
        inputs = [ordered]@{
            from = "@body('Select_Discovery_Derived_Context')"
            select = $classifiedSelect
        }
    }

    $finalSelect = [ordered]@{
        sourceScope = "@item()?['sourceScopeToken']"
        sourceRecordKey = "@item()?['sourceRecordKey']"
        sourceEventKey = "@item()?['sourceEventKey']"
        sourceItemId = "@item()?['sourceItemId']"
        fileName = "@item()?['fileName']"
        sourcePath = "@item()?['sourcePath']"
        sourceModified = "@item()?['sourceModified']"
        sourceVersion = "@item()?['sourceVersion']"
        sourceUniqueId = "@item()?['sourceUniqueId']"
        sourceRawLink = "@item()?['sourceRawLink']"
        sourceDocumentUrl = "@item()?['sourceDocumentUrl']"
        projectFolder = "@item()?['projectFolderSourceName']"
        projectNumber = "@item()?['derivedProjectNumber']"
        projectName = "@item()?['projectDisplayNameCandidate']"
        procurementState = "@item()?['procurementState']"
        transactionFolder = "@item()?['transactionFolderCandidate']"
        poCandidate = "@item()?['transactionPOCandidate']"
        prContextPresent = "@item()?['transactionPRContextPresent']"
        prCandidate = "@item()?['transactionPRCandidate']"
        requisitionNumberCandidate = "@if(and(not(empty(item()?['derivedProjectNumber'])),startsWith(if(and(startsWith(item()?['requisitionNumberRawFromFile'],item()?['derivedProjectNumber']),contains(item()?['requisitionNumberRawFromFile'],'-'),not(contains(item()?['requisitionNumberRawFromFile'],'&'))),concat('PR ',item()?['requisitionNumberRawFromFile']),if(and(not(empty(item()?['requisitionNumberRawFromFile'])),isInt(item()?['requisitionNumberRawFromFile'])),concat('PR ',item()?['derivedProjectNumber'],'-',item()?['requisitionNumberRawFromFile']),if(and(startsWith(item()?['transactionPRCandidate'],item()?['derivedProjectNumber']),contains(item()?['transactionPRCandidate'],'-'),not(contains(item()?['transactionPRCandidate'],'&'))),concat('PR ',item()?['transactionPRCandidate']),''))),concat('PR ',item()?['derivedProjectNumber'],'-')),equals(length(split(if(and(startsWith(item()?['requisitionNumberRawFromFile'],item()?['derivedProjectNumber']),contains(item()?['requisitionNumberRawFromFile'],'-'),not(contains(item()?['requisitionNumberRawFromFile'],'&'))),concat('PR ',item()?['requisitionNumberRawFromFile']),if(and(not(empty(item()?['requisitionNumberRawFromFile'])),isInt(item()?['requisitionNumberRawFromFile'])),concat('PR ',item()?['derivedProjectNumber'],'-',item()?['requisitionNumberRawFromFile']),if(and(startsWith(item()?['transactionPRCandidate'],item()?['derivedProjectNumber']),contains(item()?['transactionPRCandidate'],'-'),not(contains(item()?['transactionPRCandidate'],'&'))),concat('PR ',item()?['transactionPRCandidate']),''))),'-')),2),isInt(last(split(if(and(startsWith(item()?['requisitionNumberRawFromFile'],item()?['derivedProjectNumber']),contains(item()?['requisitionNumberRawFromFile'],'-'),not(contains(item()?['requisitionNumberRawFromFile'],'&'))),concat('PR ',item()?['requisitionNumberRawFromFile']),if(and(not(empty(item()?['requisitionNumberRawFromFile'])),isInt(item()?['requisitionNumberRawFromFile'])),concat('PR ',item()?['derivedProjectNumber'],'-',item()?['requisitionNumberRawFromFile']),if(and(startsWith(item()?['transactionPRCandidate'],item()?['derivedProjectNumber']),contains(item()?['transactionPRCandidate'],'-'),not(contains(item()?['transactionPRCandidate'],'&'))),concat('PR ',item()?['transactionPRCandidate']),''))),'-'))),not(contains(item()?['fileNameLower'],concat(item()?['requisitionNumberRawFromFile'],' &'))),not(contains(item()?['fileNameLower'],concat(item()?['requisitionNumberRawFromFile'],' and ')))),if(and(startsWith(item()?['requisitionNumberRawFromFile'],item()?['derivedProjectNumber']),contains(item()?['requisitionNumberRawFromFile'],'-'),not(contains(item()?['requisitionNumberRawFromFile'],'&'))),concat('PR ',item()?['requisitionNumberRawFromFile']),if(and(not(empty(item()?['requisitionNumberRawFromFile'])),isInt(item()?['requisitionNumberRawFromFile'])),concat('PR ',item()?['derivedProjectNumber'],'-',item()?['requisitionNumberRawFromFile']),if(and(startsWith(item()?['transactionPRCandidate'],item()?['derivedProjectNumber']),contains(item()?['transactionPRCandidate'],'-'),not(contains(item()?['transactionPRCandidate'],'&'))),concat('PR ',item()?['transactionPRCandidate']),''))),'')"
        fileType = "@item()?['fileType']"
        functionalArea = "@item()?['functionalArea']"
        documentFamily = "@item()?['documentFamily']"
        classificationReason = "@coalesce(json('$classificationReasonMap')?[item()?['documentFamily']],'No verified classifier rule matched')"
    }

    $sourceActions["Select_Discovery_Records"] = [ordered]@{
        runAfter = [ordered]@{
            Select_Discovery_Classification = @("Succeeded")
        }
        type = "Select"
        inputs = [ordered]@{
            from = "@body('Select_Discovery_Classification')"
            select = $finalSelect
        }
    }

    $summaryAfterAction =
        "Select_Discovery_Records"

    if ($deploymentPhase -eq "REPAIR_PILOT") {
        $uniqueKeyPreflights =
            @(
                @{ Action = "Preflight_ERP_Projects_ProjectNumber"; List = $erpProjectsListId; Field = "ProjectNumber" },
                @{ Action = "Preflight_ERP_Requisitions_Title"; List = $erpRequisitionsListId; Field = "Title" },
                @{ Action = "Preflight_ERP_Source_Documents_Title"; List = $erpSourceDocumentsListId; Field = "Title" },
                @{ Action = "Preflight_ERP_Intake_Log_Title"; List = $erpIntakeLogListId; Field = "Title" }
            )

        # No $select here: selecting Choices on a Text column can return HTTP 400.
        $ingestionModePreflights =
            @(
                @{ Action = "Preflight_ERP_Source_Documents_IngestionMode"; List = $erpSourceDocumentsListId },
                @{ Action = "Preflight_ERP_Intake_Log_IngestionMode"; List = $erpIntakeLogListId }
            )

        $preflightRunAfter =
            [ordered]@{}

        $preflightConditions =
            @()

        foreach ($preflight in $uniqueKeyPreflights) {
            $sourceActions[$preflight.Action] =
                New-SPHttpGet `
                    "_api/web/lists(guid'$($preflight.List)')/fields/getbyinternalnameortitle('$($preflight.Field)')?`$select=InternalName,Indexed,EnforceUniqueValues" `
                    "Select_Discovery_Records"

            $preflightRunAfter[$preflight.Action] =
                @("Succeeded")

            $preflightConditions +=
                "equals(body('$($preflight.Action)')?['InternalName'],'$($preflight.Field)')"

            $preflightConditions +=
                "equals(body('$($preflight.Action)')?['EnforceUniqueValues'],true)"
        }

        foreach ($preflight in $ingestionModePreflights) {
            $sourceActions[$preflight.Action] =
                New-SPHttpGet `
                    "_api/web/lists(guid'$($preflight.List)')/fields/getbyinternalnameortitle('IngestionMode')" `
                    "Select_Discovery_Records"

            $preflightRunAfter[$preflight.Action] =
                @("Succeeded")

            $field =
                "body('$($preflight.Action)')"

            # Text accepts any value; Choice must list RECONCILIATION exactly
            # (array element match) or allow fill-in values.
            $preflightConditions +=
                "equals($($field)?['InternalName'],'IngestionMode')"

            $preflightConditions +=
                "or(" +
                "equals($($field)?['TypeAsString'],'Text')," +
                "and(" +
                "equals($($field)?['TypeAsString'],'Choice')," +
                "or(" +
                "contains(coalesce($($field)?['Choices'],json('[]')),'RECONCILIATION')," +
                "equals($($field)?['FillInChoice'],true))))"
        }

        $preflightDiagnostics =
            [ordered]@{}

        foreach ($preflight in @($uniqueKeyPreflights + $ingestionModePreflights)) {
            $preflightDiagnostics[$preflight.Action] =
                "@body('$($preflight.Action)')"
        }

        $sourceActions["Validate_Repair_Pilot_Preflight"] =
            [ordered]@{
                runAfter =
                    $preflightRunAfter

                type =
                    "If"

                expression =
                    "@and(" + ($preflightConditions -join ",") + ")"

                actions =
                    [ordered]@{
                        Repair_Pilot_Preflight_Passed =
                            New-Compose "UNIQUE_KEYS_AND_INGESTION_MODE_VERIFIED"
                    }

                else =
                    [ordered]@{
                        actions =
                            [ordered]@{
                                Repair_Pilot_Preflight_Diagnostics =
                                    New-Compose $preflightDiagnostics

                                Fail_Repair_Pilot_Preflight =
                                    New-Compose `
                                        "@int('REPAIR_PILOT_PREFLIGHT_FAILED')" `
                                        "Repair_Pilot_Preflight_Diagnostics"
                            }
                    }
            }

        $sourceActions["Filter_Repair_Pilot_Records"] =
            [ordered]@{
                runAfter =
                    New-RunAfter "Validate_Repair_Pilot_Preflight"

                type =
                    "Query"

                inputs =
                    [ordered]@{
                        from =
                            "@body('Select_Discovery_Records')"

                        where =
                            "@and(" +
                            "equals(item()?['sourceScope'],'SI_PROJECTS_600000')," +
                            "not(empty(item()?['projectNumber']))," +
                            "not(empty(item()?['projectFolder']))," +
                            "not(empty(item()?['sourceRecordKey']))," +
                            "not(empty(item()?['sourceEventKey'])))"
                    }
            }

        $sourceActions["Filter_Repair_Pilot_Requisition_Records"] =
            [ordered]@{
                runAfter =
                    New-RunAfter "Filter_Repair_Pilot_Records"

                type =
                    "Query"

                inputs =
                    [ordered]@{
                        from =
                            "@body('Filter_Repair_Pilot_Records')"

                        where =
                            "@not(empty(item()?['requisitionNumberCandidate']))"
                    }
            }

        $sourceActions["Take_Repair_Pilot_Records"] =
            New-Compose `
                $repairPilotTakeExpression `
                "Filter_Repair_Pilot_Requisition_Records"

        $previousInit =
            ""

        foreach ($counter in $repairPilotCounterVariables) {
            $sourceActions[$counter.InitAction] =
                [ordered]@{
                    runAfter =
                        New-RunAfter $previousInit

                    type =
                        "InitializeVariable"

                    inputs =
                        [ordered]@{
                            variables =
                                @(
                                    [ordered]@{
                                        name =
                                            $counter.Name

                                        type =
                                            "integer"

                                        value =
                                            0
                                    }
                                )
                        }
                }

            $previousInit =
                $counter.InitAction
        }

        $sourceActions["For_each_Repair_Pilot_Record"] =
            New-RepairPilotLoop

        $pilotCounts =
            [ordered]@{}

        foreach ($counter in $repairPilotCounterVariables) {
            $pilotCounts[$counter.Name] =
                "@variables('$($counter.Name)')"
        }

        $sourceActions["Repair_Pilot_Summary"] =
            [ordered]@{
                runAfter =
                    New-RunAfter `
                        "For_each_Repair_Pilot_Record" `
                        @("Succeeded", "Failed", "TimedOut", "Skipped")

                type =
                    "Compose"

                inputs =
                    [ordered]@{
                        mode =
                            "CREATE_MISSING_ONLY"

                        sourceScope =
                            "SI_PROJECTS_600000"

                        configuredLimit =
                            $repairPilotRecordLimit

                        requisitionPreference =
                            $repairPilotRequisitionPreference

                        preflightStatus =
                            "@actions('Validate_Repair_Pilot_Preflight')?['status']"

                        eligiblePilotRecordCount =
                            "@length(coalesce(actions('Filter_Repair_Pilot_Records')?['outputs']?['body'],json('[]')))"

                        selectedRecordCount =
                            "@length(coalesce(actions('Take_Repair_Pilot_Records')?['outputs'],json('[]')))"

                        loopStatus =
                            "@actions('For_each_Repair_Pilot_Record')?['status']"

                        counts =
                            $pilotCounts

                        existingRows =
                            "NEVER_UPDATED"

                        deletes =
                            0
                    }
            }

        $summaryAfterAction =
            "Repair_Pilot_Summary"
    }

    $sourceActions["Discovery_Summary"] = [ordered]@{
        runAfter =
            New-RunAfter $summaryAfterAction

        type = "Compose"
        inputs = [ordered]@{
            candidateFileCount = "@length(outputs('Merge_Source_Files'))"
            eligibleFileCount = "@length(body('Filter_Eligible_Source_Files'))"
            discoveryRecordCount = "@length(body('Select_Discovery_Records'))"
            discoveryMode = $deploymentPhase
            processingMode = "BULK_SELECT"
            writeActions = $(if ($deploymentPhase -eq "DISCOVERY") { 0 } else { "CREATE_MISSING_ONLY" })
            sourceReadStatuses = $sourceReadStatuses
        }
    }

    if ($deploymentPhase -eq "REPAIR_PILOT") {
        # A failed iteration, failed preflight, or empty selection must fail
        # the run instead of looking like a quiet success.
        $sourceActions["Enforce_Repair_Pilot_Outcome"] =
            [ordered]@{
                runAfter =
                    New-RunAfter "Discovery_Summary"

                type =
                    "If"

                expression =
                    "@and(" +
                    "equals(actions('For_each_Repair_Pilot_Record')?['status'],'Succeeded')," +
                    "greater(length(coalesce(actions('Take_Repair_Pilot_Records')?['outputs'],json('[]'))),0))"

                actions =
                    [ordered]@{
                        Repair_Pilot_Outcome_Passed =
                            New-Compose "REPAIR_PILOT_COMPLETED"
                    }

                else =
                    [ordered]@{
                        actions =
                            [ordered]@{
                                Fail_Repair_Pilot_Outcome =
                                    New-Compose "@int('REPAIR_PILOT_HAD_FAILURES_OR_SELECTED_NO_RECORDS')"
                            }
                    }
            }
    }

    return [ordered]@{
        '$schema' = "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#"
        contentVersion = "1.0.0.0"
        parameters = [ordered]@{}
        triggers = [ordered]@{
            Recurrence = [ordered]@{
                type = "Recurrence"
                recurrence = [ordered]@{
                    frequency = $recurrenceFrequency
                    interval = $recurrenceInterval
                }
            }
        }
        actions = $sourceActions
    }
}

$discoveryDefinition =
    New-DiscoveryDefinition $reconSourceScopes

$discoveryTrigger =
    $discoveryDefinition.triggers["Recurrence"]

if (
    $discoveryTrigger.recurrence.frequency -ne $recurrenceFrequency -or
    $discoveryTrigger.recurrence.interval -ne $recurrenceInterval -or
    $discoveryTrigger.Contains("runtimeConfiguration")
) {
    throw (
        "REGRESSION: Discovery must use the weekly safety recurrence " +
        "without trigger concurrency throttling."
    )
}

function Get-FlatActionEntries {

    param(
        [Parameter(Mandatory = $true)]
        [System.Collections.IDictionary]$ActionMap,

        [string]$ParentPath = ""
    )

    $entries = @()

    foreach ($actionName in $ActionMap.Keys) {

        $action = $ActionMap[$actionName]
        $path =
            if ([string]::IsNullOrWhiteSpace($ParentPath)) {
                $actionName
            }
            else {
                $ParentPath + "/" + $actionName
            }

        $entries +=
            [pscustomobject]@{
                Name = $actionName
                Path = $path
                Action = $action
            }

        if (
            $action.actions -is
            [System.Collections.IDictionary]
        ) {
            $entries +=
                Get-FlatActionEntries `
                    $action.actions `
                    $path
        }

        if (
            $action.else -and
            $action.else.actions -is
            [System.Collections.IDictionary]
        ) {
            $entries +=
                Get-FlatActionEntries `
                    $action.else.actions `
                    ($path + "/else")
        }
    }

    return $entries
}

$flatDiscoveryActions =
    @(Get-FlatActionEntries $discoveryDefinition.actions)

$duplicateActionNames =
    @(
        $flatDiscoveryActions |
        Group-Object `
            -Property Name |
        Where-Object {
            $_.Count -gt 1
        } |
        Select-Object `
            -ExpandProperty Name
    )

if ($duplicateActionNames.Count -gt 0) {
    throw (
        "REGRESSION: Power Automate requires globally unique action names. " +
        "Duplicates: " +
        ($duplicateActionNames -join ", ")
    )
}

$writeActionNames =
    @(
        $flatDiscoveryActions.Name |
        Where-Object {
            $_ -match "Create|Update|Delete|Post|Patch|Http|Write"
        }
    )

if ($reconDiscoveryReadOnly -and $writeActionNames.Count -gt 0) {
    throw (
        "REGRESSION: Discovery definition contains write-shaped action names: " +
        ($writeActionNames -join ", ")
    )
}

$writeOperationIds =
    @(
        $flatDiscoveryActions.Action |
        Where-Object {
            $_.type -eq "OpenApiConnection"
        } |
        ForEach-Object {
            $_.inputs.host.operationId
        } |
        Where-Object {
            $_ -notin @("GetFileItems")
        }
    )

if ($reconDiscoveryReadOnly -and $writeOperationIds.Count -gt 0) {
    throw (
        "REGRESSION: Discovery definition contains non-read SharePoint operations: " +
        ($writeOperationIds -join ", ")
    )
}

$sourceReadActions =
    @(
        $flatDiscoveryActions |
        Where-Object {
            $_.Action.type -eq "OpenApiConnection" -and
            $_.Action.inputs.host.operationId -eq "GetFileItems"
        }
    )

if (
    $sourceReadActions.Count -ne 3
) {
    throw "REGRESSION: Discovery must contain exactly three GetFileItems source reads."
}

foreach ($readAction in $sourceReadActions) {
    if (
        $readAction.Action.runtimeConfiguration.paginationPolicy.minimumItemCount `
            -ne $sharePointPaginationLimit
    ) {
        throw (
            "REGRESSION: Discovery source reads must use the verified " +
            $sharePointPaginationLimit +
            "-item SharePoint pagination limit."
        )
    }

    if ($readAction.Action.inputs.parameters.Contains("folderPath")) {
        throw (
            "REGRESSION: Discovery reads must query the selected library root. " +
            "The exported library IDs already define the approved source; " +
            "fabricated cross-library folder paths cause SharePoint 404 errors."
        )
    }
}

$requiredBulkActions = @(
    "Select_Discovery_Base",
    "Select_Discovery_Project_Context",
    "Select_Discovery_Project_Identity",
    "Select_Discovery_Derived_Context",
    "Select_Discovery_Classification",
    "Select_Discovery_Records"
)

foreach ($requiredAction in $requiredBulkActions) {
    if ($flatDiscoveryActions.Name -notcontains $requiredAction) {
        throw "REGRESSION: Bulk discovery action missing: $requiredAction"
    }
}

$foreachActions =
    @(
        $flatDiscoveryActions |
        Where-Object {
            $_.Action.type -eq "Foreach"
        }
    )

if ($reconDiscoveryReadOnly -and $foreachActions.Count -gt 0) {
    throw "REGRESSION: DISCOVERY must not emit a per-file Apply to each loop."
}

# ------------------------------------------------------------
# EXPRESSION SYNTAX VALIDATION
# ------------------------------------------------------------
# Parses every workflow expression with the Logic Apps grammar so a
# malformed expression fails the build instead of the Power Automate
# import. Grammar: literal | function '(' args ')' , followed by any number
# of ?['x'] / ['x'] / .name accessors.

$knownExpressionFunctions =
    @(
        "actions", "and", "body", "coalesce", "concat", "contains",
        "convertTimeZone", "createArray", "empty", "endsWith", "equals",
        "first", "formatDateTime", "greater", "greaterOrEquals", "if", "int",
        "isInt", "item", "items", "json", "last", "length", "less",
        "lessOrEquals", "not", "or", "outputs", "parameters", "replace",
        "skip", "split", "startsWith", "string", "substring", "take",
        "toLower", "toUpper", "trim", "union", "uriComponent", "utcNow",
        "variables", "sort", "workflow", "setProperty", "ticks", "addHours",
        "addMinutes"
    )

$script:paText = ""
$script:paPos = 0

function Skip-PAWhitespace {
    while (
        $script:paPos -lt $script:paText.Length -and
        [char]::IsWhiteSpace($script:paText[$script:paPos])
    ) {
        $script:paPos++
    }
}

function Read-PAIdentifier {
    $start = $script:paPos

    while (
        $script:paPos -lt $script:paText.Length -and (
            [char]::IsLetterOrDigit($script:paText[$script:paPos]) -or
            $script:paText[$script:paPos] -eq [char]'_'
        )
    ) {
        $script:paPos++
    }

    return $script:paText.Substring($start, $script:paPos - $start)
}

function Read-PAExpression {

    Skip-PAWhitespace

    if ($script:paPos -ge $script:paText.Length) {
        throw "unexpected end of expression"
    }

    $c = $script:paText[$script:paPos]

    if ($c -eq [char]"'") {
        $script:paPos++

        while ($true) {
            if ($script:paPos -ge $script:paText.Length) {
                throw "unterminated string literal"
            }

            if ($script:paText[$script:paPos] -eq [char]"'") {
                if (
                    $script:paPos + 1 -lt $script:paText.Length -and
                    $script:paText[$script:paPos + 1] -eq [char]"'"
                ) {
                    $script:paPos += 2
                    continue
                }

                $script:paPos++
                break
            }

            $script:paPos++
        }
    }
    elseif ([char]::IsDigit($c) -or $c -eq [char]'-') {
        $script:paPos++

        while (
            $script:paPos -lt $script:paText.Length -and (
                [char]::IsDigit($script:paText[$script:paPos]) -or
                $script:paText[$script:paPos] -eq [char]'.'
            )
        ) {
            $script:paPos++
        }
    }
    elseif ([char]::IsLetter($c)) {
        $name = Read-PAIdentifier
        Skip-PAWhitespace

        if (
            $script:paPos -lt $script:paText.Length -and
            $script:paText[$script:paPos] -eq [char]'('
        ) {
            if ($knownExpressionFunctions -cnotcontains $name) {
                throw "unknown function '$name'"
            }

            $script:paPos++
            Skip-PAWhitespace

            if (
                $script:paPos -lt $script:paText.Length -and
                $script:paText[$script:paPos] -eq [char]')'
            ) {
                $script:paPos++
            }
            else {
                while ($true) {
                    Read-PAExpression
                    Skip-PAWhitespace

                    if ($script:paPos -ge $script:paText.Length) {
                        throw "unclosed argument list for '$name'"
                    }

                    $separator = $script:paText[$script:paPos]
                    $script:paPos++

                    if ($separator -eq [char]')') {
                        break
                    }

                    if ($separator -ne [char]',') {
                        throw "expected ',' or ')' in '$name' at position $($script:paPos - 1)"
                    }
                }
            }
        }
        elseif ($name -notin @("true", "false", "null")) {
            throw "bare identifier '$name' at position $($script:paPos)"
        }
    }
    else {
        throw "unexpected '$c' at position $($script:paPos)"
    }

    while ($true) {
        Skip-PAWhitespace

        if ($script:paPos -ge $script:paText.Length) {
            return
        }

        $c = $script:paText[$script:paPos]

        if ($c -eq [char]'?') {
            $script:paPos++

            if (
                $script:paPos -ge $script:paText.Length -or
                $script:paText[$script:paPos] -notin @([char]'[', [char]'.')
            ) {
                throw "'?' must be followed by '[' or '.' at position $($script:paPos)"
            }

            $c = $script:paText[$script:paPos]
        }

        if ($c -eq [char]'[') {
            $script:paPos++
            Read-PAExpression
            Skip-PAWhitespace

            if (
                $script:paPos -ge $script:paText.Length -or
                $script:paText[$script:paPos] -ne [char]']'
            ) {
                throw "expected ']' at position $($script:paPos)"
            }

            $script:paPos++
        }
        elseif ($c -eq [char]'.') {
            $script:paPos++

            if (
                $script:paPos -ge $script:paText.Length -or
                -not [char]::IsLetter($script:paText[$script:paPos])
            ) {
                throw "expected property name after '.' at position $($script:paPos)"
            }

            $null = Read-PAIdentifier
        }
        else {
            return
        }
    }
}

function Test-PAWorkflowString {

    param([string]$Value)

    if ($Value.Length -lt 2 -or -not $Value.Contains("@")) {
        return
    }

    if ($Value.StartsWith("@@")) {
        return
    }

    if ($Value[0] -eq [char]'@' -and $Value[1] -ne [char]'{') {
        $script:paText = $Value.Substring(1)
        $script:paPos = 0
        Read-PAExpression
        Skip-PAWhitespace

        if ($script:paPos -ne $script:paText.Length) {
            throw "unexpected trailing text at position $($script:paPos)"
        }

        return
    }

    $searchFrom = 0

    while ($true) {
        $start = $Value.IndexOf("@{", $searchFrom)

        if ($start -lt 0) {
            return
        }

        $script:paText = $Value
        $script:paPos = $start + 2
        Read-PAExpression
        Skip-PAWhitespace

        if (
            $script:paPos -ge $Value.Length -or
            $Value[$script:paPos] -ne [char]'}'
        ) {
            throw "expected '}' closing '@{' at position $($script:paPos)"
        }

        $searchFrom = $script:paPos + 1
    }
}

$script:paCheckedCount = 0

function Test-PAWorkflowNode {

    param(
        $Node,
        [string]$Path
    )

    if ($null -eq $Node) {
        return
    }

    if ($Node -is [string]) {
        if ($Node.Contains("@")) {
            if ($Node.Length -gt 8192) {
                throw "REGRESSION: Workflow expression at $Path exceeds the 8192-character Power Automate limit."
            }

            try {
                Test-PAWorkflowString $Node
                $script:paCheckedCount++
            }
            catch {
                $preview =
                    if ($Node.Length -gt 200) {
                        $Node.Substring(0, 200) + "..."
                    }
                    else {
                        $Node
                    }

                throw (
                    "REGRESSION: Invalid workflow expression at " + $Path +
                    ": " + $_.Exception.Message + " :: " + $preview
                )
            }
        }

        return
    }

    if ($Node -is [System.Collections.IDictionary]) {
        foreach ($key in @($Node.Keys)) {
            Test-PAWorkflowNode $Node[$key] ($Path + "/" + $key)
        }

        return
    }

    if ($Node -is [System.Management.Automation.PSCustomObject]) {
        foreach ($property in $Node.PSObject.Properties) {
            Test-PAWorkflowNode $property.Value ($Path + "/" + $property.Name)
        }

        return
    }

    if ($Node -is [System.Collections.IEnumerable]) {
        $index = 0

        foreach ($element in $Node) {
            Test-PAWorkflowNode $element ($Path + "[" + $index + "]")
            $index++
        }
    }
}

# Prove the validator rejects the known failure shapes before trusting it.
foreach (
    $badProbe in @(
        "@equals(['InternalName'],'x')",
        "@{['x']}",
        "@equals(body('a')?['b'],'c'",
        "@notAFunction('x')"
    )
) {
    $probeRejected = $false

    try {
        Test-PAWorkflowString $badProbe
    }
    catch {
        $probeRejected = $true
    }

    if (-not $probeRejected) {
        throw "REGRESSION: Expression validator accepted a malformed probe: $badProbe"
    }
}

Test-PAWorkflowString "@and(equals(body('a')?['b'],'c''d'),not(empty(items('x')?['y'])))"
Test-PAWorkflowString "Title eq '@{items('x')?['y']}' and z"

Test-PAWorkflowNode $discoveryDefinition.actions "actions"

if ($script:paCheckedCount -lt 100) {
    throw "REGRESSION: Expression validator checked too few expressions to be meaningful."
}

Write-Host ("Workflow expression syntax check: " + $script:paCheckedCount + " expressions PASS") -ForegroundColor Green

if ($deploymentPhase -eq "REPAIR_PILOT") {
    if (
        $foreachActions.Count -ne 1 -or
        $foreachActions[0].Name -ne "For_each_Repair_Pilot_Record" -or
        $foreachActions[0].Action.runtimeConfiguration.concurrency.repetitions -ne 1
    ) {
        throw "REGRESSION: Repair pilot must use exactly one sequential write loop."
    }

    $allowedPilotOperations =
        @("GetFileItems", "GetItems", "PostItem", "HttpRequest")

    $unsupportedPilotOperations =
        @(
            $flatDiscoveryActions.Action |
            Where-Object {
                $_.type -eq "OpenApiConnection"
            } |
            ForEach-Object {
                $_.inputs.host.operationId
            } |
            Where-Object {
                $_ -notin $allowedPilotOperations
            } |
            Select-Object -Unique
        )

    if ($unsupportedPilotOperations.Count -gt 0) {
        throw (
            "REGRESSION: Repair pilot contains unsupported connector operations: " +
            ($unsupportedPilotOperations -join ", ")
        )
    }

    if (
        $discoveryDefinition.actions["Take_Repair_Pilot_Records"].inputs -ne
            $repairPilotTakeExpression -or
        $repairPilotTakeExpression -notmatch "^@take\(union\(take\(body\('Filter_Repair_Pilot_Requisition_Records'\),\d+\),body\('Filter_Repair_Pilot_Records'\)\),$repairPilotRecordLimit\)$" -or
        $repairPilotRecordLimit -lt 1 -or
        $repairPilotRecordLimit -gt 1000 -or
        $repairPilotRequisitionPreference -lt 0 -or
        $repairPilotRequisitionPreference -gt $repairPilotRecordLimit
    ) {
        throw "REGRESSION: Repair pilot record cap is missing or incorrect."
    }

    # Windows PowerShell 5.1 escapes ' & < > as \u0027 etc.; PowerShell 7
    # does not. Normalise so the text checks below behave the same in both.
    $pilotDefinitionJson =
        (
            $discoveryDefinition |
            ConvertTo-Json `
                -Depth 100
        ) `
            -replace '\\u0027', "'" `
            -replace '\\u0026', '&' `
            -replace '\\u003c', '<' `
            -replace '\\u003e', '>'

    if (
        -not $pilotDefinitionJson.Contains(
            "items('For_each_Repair_Pilot_Record')?['sourceRecordKey']"
        ) -or
        $pilotDefinitionJson.Contains("@{['")
    ) {
        throw "REGRESSION: Repair pilot item references are missing or malformed."
    }

    foreach (
        $preflightAction in @(
            "Preflight_ERP_Projects_ProjectNumber",
            "Preflight_ERP_Requisitions_Title",
            "Preflight_ERP_Source_Documents_Title",
            "Preflight_ERP_Intake_Log_Title",
            "Preflight_ERP_Source_Documents_IngestionMode",
            "Preflight_ERP_Intake_Log_IngestionMode",
            "Validate_Repair_Pilot_Preflight"
        )
    ) {
        if ($flatDiscoveryActions.Name -notcontains $preflightAction) {
            throw "REGRESSION: Repair pilot preflight action missing: $preflightAction"
        }
    }

    # Every item() field a pilot filter reads must exist on the final
    # discovery record; a misspelt field silently selects zero records.
    $finalRecordFields =
        @($discoveryDefinition.actions["Select_Discovery_Records"].inputs.select.Keys)

    foreach (
        $pilotFilter in @(
            "Filter_Repair_Pilot_Records",
            "Filter_Repair_Pilot_Requisition_Records"
        )
    ) {
        $filterWhere =
            $discoveryDefinition.actions[$pilotFilter].inputs.where

        $filterFields =
            @(
                [regex]::Matches($filterWhere, "item\(\)\?\['([^']+)'\]") |
                ForEach-Object {
                    $_.Groups[1].Value
                } |
                Select-Object -Unique
            )

        $missingFilterFields =
            @($filterFields | Where-Object { $_ -notin $finalRecordFields })

        if ($filterFields.Count -eq 0 -or $missingFilterFields.Count -gt 0) {
            throw (
                "REGRESSION: $pilotFilter references fields absent from " +
                "Select_Discovery_Records: " + ($missingFilterFields -join ", ")
            )
        }
    }

    $loopItemFields =
        @(
            [regex]::Matches(
                $pilotDefinitionJson,
                "items\('For_each_Repair_Pilot_Record'\)\?\['([^']+)'\]"
            ) |
            ForEach-Object {
                $_.Groups[1].Value
            } |
            Select-Object -Unique
        )

    $missingLoopFields =
        @($loopItemFields | Where-Object { $_ -notin $finalRecordFields })

    if ($loopItemFields.Count -lt 10 -or $missingLoopFields.Count -gt 0) {
        throw (
            "REGRESSION: Repair pilot loop reads fields absent from " +
            "Select_Discovery_Records: " + ($missingLoopFields -join ", ")
        )
    }

    # Every action referenced by actions()/body()/outputs() must exist.
    $flatActionNames =
        @($flatDiscoveryActions.Name)

    $referencedActionNames =
        @(
            [regex]::Matches(
                $pilotDefinitionJson,
                "(?:actions|body|outputs)\('([^']+)'\)"
            ) |
            ForEach-Object {
                $_.Groups[1].Value
            } |
            Select-Object -Unique
        )

    if ($referencedActionNames.Count -lt 20) {
        throw "REGRESSION: Repair pilot action-reference scan found too few references to be meaningful."
    }

    $danglingActionReferences =
        @(
            $referencedActionNames |
            Where-Object {
                $_ -notin $flatActionNames
            }
        )

    if ($danglingActionReferences.Count -gt 0) {
        throw (
            "REGRESSION: Repair pilot references undefined actions: " +
            ($danglingActionReferences -join ", ")
        )
    }

    $initializedVariables =
        @(
            $flatDiscoveryActions |
            Where-Object {
                $_.Action.type -eq "InitializeVariable"
            } |
            ForEach-Object {
                $_.Action.inputs.variables[0].name
            }
        )

    $incrementEntries =
        @(
            $flatDiscoveryActions |
            Where-Object {
                $_.Action.type -eq "IncrementVariable"
            }
        )

    $badIncrements =
        @(
            $incrementEntries |
            Where-Object {
                $_.Action.inputs.name -notin $initializedVariables -or
                $_.Path -notlike "For_each_Repair_Pilot_Record/*"
            }
        )

    $initializedOutsideRoot =
        @(
            $flatDiscoveryActions |
            Where-Object {
                $_.Action.type -eq "InitializeVariable" -and
                $_.Path.Contains("/")
            }
        )

    if (
        $badIncrements.Count -gt 0 -or
        $initializedOutsideRoot.Count -gt 0 -or
        $initializedVariables.Count -ne $repairPilotCounterVariables.Count -or
        $incrementEntries.Count -eq 0
    ) {
        throw "REGRESSION: Repair pilot counters must be root-initialized and incremented only inside the loop."
    }

    $gatePath =
        "For_each_Repair_Pilot_Record/Gate_Pilot_Record_On_Intake_Event"

    $writeEntries =
        @(
            $flatDiscoveryActions |
            Where-Object {
                $_.Action.type -eq "OpenApiConnection" -and (
                    $_.Action.inputs.host.operationId -eq "PostItem" -or
                    $_.Action.inputs.parameters."parameters/method" -eq "POST"
                )
            }
        )

    $ungatedWrites =
        @(
            $writeEntries |
            Where-Object {
                $_.Path -notlike "$gatePath/*" -or
                $_.Path -like "$gatePath/else/*"
            }
        )

    if ($writeEntries.Count -ne 4 -or $ungatedWrites.Count -gt 0) {
        throw (
            "REGRESSION: Repair pilot must have exactly four create requests, " +
            "all inside the missing-intake-event gate. Ungated: " +
            (($ungatedWrites.Path) -join ", ")
        )
    }

    foreach (
        $requiredAction in @(
            "Pilot_Project_Create_Outcome",
            "Pilot_Source_Document_Create_Outcome",
            "Pilot_Requisition_Create_Outcome",
            "Pilot_Intake_Event_Create_Outcome",
            "Repair_Pilot_Summary",
            "Enforce_Repair_Pilot_Outcome"
        )
    ) {
        if ($flatDiscoveryActions.Name -notcontains $requiredAction) {
            throw "REGRESSION: Repair pilot action missing: $requiredAction"
        }
    }
}

if (
    $flow1ClassificationRules.Count -ne 34 -or
    @($flow1ClassificationRules.Family | Select-Object -Unique).Count -ne 34 -or
    $flow1ClassificationRules[-1].Family -ne "TRANSMITTAL_SUPPORT"
) {
    throw "REGRESSION: Live Intake v1.0.8 classifier parity requires 34 ordered unique families."
}

$eligibleFilter =
    $discoveryDefinition.actions["Filter_Eligible_Source_Files"].inputs.where

if ($eligibleFilter -notmatch "isApprovedPath") {
    throw "REGRESSION: Discovery must reject files outside approved source paths."
}

$taggedSourceScopes =
    @(
        $discoveryDefinition.actions.Keys |
        Where-Object {
            $_ -like "Tag_Get_*"
        } |
        ForEach-Object {
            $discoveryDefinition.actions[$_].inputs.select.sourceScope
        } |
        Select-Object -Unique
    )

if (
    $taggedSourceScopes.Count -ne 3 -or
    $taggedSourceScopes -notcontains $flow1SourceRecordKeyScope -or
    $taggedSourceScopes -notcontains $siaSourceRecordKeyScope -or
    $taggedSourceScopes -notcontains $amsSourceRecordKeyScope
) {
    throw "REGRESSION: Each resolved SharePoint library requires a unique source scope."
}

$eligibleSummaryCount =
    $discoveryDefinition.actions["Discovery_Summary"].inputs.eligibleFileCount

if ($eligibleSummaryCount -ne "@length(body('Filter_Eligible_Source_Files'))") {
    throw (
        "REGRESSION: Discovery summary must count the Filter array body, " +
        "not the action output wrapper."
    )
}

$recordSummaryCount =
    $discoveryDefinition.actions["Discovery_Summary"].inputs.discoveryRecordCount

if ($recordSummaryCount -ne "@length(body('Select_Discovery_Records'))") {
    throw "REGRESSION: Discovery summary must count the bulk record output."
}

foreach (
    $noiseLiteral in @(
        "~$",
        "._",
        ".tmp",
        ".temp",
        "thumbs.db",
        "desktop.ini",
        ".ds_store"
    )
) {
    if (
        $eligibleFilter.IndexOf(
            $noiseLiteral,
            [System.StringComparison]::OrdinalIgnoreCase
        ) -lt 0
    ) {
        throw "REGRESSION: Discovery source-noise filter missing: $noiseLiteral"
    }
}

$baseSelect =
    $discoveryDefinition.actions["Select_Discovery_Base"].inputs.select

if (
    $baseSelect.sourceRecordKey -notmatch
        "item\(\)\?\['sourceScope'\]"
) {
    throw "REGRESSION: Source Record Key must use explicit source scope tagging."
}

if (
    $baseSelect.sourceEventKey -notmatch
        "\|v=" -or
    $baseSelect.sourceEventKey -notmatch
        "\|m="
) {
    throw "REGRESSION: Source Event Key must include version and modified time."
}

$classificationSelect =
    $discoveryDefinition.actions[
        "Select_Discovery_Classification"
    ].inputs.select

if ($classificationSelect["documentFamily"].Length -gt 8192 -or
    $discoveryDefinition.actions["Select_Discovery_Records"].inputs.select["classificationReason"].Length -gt 8192) {
    throw "REGRESSION: Classification expressions exceed the Power Automate expression limit."
}

$finalRecordSelect =
    $discoveryDefinition.actions["Select_Discovery_Records"].inputs.select

$requiredDiscoveryFields = @(
    "sourceScope",
    "sourceRecordKey",
    "sourceEventKey",
    "sourceItemId",
    "fileName",
    "sourcePath",
    "sourceModified",
    "sourceVersion",
    "sourceUniqueId",
    "sourceRawLink",
    "sourceDocumentUrl",
    "projectFolder",
    "projectNumber",
    "projectName",
    "procurementState",
    "transactionFolder",
    "poCandidate",
    "prContextPresent",
    "prCandidate",
    "requisitionNumberCandidate",
    "fileType",
    "functionalArea",
    "documentFamily",
    "classificationReason"
)

if (
    $finalRecordSelect.Count -ne $requiredDiscoveryFields.Count -or
    @(
        $requiredDiscoveryFields |
        Where-Object {
            -not $finalRecordSelect.Contains($_)
        }
    ).Count -gt 0
) {
    throw "REGRESSION: Bulk discovery record no longer matches the parity field contract."
}

function New-BackfillGuard {
    param(
        [string]$Condition,
        [string]$After,
        [string]$Failure
    )

    return [ordered]@{
        type = "If"
        runAfter = New-RunAfter $After
        expression = $Condition
        actions = [ordered]@{
            ($Failure + "_Passed") = New-Compose "VERIFIED"
        }
        else = [ordered]@{
            actions = [ordered]@{
                $Failure = New-Compose ("@int('" + $Failure + "')")
            }
        }
    }
}

function New-CheckpointMerge {
    param(
        [string]$Uri,
        [string]$ETag,
        [System.Collections.IDictionary]$Body,
        [string]$After
    )

    $action = New-SPHttpGet $Uri $After
    $action.inputs.parameters["parameters/method"] = "POST"
    $action.inputs.parameters["parameters/headers"] = [ordered]@{
        Accept = "application/json;odata=nometadata"
        "Content-Type" = "application/json;odata=nometadata"
        "X-HTTP-Method" = "MERGE"
        "IF-MATCH" = $ETag
    }
    # The SharePoint HttpRequest body is a string parameter; nested "@" values
    # in an object body are sent literally, so build the JSON in one expression.
    $json = "json('{}')"
    foreach ($key in $Body.Keys) {
        $value = [string]$Body[$key]
        if ($value.StartsWith("@")) {
            $value = $value.Substring(1)
        }
        else {
            $value = "'" + $value.Replace("'", "''") + "'"
        }
        $json = "setProperty($json,'$key',$value)"
    }
    $action.inputs.parameters["parameters/body"] = "@string($json)"
    # Retrying an ambiguous compare-and-swap cannot establish ownership.
    $action.inputs["retryPolicy"] = [ordered]@{ type = "none" }
    return $action
}

function Enable-ResumableBackfill {
    param([System.Collections.IDictionary]$Definition)

    $original = $Definition.actions
    $controlUri = "_api/web/lists/getbytitle('$backfillCheckpointListTitle')"
    $row = "body('Read_Backfill_Checkpoint')?['d']"
    $cursor = "int($($row)?['LastItemID'])"
    $owner = "outputs('Backfill_Lock_Token')"
    $claimedAt = "last(split($owner,'|'))"
    $priorOwner = "coalesce($($row)?['RunOwner'],'')"
    $allStatuses = @("Succeeded", "Failed", "TimedOut", "Skipped")
    $root = [ordered]@{}
    $work = [ordered]@{}

    # Power Automate requires variable initialization at the workflow root.
    foreach ($name in $original.Keys) {
        if ($original[$name].type -eq "InitializeVariable") {
            $root[$name] = $original[$name]
        }
        else {
            $work[$name] = $original[$name]
        }
    }

    $schemaAfter = [ordered]@{}
    foreach ($field in @("Title", "LastItemID", "RunOwner")) {
        $name = "Preflight_Control_" + $field
        $root[$name] = New-SPHttpGet "$controlUri/fields/getbyinternalnameortitle('$field')"
        $schemaAfter[$name] = @("Succeeded")
    }
    $root["Validate_Control_Schema"] = New-BackfillGuard (
        "@and(" +
        "equals(body('Preflight_Control_Title')?['InternalName'],'Title')," +
        "equals(body('Preflight_Control_Title')?['TypeAsString'],'Text')," +
        "equals(body('Preflight_Control_Title')?['EnforceUniqueValues'],true)," +
        "equals(body('Preflight_Control_Title')?['Indexed'],true)," +
        "equals(body('Preflight_Control_LastItemID')?['InternalName'],'LastItemID')," +
        "equals(body('Preflight_Control_LastItemID')?['TypeAsString'],'Number')," +
        "equals(body('Preflight_Control_RunOwner')?['InternalName'],'RunOwner')," +
        "equals(body('Preflight_Control_RunOwner')?['TypeAsString'],'Text'))"
    ) "" "CONTROL_SCHEMA_INVALID"
    $root["Validate_Control_Schema"].runAfter = $schemaAfter
    $root["Find_Backfill_Checkpoint"] = New-SPHttpGet (
        "$controlUri/items?`$select=Id&`$filter=Title eq 'SI_PROJECTS_600000'&`$top=2"
    ) "Validate_Control_Schema"
    $root["Validate_Checkpoint_Count"] = New-BackfillGuard (
        "@equals(length(body('Find_Backfill_Checkpoint')?['value']),1)"
    ) "Find_Backfill_Checkpoint" "CONTROL_ROW_MISSING_OR_DUPLICATE"
    $itemUri = "$controlUri/items(@{first(body('Find_Backfill_Checkpoint')?['value'])?['Id']})"
    $root["Read_Backfill_Checkpoint"] = New-SPHttpGet $itemUri "Validate_Checkpoint_Count"
    $root["Read_Backfill_Checkpoint"].inputs.parameters["parameters/headers"].Accept =
        "application/json;odata=verbose"
    # A legacy owner without "|<UTC>" has no claim time and counts as abandoned.
    $root["Backfill_Existing_Lock_At"] = New-Compose (
        "@if(contains($priorOwner,'|'),last(split($priorOwner,'|')),'1900-01-01T00:00:00Z')"
    ) "Read_Backfill_Checkpoint"
    $root["Validate_Checkpoint_Format"] = New-BackfillGuard (
        "@and(isInt(string($($row)?['LastItemID']))," +
        "not(empty($($row)?['__metadata']?['etag']))," +
        "equals($($row)?['Title'],'SI_PROJECTS_600000')," +
        "or(empty($priorOwner)," +
        "less(ticks(outputs('Backfill_Existing_Lock_At')),ticks(addHours(utcNow(),-$backfillLockExpiryHours)))))"
    ) "Backfill_Existing_Lock_At" "CONTROL_CHECKPOINT_INVALID_OR_LOCKED"
    $root["Validate_Checkpoint_Range"] = New-BackfillGuard (
        "@greaterOrEquals($cursor,0)"
    ) "Validate_Checkpoint_Format" "CONTROL_CURSOR_NEGATIVE"
    $root["Backfill_Lock_Token"] = New-Compose (
        "@concat(workflow()?['run']?['name'],'|',utcNow())"
    ) "Validate_Checkpoint_Range"
    $root["Claim_Backfill_Run"] = New-CheckpointMerge $itemUri (
        "@$($row)?['__metadata']?['etag']"
    ) ([ordered]@{ RunOwner = "@$owner" }) "Backfill_Lock_Token"
    $root["Read_Backfill_Claim"] = New-SPHttpGet $itemUri "Claim_Backfill_Run"
    $root["Read_Backfill_Claim"].inputs.parameters["parameters/headers"].Accept =
        "application/json;odata=verbose"
    $root["Validate_Backfill_Claim"] = New-BackfillGuard (
        "@and(equals(body('Read_Backfill_Claim')?['d']?['RunOwner'],$owner)," +
        "equals(body('Read_Backfill_Claim')?['d']?['LastItemID'],$($row)?['LastItemID']))"
    ) "Read_Backfill_Claim" "CONTROL_CLAIM_NOT_VERIFIED"

    # Only SI Projects has a proven write path. Do not scan other libraries here.
    foreach ($name in @("Get_SIA_Bids_SIA_Files", "Get_SIA_Bids_AMS_Files")) {
        $work.Remove($name)
        $work.Remove("Normalize_" + $name)
        $work.Remove("Tag_" + $name)
    }
    $read = $work["Get_SI_Projects_Files"]
    $read.Remove("runtimeConfiguration")
    $read.inputs.parameters['$filter'] = "ID gt @{$cursor} and FSObjType eq 0"
    $read.inputs.parameters['$orderby'] = "ID asc"
    $read.inputs.parameters['$top'] = $backfillBatchSize
    $read.runAfter = [ordered]@{}

    $work["Backfill_Invalid_Raw_Items"] = [ordered]@{
        type = "Query"
        runAfter = New-RunAfter "Get_SI_Projects_Files"
        inputs = [ordered]@{
            from = "@body('Get_SI_Projects_Files')?['value']"
            where = "@or(not(isInt(string(item()?['ID']))),empty(item()?['Modified']))"
        }
    }
    $work["Validate_Backfill_Raw_Items"] = New-BackfillGuard (
        "@and(equals(length(body('Backfill_Invalid_Raw_Items')),0)," +
        "lessOrEquals(length(body('Get_SI_Projects_Files')?['value']),$backfillBatchSize))"
    ) "Backfill_Invalid_Raw_Items" "BACKFILL_INVALID_SOURCE_PAGE"
    $work["Backfill_Page_IDs"] = [ordered]@{
        type = "Select"
        runAfter = New-RunAfter "Validate_Backfill_Raw_Items"
        inputs = [ordered]@{
            from = "@body('Get_SI_Projects_Files')?['value']"
            select = "@int(item()?['ID'])"
        }
    }
    $work["Backfill_Out_Of_Range_IDs"] = [ordered]@{
        type = "Query"
        runAfter = New-RunAfter "Backfill_Page_IDs"
        inputs = [ordered]@{
            from = "@body('Backfill_Page_IDs')"
            where = "@lessOrEquals(item(),$cursor)"
        }
    }
    $work["Validate_Backfill_Page_Order"] = New-BackfillGuard (
        "@and(equals(length(body('Backfill_Out_Of_Range_IDs')),0)," +
        "equals(body('Backfill_Page_IDs'),sort(body('Backfill_Page_IDs')))," +
        "equals(length(body('Backfill_Page_IDs')),length(union(body('Backfill_Page_IDs'),body('Backfill_Page_IDs')))))"
    ) "Backfill_Out_Of_Range_IDs" "BACKFILL_ID_FILTER_OR_ORDER_NOT_SUPPORTED"
    $work["Normalize_Get_SI_Projects_Files"].runAfter = New-RunAfter "Validate_Backfill_Page_Order"
    $work["Normalize_Get_SI_Projects_Files"].inputs = "@body('Get_SI_Projects_Files')?['value']"
    $work["Merge_Source_Files"].runAfter = New-RunAfter "Tag_Get_SI_Projects_Files"
    $work["Merge_Source_Files"].inputs = "@body('Tag_Get_SI_Projects_Files')"
    $work["Backfill_Skipped_Noise"] = [ordered]@{
        type = "Query"
        runAfter = New-RunAfter "Filter_Eligible_Source_Files"
        inputs = [ordered]@{
            from = "@outputs('Merge_Source_Files')"
            where = "@not(contains(body('Filter_Eligible_Source_Files'),item()))"
        }
    }
    $work["Backfill_Unresolved_Records"] = [ordered]@{
        type = "Query"
        runAfter = New-RunAfter "Filter_Repair_Pilot_Records"
        inputs = [ordered]@{
            from = "@body('Select_Discovery_Records')"
            where = "@not(contains(body('Filter_Repair_Pilot_Records'),item()))"
        }
    }
    $work["Validate_Backfill_Record_Coverage"] = New-BackfillGuard (
        "@equals(length(body('Backfill_Unresolved_Records')),0)"
    ) "Backfill_Unresolved_Records" "BACKFILL_UNRESOLVED_IDENTITIES"
    $work["Take_Repair_Pilot_Records"].inputs = "@body('Filter_Repair_Pilot_Records')"
    $work["Take_Repair_Pilot_Records"].runAfter = New-RunAfter "Validate_Backfill_Record_Coverage"

    $loop = $work["For_each_Repair_Pilot_Record"]
    $loop.runAfter = [ordered]@{}
    # Stop writing well before the lock expires so a throttled run can never
    # overlap a run that legitimately takes over an expired lock.
    $loopActions = [ordered]@{}
    $loopActions["Check_Backfill_Run_Deadline"] = New-BackfillGuard (
        "@less(ticks(utcNow()),ticks(addMinutes($claimedAt,$backfillRunDeadlineMinutes)))"
    ) "" "BACKFILL_RUN_DEADLINE_REACHED"
    $loopActions["Check_Backfill_Run_Deadline"].runAfter = [ordered]@{}
    foreach ($name in $loop.actions.Keys) {
        $loopActions[$name] = $loop.actions[$name]
    }
    $loopActions["Count_Pilot_Record_Processed"].runAfter = New-RunAfter "Check_Backfill_Run_Deadline"
    $loop.actions = $loopActions
    # An existing failed event is not a completion receipt for checkpointing.
    $existingActions = $loop.actions["Gate_Pilot_Record_On_Intake_Event"].else.actions
    $existingActions["Validate_Backfill_Existing_Event"] = New-BackfillGuard (
        "@and(equals(first(body('Find_Pilot_Intake_Event')?['value'])?['ProcessStatus'],'SUCCESS')," +
        "equals(first(body('Find_Pilot_Intake_Event')?['value'])?['SourceRecordKey']," +
        "items('For_each_Repair_Pilot_Record')?['sourceRecordKey']))"
    ) "Count_Pilot_Event_Recorded_Not_Success" "BACKFILL_EXISTING_EVENT_NOT_SUCCESS"
    $work.Remove("For_each_Repair_Pilot_Record")
    $work["Backfill_Write_Mode"] = [ordered]@{
        type = "If"
        expression = $(if ($backfillValidationOnly) { "@equals(1,0)" } else { "@equals(1,1)" })
        runAfter = New-RunAfter "Take_Repair_Pilot_Records"
        actions = [ordered]@{ For_each_Repair_Pilot_Record = $loop }
        else = [ordered]@{
            actions = [ordered]@{ Backfill_Validation_Only = New-Compose "NO_BUSINESS_WRITES_OR_CURSOR_ADVANCE" }
        }
    }
    $summary = $work["Repair_Pilot_Summary"]
    $summary.runAfter = New-RunAfter "Backfill_Write_Mode" $allStatuses
    $summary.inputs.configuredLimit = $backfillBatchSize
    $summary.inputs.requisitionPreference = 0
    $summary.inputs["validationOnly"] = $backfillValidationOnly
    $work["Discovery_Summary"].inputs.sourceReadStatuses = [ordered]@{
        Get_SI_Projects_Files = "@actions('Get_SI_Projects_Files').status"
    }
    $work["Enforce_Repair_Pilot_Outcome"].expression =
        if ($backfillValidationOnly) {
            "@equals(actions('Backfill_Write_Mode')?['status'],'Succeeded')"
        }
        else {
            "@and(equals(actions('Backfill_Write_Mode')?['status'],'Succeeded')," +
            "equals(actions('For_each_Repair_Pilot_Record')?['status'],'Succeeded')," +
            "equals(variables('PilotEventsAlreadyRecordedNotSuccess'),0))"
        }

    $root["Backfill_Work"] = [ordered]@{
        type = "Scope"
        runAfter = New-RunAfter "Validate_Backfill_Claim"
        actions = $work
    }
    $root["Backfill_Work"].runAfter[$repairPilotCounterVariables[-1].InitAction] = @("Succeeded")
    $root["Read_Backfill_Release"] = New-SPHttpGet $itemUri
    $root["Read_Backfill_Release"].runAfter = New-RunAfter "Backfill_Work" @("Succeeded", "Failed", "TimedOut")
    $root["Read_Backfill_Release"].inputs.parameters["parameters/headers"].Accept =
        "application/json;odata=verbose"
    $root["Validate_Backfill_Release_Owner"] = New-BackfillGuard (
        "@and(equals(body('Read_Backfill_Release')?['d']?['RunOwner'],$owner)," +
        "equals(body('Read_Backfill_Release')?['d']?['LastItemID'],$($row)?['LastItemID']))"
    ) "Read_Backfill_Release" "CONTROL_OWNER_OR_CURSOR_CHANGED"
    $root["Backfill_Next_Cursor"] = New-Compose (
        "@if(and(equals(actions('Backfill_Work')?['status'],'Succeeded')," +
        $(if ($backfillValidationOnly) { "equals(1,0)" } else { "equals(1,1)" }) +
        "),if(empty(body('Get_SI_Projects_Files')?['value']),$cursor," +
        "int(last(body('Get_SI_Projects_Files')?['value'])?['ID'])),$cursor)"
    ) "Validate_Backfill_Release_Owner"
    $root["Commit_Backfill_Checkpoint"] = New-CheckpointMerge $itemUri (
        "@body('Read_Backfill_Release')?['d']?['__metadata']?['etag']"
    ) ([ordered]@{
        LastItemID = "@outputs('Backfill_Next_Cursor')"
        RunOwner = ""
    }) "Backfill_Next_Cursor"
    $root["Backfill_Summary"] = New-Compose ([ordered]@{
        sourceScope = "SI_PROJECTS_600000"
        validationOnly = $backfillValidationOnly
        pageSize = $backfillBatchSize
        previousCursor = "@$cursor"
        lockToken = "@$owner"
        expiredLockTakenOver = "@not(empty($priorOwner))"
        previousLockOwner = "@$priorOwner"
        lockExpiryHours = $backfillLockExpiryHours
        runDeadlineMinutes = $backfillRunDeadlineMinutes
        committedCursor = "@outputs('Backfill_Next_Cursor')"
        workStatus = "@actions('Backfill_Work')?['status']"
        rawPageCount = "@length(coalesce(body('Get_SI_Projects_Files')?['value'],json('[]')))"
        atEndOfLibraryAtRead = "@and(equals(actions('Backfill_Work')?['status'],'Succeeded'),empty(body('Get_SI_Projects_Files')?['value']))"
        skippedNoise = "@coalesce(body('Backfill_Skipped_Noise'),json('[]'))"
        unresolvedRecords = "@coalesce(body('Backfill_Unresolved_Records'),json('[]'))"
        businessCounts = $summary.inputs.counts
        businessRowsUpdated = 0
        deletes = 0
    }) "Commit_Backfill_Checkpoint"
    $root["Enforce_Backfill_Result"] = [ordered]@{
        type = "If"
        runAfter = New-RunAfter "Backfill_Summary"
        expression = "@equals(actions('Backfill_Work')?['status'],'Succeeded')"
        actions = [ordered]@{ Backfill_Page_Completed = New-Compose "PAGE_COMPLETED_AND_LOCK_RELEASED" }
        else = [ordered]@{
            actions = [ordered]@{
                Fail_Backfill_Page = [ordered]@{
                    type = "Terminate"
                    inputs = [ordered]@{
                        runStatus = "Failed"
                        runError = [ordered]@{ code = "BACKFILL_PAGE_FAILED"; message = "Cursor unchanged. Review Backfill_Work and diagnostics; retry after fixing the cause." }
                    }
                }
            }
        }
    }
    $Definition.actions = $root
}

if ($resumableBackfillEnabled) {
    Enable-ResumableBackfill $discoveryDefinition
    Test-PAWorkflowNode $discoveryDefinition.actions "resumableActions"
    $backfillEntries = @(Get-FlatActionEntries $discoveryDefinition.actions)
    $backfillNames = @($backfillEntries.Name)
    if (@($backfillNames | Select-Object -Unique).Count -ne $backfillNames.Count) {
        throw "REGRESSION: Resumable action names must be globally unique."
    }
    $backfillJson = ($discoveryDefinition.actions | ConvertTo-Json -Depth 100) -replace '\\u0027', "'"
    foreach ($match in [regex]::Matches($backfillJson, "(?:actions|body|outputs)\('([^']+)'\)")) {
        if ($match.Groups[1].Value -notin $backfillNames) {
            throw "REGRESSION: Undefined resumable action reference: $($match.Groups[1].Value)"
        }
    }
    $backfillReads = @($backfillEntries | Where-Object { $_.Action.inputs.host.operationId -eq "GetFileItems" })
    if ($backfillReads.Count -ne 1 -or
        $backfillReads[0].Name -ne "Get_SI_Projects_Files" -or
        $backfillReads[0].Action.inputs.parameters['$orderby'] -ne "ID asc" -or
        $backfillReads[0].Action.inputs.parameters['$top'] -ne $backfillBatchSize -or
        $backfillReads[0].Action.Contains("runtimeConfiguration")) {
        throw "REGRESSION: Backfill must use one bounded, ordered SI Projects source page."
    }
    foreach ($entry in $backfillEntries) {
        $action = $entry.Action
        if ($action.inputs.host.operationId -eq "HttpRequest" -and
            $action.inputs.parameters["parameters/method"] -ne "GET") {
            if ($entry.Name -in @("Claim_Backfill_Run", "Commit_Backfill_Checkpoint")) {
                if ($action.inputs.parameters.dataset -ne $erpMaintenanceSite -or
                    $action.inputs.parameters["parameters/uri"] -notlike "_api/web/lists/getbytitle('$backfillCheckpointListTitle')/items(*" -or
                    $action.inputs.parameters["parameters/headers"]["X-HTTP-Method"] -ne "MERGE" -or
                    $action.inputs.parameters["parameters/headers"]["IF-MATCH"] -notlike "@*__metadata*" -or
                    $action.inputs.retryPolicy.type -ne "none") {
                    throw "REGRESSION: Checkpoint updates require exact control-list targeting and ETag compare-and-swap."
                }
            }
            elseif ($entry.Path -notlike "Backfill_Work/Backfill_Write_Mode/For_each_Repair_Pilot_Record/Gate_Pilot_Record_On_Intake_Event/*") {
                throw "REGRESSION: Unexpected resumable HTTP write: $($entry.Path)"
            }
        }
    }
    Write-Host "Resumable backfill structure and expression checks: PASS" -ForegroundColor Green
    Write-Host "Resumable backfill: SI Projects only; ordered ID page; atomic ETag claim and checkpoint." -ForegroundColor Cyan
    Write-Host "Validation only = $backfillValidationOnly; page size = $backfillBatchSize; lock expiry = $backfillLockExpiryHours h; run deadline = $backfillRunDeadlineMinutes min." -ForegroundColor Yellow
}

# ============================================================
# STARTER PACKAGE REMODEL
# ============================================================
# Mirrors the Flow 1 builder: expand a known-good export, swap the
# workflow definition, rebuild the archive. Flow 2 additionally harvests
# the resolved library identifiers and connection references from the
# starter so this builder never fabricates deployment values.

function Resolve-Flow2StarterPackage {
    param(
        [string]$ConfiguredPath
    )

    $candidate = $ConfiguredPath

    if ([string]::IsNullOrWhiteSpace($candidate)) {
        $candidate = $env:FLOW2_STARTER_PACKAGE
    }

    if (-not [string]::IsNullOrWhiteSpace($candidate)) {

        if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            throw "Starter package not found: $candidate"
        }

        return (Resolve-Path -LiteralPath $candidate).Path
    }

    try {
        Add-Type `
            -AssemblyName System.Windows.Forms `
            -ErrorAction Stop
    }
    catch {
        return $null
    }

    $dialog = New-Object System.Windows.Forms.OpenFileDialog
    $dialog.Title = "Select the Flow 2 starter package (.zip)"
    $dialog.Filter = "ZIP files (*.zip)|*.zip"

    if (
        $dialog.ShowDialog() -ne
        [System.Windows.Forms.DialogResult]::OK
    ) {
        return $null
    }

    return $dialog.FileName
}

function Get-Flow2WorkflowNode {
    param(
        $Root
    )

    $names = $Root.PSObject.Properties.Name

    if (
        $names -contains "triggers" -and
        $names -contains "actions"
    ) {
        return [pscustomobject]@{
            Workflow = $Root
            Owner = $null
            Property = $null
        }
    }

    if ($names -contains "definition") {
        return [pscustomobject]@{
            Workflow = $Root.definition
            Owner = $Root
            Property = "definition"
        }
    }

    if (
        $names -contains "properties" -and
        $Root.properties -and
        ($Root.properties.PSObject.Properties.Name -contains "definition")
    ) {
        return [pscustomobject]@{
            Workflow = $Root.properties.definition
            Owner = $Root.properties
            Property = "definition"
        }
    }

    throw "Could not locate a workflow definition inside the starter package."
}

function Build-Flow2Package {
    param(
        [string]$StarterPackagePath,
        $Definition,
        [string]$DefinitionOutputPath
    )

    $workRoot =
        Join-Path `
            ([System.IO.Path]::GetTempPath()) `
            ("flow2pkg_" + [guid]::NewGuid().ToString("N"))

    $outerDir = Join-Path $workRoot "outer"
    $innerDir = Join-Path $workRoot "inner"

    New-Item -ItemType Directory -Path $outerDir -Force | Out-Null
    New-Item -ItemType Directory -Path $innerDir -Force | Out-Null

    try {

        Expand-Archive `
            -Path $StarterPackagePath `
            -DestinationPath $outerDir `
            -Force

        $innerZipFile =
            Get-ChildItem `
                -Path $outerDir `
                -Filter "Microsoft.Flow.zip" `
                -Recurse |
            Select-Object -First 1

        $innerZip = $null

        if ($innerZipFile) {

            $innerZip = $innerZipFile.FullName

            Write-Host "Found Microsoft.Flow.zip"

            Expand-Archive `
                -Path $innerZip `
                -DestinationPath $innerDir `
                -Force

            $definitionFile =
                Get-ChildItem `
                    -Path $innerDir `
                    -Filter "definition.json" `
                    -Recurse |
                Select-Object -First 1
        }
        else {

            Write-Host "Flow definition is directly inside package."

            $definitionFile =
                Get-ChildItem `
                    -Path $outerDir `
                    -Filter "definition.json" `
                    -Recurse |
                Select-Object -First 1
        }

        if (-not $definitionFile) {
            throw "definition.json was not found in the starter package."
        }

        $starterRoot =
            Get-Content `
                -LiteralPath $definitionFile.FullName `
                -Raw |
            ConvertFrom-Json

        $node = Get-Flow2WorkflowNode $starterRoot
        $starterWorkflow = $node.Workflow

        # --------------------------------------------------------
        # TRIGGER CONTRACT
        # --------------------------------------------------------

        $starterTriggers = @($starterWorkflow.triggers.PSObject.Properties)

        if ($starterTriggers.Count -ne 1) {
            throw (
                "Starter package must contain exactly one trigger; found " +
                $starterTriggers.Count + "."
            )
        }

        $starterTriggerName = $starterTriggers[0].Name
        $starterTriggerType = $starterTriggers[0].Value.type

        if ($starterTriggerType -ne "Recurrence") {
            throw (
                "Starter trigger is '" + $starterTriggerType +
                "'. Flow 2 requires a scheduled Recurrence trigger. " +
                "Do not use the Flow 1 live intake package as the starter."
            )
        }

        Write-Host ("Preserving trigger: " + $starterTriggerName)

        # --------------------------------------------------------
        # HARVEST RESOLVED SOURCE READS
        # --------------------------------------------------------

        $starterReads = @()

        foreach ($property in $starterWorkflow.actions.PSObject.Properties) {

            $action = $property.Value

            if ($action.type -ne "OpenApiConnection") {
                continue
            }

            if (
                -not $action.inputs -or
                -not $action.inputs.host -or
                $action.inputs.host.operationId -ne "GetFileItems"
            ) {
                continue
            }

            $starterReads += [pscustomobject]@{
                Name = $property.Name
                ActionHost = $action.inputs.host
                Parameters = $action.inputs.parameters
            }
        }

        $expectedReadCount = 3

        if ($starterReads.Count -ne $expectedReadCount) {
            throw (
                "Starter package must contain exactly " +
                $expectedReadCount +
                " SharePoint 'Get files (properties only)' actions; found " +
                $starterReads.Count +
                ". Add reads for SI Projects 600000 Projects, " +
                "SIA Bids SI&A, and SIA Bids US-AMS."
            )
        }

        # The exported starter contains library GUIDs rather than display
        # names. These IDs were harvested from the user's verified export;
        # resolving by ID prevents the two SIABids libraries from being
        # mislabeled when Power Automate returns them in a different order.
        $verifiedLibraryTargets = @{
            "494e1496-2d79-4408-b7f7-b61c009de82d" = "Get_SI_Projects_Files"
            "b404d4b6-8fce-4f42-952f-30741689645f" = "Get_SIA_Bids_SIA_Files"
            "7c93226b-4842-4f39-b3c3-c5b3c701077a" = "Get_SIA_Bids_AMS_Files"
        }

        $resolvedTargetNames = @{}

        foreach ($starterRead in $starterReads) {

            $dataset = $starterRead.Parameters.dataset
            $table = $starterRead.Parameters.table

            if (
                [string]::IsNullOrWhiteSpace([string]$dataset) -or
                [string]::IsNullOrWhiteSpace([string]$table)
            ) {
                throw (
                    "Starter action '" + $starterRead.Name +
                    "' is missing a site or library selection."
                )
            }

            $libraryId = ([string]$table).Trim().ToLowerInvariant()

            if (-not $verifiedLibraryTargets.ContainsKey($libraryId)) {
                throw (
                    "Starter action '" + $starterRead.Name +
                    "' contains an unrecognized library identifier '" +
                    $table +
                    "'. Export the verified three-action starter again; " +
                    "the builder will not guess which SIABids library it is."
                )
            }

            $targetName = $verifiedLibraryTargets[$libraryId]

            if ($resolvedTargetNames.ContainsKey($targetName)) {
                throw (
                    "Starter package maps more than one action to " +
                    $targetName + "."
                )
            }

            $resolvedTargetNames[$targetName] = $true
            $targetEntries = @(
                Get-FlatActionEntries $Definition.actions |
                Where-Object { $_.Name -eq $targetName }
            )
            if ($targetEntries.Count -eq 0 -and $resumableBackfillEnabled -and $targetName -ne "Get_SI_Projects_Files") {
                continue
            }
            if ($targetEntries.Count -ne 1) {
                throw "Expected exactly one target action for $targetName."
            }
            $targetAction = $targetEntries[0].Action

            $resolvedHost = [ordered]@{}

            foreach ($hostProperty in $starterRead.ActionHost.PSObject.Properties) {
                $resolvedHost[$hostProperty.Name] = $hostProperty.Value
            }

            $resolvedHost["operationId"] = "GetFileItems"

            $targetAction.inputs.host = $resolvedHost
            $targetAction.inputs.parameters.dataset = $dataset
            $targetAction.inputs.parameters.table = $table

            Write-Host (
                "  " + $targetName + " <- " + $starterRead.Name +
                " (" + $table + ")"
            )
        }

        foreach (
            $requiredTargetName in @(
                "Get_SI_Projects_Files",
                "Get_SIA_Bids_AMS_Files",
                "Get_SIA_Bids_SIA_Files"
            )
        ) {
            if (-not $resolvedTargetNames.ContainsKey($requiredTargetName)) {
                throw (
                    "Starter package is missing the verified library for " +
                    $requiredTargetName + "."
                )
            }
        }

        # --------------------------------------------------------
        # PRESERVE CONNECTION / AUTHENTICATION PARAMETERS
        # --------------------------------------------------------

        if ($starterWorkflow.PSObject.Properties.Name -contains "parameters") {
            $Definition.parameters = $starterWorkflow.parameters
        }

        $Definition.triggers = $starterWorkflow.triggers

        $resolvedTrigger =
            $Definition.triggers.PSObject.Properties |
            Select-Object -First 1

        $packageFrequency = $recurrenceFrequency
        $packageInterval = $recurrenceInterval
        if ($resumableBackfillEnabled) {
            $packageFrequency = $backfillRecurrenceFrequency
            $packageInterval = $backfillRecurrenceInterval
        }

        $resolvedTrigger.Value.recurrence.frequency = $packageFrequency
        $resolvedTrigger.Value.recurrence.interval = $packageInterval

        if ($resumableBackfillEnabled -and $packageFrequency -eq "Day") {
            # Fixed local-time nightly window, outside office hours.
            foreach ($recurrenceProperty in @("recurrence", "evaluatedRecurrence")) {
                if ($resolvedTrigger.Value.PSObject.Properties.Name -notcontains $recurrenceProperty) {
                    continue
                }
                $target = $resolvedTrigger.Value.$recurrenceProperty
                $target.startTime = "2026-10-17T{0:D2}:00:00" -f $backfillRunHourLocal
                $target | Add-Member -NotePropertyName timeZone -NotePropertyValue $backfillTimeZone -Force
                $target | Add-Member -NotePropertyName schedule -NotePropertyValue ([ordered]@{
                    hours = @([string]$backfillRunHourLocal)
                    minutes = @(0)
                }) -Force
            }
        }

        if (
            $resolvedTrigger.Value.PSObject.Properties.Name -contains
            "evaluatedRecurrence"
        ) {
            $resolvedTrigger.Value.evaluatedRecurrence.frequency =
                $packageFrequency
            $resolvedTrigger.Value.evaluatedRecurrence.interval =
                [string]$packageInterval
        }

        if (
            $resolvedTrigger.Value.PSObject.Properties.Name -contains
            "runtimeConfiguration"
        ) {
            $resolvedTrigger.Value.PSObject.Properties.Remove(
                "runtimeConfiguration"
            )
        }

        $mergedJson =
            $Definition |
            ConvertTo-Json `
                -Depth 100

        [System.IO.File]::WriteAllText(
            $DefinitionOutputPath,
            $mergedJson,
            (New-Object System.Text.UTF8Encoding($false))
        )

        if ($node.Owner) {

            $node.Owner.($node.Property) = $Definition

            $packagedJson =
                $starterRoot |
                ConvertTo-Json `
                    -Depth 100
        }
        else {

            $packagedJson = $mergedJson
        }

        [System.IO.File]::WriteAllText(
            $definitionFile.FullName,
            $packagedJson,
            (New-Object System.Text.UTF8Encoding($false))
        )

        if (
            $starterRoot.properties -and
            ($starterRoot.properties.PSObject.Properties.Name -contains "displayName")
        ) {
            $starterRoot.properties.displayName = $flowName

            $packagedJson =
                $starterRoot |
                ConvertTo-Json `
                    -Depth 100

            [System.IO.File]::WriteAllText(
                $definitionFile.FullName,
                $packagedJson,
                (New-Object System.Text.UTF8Encoding($false))
            )
        }

        $packageManifestFile =
            Join-Path `
                $outerDir `
                "manifest.json"

        if (-not (Test-Path -LiteralPath $packageManifestFile -PathType Leaf)) {
            throw "Starter package manifest.json was not found."
        }

        $packageManifest =
            Get-Content `
                -LiteralPath $packageManifestFile `
                -Raw |
            ConvertFrom-Json

        $packageManifest.details.displayName = $flowName
        $packageManifest.details.description = $description

        foreach ($resource in $packageManifest.resources.PSObject.Properties) {

            if ($resource.Value.type -ne "Microsoft.Flow/flows") {
                continue
            }

            $resource.Value.suggestedCreationType = "New"
            $resource.Value.details.displayName = $flowName
        }

        $packageManifestJson =
            $packageManifest |
            ConvertTo-Json `
                -Depth 100

        [System.IO.File]::WriteAllText(
            $packageManifestFile,
            $packageManifestJson,
            (New-Object System.Text.UTF8Encoding($false))
        )

        if ($innerZip) {

            Write-Host "Rebuilding Microsoft.Flow.zip..."

            Remove-Item `
                $innerZip `
                -Force

            Compress-Archive `
                -Path (Join-Path $innerDir "*") `
                -DestinationPath $innerZip `
                -Force
        }

        $outputZip =
            Join-Path `
                (Split-Path -Parent $StarterPackagePath) `
                $(
                    if ($deploymentPhase -eq "REPAIR_PILOT") {
                        "ERP_Reconciliation_SI_Projects_v0.3.2_REPAIR_PILOT.zip"
                    }
                    else {
                        "ERP_Reconciliation_SI_Projects_v0.2.0_DISCOVERY.zip"
                    }
                )

        if (Test-Path -LiteralPath $outputZip -PathType Leaf) {
            Remove-Item `
                -LiteralPath $outputZip `
                -Force
        }

        Compress-Archive `
            -Path (Join-Path $outerDir "*") `
            -DestinationPath $outputZip `
            -Force

        return $outputZip
    }
    finally {

        if (Test-Path -LiteralPath $workRoot) {
            Remove-Item `
                -LiteralPath $workRoot `
                -Recurse `
                -Force `
                -ErrorAction SilentlyContinue
        }
    }
}

$starterPackagePath =
    Resolve-Flow2StarterPackage `
        $flow2StarterPackage

if (
    $starterPackagePath -and
    ([System.IO.Path]::GetFileName($starterPackagePath) -like "ERP_Reconciliation_SI_Projects_v*.zip")
) {
    throw (
        "Selected package '$starterPackagePath' is a generated Flow 2 output, not the starter. " +
        "Select $flow2StarterFileName instead."
    )
}
if ($starterPackagePath) {

    Write-Host ""
    Write-Host "Starter package selected:" -ForegroundColor Cyan
    Write-Host ("  " + $starterPackagePath)
}
else {

    Write-Host ""
    Write-Host "No starter package supplied." -ForegroundColor Yellow
    Write-Host "Definition JSON will be written; package build is skipped." -ForegroundColor Yellow
}

if ($starterPackagePath) {
    $buildOutputDirectory =
        Split-Path `
            -Parent `
            $starterPackagePath
}
elseif (-not [string]::IsNullOrWhiteSpace($PSScriptRoot)) {
    $buildOutputDirectory = $PSScriptRoot
}
else {
    $buildOutputDirectory = (Get-Location).Path
}

$definitionFileName =
    if ($deploymentPhase -eq "REPAIR_PILOT") {
        "Flow2_RepairPilot.definition.json"
    }
    else {
        "Flow2_Discovery.definition.json"
    }

$definitionOutputPath =
    Join-Path `
        $buildOutputDirectory `
        $definitionFileName

$packageOutputPath = $null

if ($starterPackagePath) {

    $packageOutputPath =
        Build-Flow2Package `
            -StarterPackagePath $starterPackagePath `
            -Definition $discoveryDefinition `
            -DefinitionOutputPath $definitionOutputPath
}
else {

    $discoveryJson =
        $discoveryDefinition |
        ConvertTo-Json `
            -Depth 100

    [System.IO.File]::WriteAllText(
        $definitionOutputPath,
        $discoveryJson,
        (New-Object System.Text.UTF8Encoding($false))
    )
}

Write-Host ""
Write-Host "Flow 2 $deploymentPhase definition built:" -ForegroundColor Green
Write-Host ("  " + $definitionOutputPath)

if ($reconDiscoveryReadOnly) {
    Write-Host "  SharePoint operations = GetFileItems only" -ForegroundColor Green
    Write-Host "  Destination writes = 0" -ForegroundColor Green
}
else {
    Write-Host "  Business-list writes = create missing only (disabled in backfill validation mode)" -ForegroundColor Green
    Write-Host "  Existing business-row updates = 0" -ForegroundColor Green
    if ($resumableBackfillEnabled) {
        Write-Host "  Control-list updates = ETag-protected RunOwner and LastItemID only" -ForegroundColor Yellow
        Write-Host "  Backfill validation only = $backfillValidationOnly" -ForegroundColor Yellow
    }
    Write-Host "  Deletes = 0" -ForegroundColor Green
}

if ($packageOutputPath) {

    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Green
    Write-Host " FLOW 2 $deploymentPhase PACKAGE BUILD COMPLETE" -ForegroundColor Green
    Write-Host (" RELEASE ID: " + $releaseId) -ForegroundColor Green
    Write-Host "============================================================" -ForegroundColor Green
    Write-Host ""
    Write-Host "Import package:" -ForegroundColor Green
    Write-Host ("  " + $packageOutputPath)
    Write-Host ""
    Write-Host "Import using:" -ForegroundColor Yellow
    Write-Host "  Power Automate > Import > Import Package (Legacy)" -ForegroundColor Yellow
    Write-Host "  Select the existing SharePoint connection when prompted." -ForegroundColor Yellow
}
else {

    Write-Host ""
    Write-Host "No package was built (no starter package supplied)." -ForegroundColor Yellow
    Write-Host "Set the starter package path, then re-run to produce an importable zip." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Flow 2 $deploymentPhase definition is ready for controlled import." -ForegroundColor Green
if ($resumableBackfillEnabled) {
    Write-Host ("Scheduled backfill: every $backfillRecurrenceInterval $backfillRecurrenceFrequency at {0:D2}:00 $backfillTimeZone; $backfillBatchSize files per run." -f $backfillRunHourLocal) -ForegroundColor Yellow
    Write-Host "Import as an UPDATE of the existing reconciliation flow and leave it TURNED OFF." -ForegroundColor Yellow
    Write-Host "Do not clear RunOwner by hand; the next run takes over the expired lock." -ForegroundColor Yellow
}
else {
    Write-Host "Import as a new flow, leave recurrence off, and run exactly one manual pilot." -ForegroundColor Yellow
    Write-Host "Do not start a second run while the first is active." -ForegroundColor Yellow
}
Write-Host "Flow 1 live intake is unaffected by this script." -ForegroundColor Yellow
