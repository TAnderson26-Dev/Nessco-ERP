param(
    [string]$StarterPackagePath,
    [string]$SourceDocumentsListId,
    [string]$IntakeLogListId,
    [string]$ProjectsSourceUrlField,
    [switch]$SchemaContractVerified,
    [string]$OutputDirectory
)

$ErrorActionPreference = "Stop"

$newName = "ERP Intake - SI Projects v1.0.8"
$buildRevision = "v1.0.8"
$releaseId = "V108-RELEASE-20261019-R1"

$description = @"
SI Projects ERP intake/orchestration foundation.
Houston Operations is the production ERP surface.
Houston Operations ERP is the maintenance, mapping, audit,
exception, and integration-support layer.
Build: v1.0.8 - verified file links and evidence-based bulk classification
"@

$description = $description.Trim()

Write-Host ""
Write-Host ("Builder release: " + $releaseId) -ForegroundColor Green
Write-Host "Expected filename: ERP Live Intake.ps1" -ForegroundColor Green

# ============================================================
# SELECT KNOWN-GOOD SOURCE PACKAGE
# ============================================================

if ([string]::IsNullOrWhiteSpace($StarterPackagePath)) {
    Add-Type -AssemblyName System.Windows.Forms
    $dialog = New-Object System.Windows.Forms.OpenFileDialog
    $dialog.Title = "Select ERP_Intake_SI_Projects_v1.0.6_RevA.zip"
    $dialog.Filter = "ZIP files (*.zip)|*.zip"

    if ($dialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
        Write-Host "Cancelled."
        exit
    }
    $StarterPackagePath = $dialog.FileName
}

$sourceZip = (Resolve-Path -LiteralPath $StarterPackagePath).Path

if ((Split-Path $sourceZip -Leaf) -notlike "*v1.0.6*RevA*") {
    throw "Select the known-good ERP_Intake_SI_Projects_v1.0.6_RevA.zip package."
}

# ============================================================
# v1.0.7A SHAREPOINT DEPLOYMENT PREFLIGHT
# ============================================================
# Do not guess SharePoint internal names or a new-list GUID.
# v1.0.7A requires verified SharePoint deployment values and a schema attestation.

Write-Host ""
Write-Host "v1.0.8 SharePoint preflight" -ForegroundColor Cyan
Write-Host "Paste the ERP Source Documents LIST GUID (without braces)." -ForegroundColor Yellow

$erpSourceDocumentsListId = $SourceDocumentsListId
if ([string]::IsNullOrWhiteSpace($erpSourceDocumentsListId)) {
    $erpSourceDocumentsListId = Read-Host "ERP Source Documents List GUID"
}
$erpSourceDocumentsListId = $erpSourceDocumentsListId.Trim()

if (
    $erpSourceDocumentsListId -notmatch
        '^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$'
) {
    throw "ERP Source Documents List GUID is missing or invalid. Create the list first and paste its verified GUID."
}

Write-Host ""
Write-Host "Paste the ERP Intake Log LIST GUID (without braces)." -ForegroundColor Yellow

$erpIntakeLogListId = $IntakeLogListId
if ([string]::IsNullOrWhiteSpace($erpIntakeLogListId)) {
    $erpIntakeLogListId = Read-Host "ERP Intake Log List GUID"
}
$erpIntakeLogListId = $erpIntakeLogListId.Trim()

if (
    $erpIntakeLogListId -notmatch
        '^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$'
) {
    throw "ERP Intake Log List GUID is missing or invalid. Create the list first and paste its verified GUID."
}

Write-Host ""
Write-Host "Paste the VERIFIED internal field name for ERP Projects -> Source Project URL." -ForegroundColor Yellow

$erpProjectsSourceProjectUrlField = $ProjectsSourceUrlField
if ([string]::IsNullOrWhiteSpace($erpProjectsSourceProjectUrlField)) {
    $erpProjectsSourceProjectUrlField = Read-Host "ERP Projects Source Project URL internal name"
}
$erpProjectsSourceProjectUrlField = $erpProjectsSourceProjectUrlField.Trim()

if ([string]::IsNullOrWhiteSpace($erpProjectsSourceProjectUrlField)) {
    throw "ERP Projects Source Project URL internal field name is required. Do not guess it."
}

if ($erpProjectsSourceProjectUrlField -notmatch '^[A-Za-z0-9_]+$') {
    throw "ERP Projects Source Project URL internal name contains unexpected characters. Verify the internal name in SharePoint List Settings."
}

# ============================================================
# v1.0.7A SCHEMA CONTRACT PREFLIGHT / ATTESTATION
# ============================================================
# The builder cannot authenticate directly to SharePoint under the current
# workstation restrictions. v1.0.7A therefore carries an EXPLICIT compatibility
# contract for every SharePoint field it reads/writes and refuses to build
# until the operator confirms that contract against SharePoint List Settings.
#
# Compatibility rules:
# - InternalName MUST match exactly.
# - CompatibleType describes the live SharePoint type(s) allowed by this flow.
# - CreateSupplied = YES means the create payload always supplies a value.
# - CreateSupplied = NO means the live field MUST NOT be Required.
# - Unique = YES means SharePoint Enforce unique values MUST be enabled.
# - LookupTarget must match the configured lookup source where specified.
#
# IMPORTANT:
# - ERP Intake Log business concept SourceEventKey uses internal field Title.
# - LastError is intentionally NOT part of the v1.0.7A Intake Log contract.
# - ERP Intake Log Title MUST enforce unique values.
# - ERP Source Documents business concept SourceRecordKey uses internal field Title (display name Source Record Key).
# - ERP Source Documents Title MUST enforce unique values.
# - ERP Projects ProjectNumber MUST enforce unique values.
# - ERP Requisitions Title MUST enforce unique values under the current requisition identity contract.

function Write-SchemaContract {

    param(
        [string]$ListName,
        [object[]]$Contract
    )

    Write-Host ""
    Write-Host ("Schema contract: " + $ListName) -ForegroundColor Yellow
    Write-Host "  InternalName | CompatibleType | CreateSupplied | Unique | LookupTarget"

    foreach ($field in $Contract) {
        Write-Host (
            "  {0} | {1} | {2} | {3} | {4}" -f `
                $field.InternalName, `
                $field.CompatibleType, `
                $field.CreateSupplied, `
                $field.Unique, `
                $field.LookupTarget
        )
    }
}

$erpProjectsSchemaContract = @(
    [pscustomobject]@{ InternalName = "Title"; CompatibleType = "Single line text"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "ProjectNumber"; CompatibleType = "Single line text"; CreateSupplied = "YES"; Unique = "YES"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "SourceSystem"; CompatibleType = "Single line text or compatible Choice"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "LastSourceSync"; CompatibleType = "Date and Time"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = $erpProjectsSourceProjectUrlField; CompatibleType = "Hyperlink or single line text URL"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" }
)

$erpRequisitionsSchemaContract = @(
    [pscustomobject]@{ InternalName = "Title"; CompatibleType = "Single line text"; CreateSupplied = "YES"; Unique = "YES"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "Project"; CompatibleType = "Lookup"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "ERP Projects" },
    [pscustomobject]@{ InternalName = "Sourcesystem"; CompatibleType = "Single line text or compatible Choice"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "SourceDocumentURL"; CompatibleType = "Hyperlink or single line text URL"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "LastSourceSync"; CompatibleType = "Date and Time"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" }
)

$erpIntakeLogSchemaContract = @(
    [pscustomobject]@{ InternalName = "Title"; CompatibleType = "Single line text"; CreateSupplied = "YES"; Unique = "YES"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "SourceRecordKey"; CompatibleType = "Single line text"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "IngestionMode"; CompatibleType = "Single line text or compatible Choice"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "FirstSeen"; CompatibleType = "Date and Time"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "LastSeen"; CompatibleType = "Date and Time"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "ProcessStatus"; CompatibleType = "Single line text or compatible Choice"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "RetryStatus"; CompatibleType = "Single line text or compatible Choice"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "RetryCount"; CompatibleType = "Number (integer-compatible)"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "ReplayDetected"; CompatibleType = "Yes/No"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "ReplayCount"; CompatibleType = "Number (integer-compatible)"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "LastReplaySeen"; CompatibleType = "Date and Time"; CreateSupplied = "NO"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "SourceSystem"; CompatibleType = "Single line text or compatible Choice"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "SourceItemID"; CompatibleType = "Single line text"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "FileName"; CompatibleType = "Single line text"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "SourceDocumentURL"; CompatibleType = "Hyperlink or single line text URL"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "SourceProjectURL"; CompatibleType = "Hyperlink or single line text URL"; CreateSupplied = "NO"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "ProjectNumer"; CompatibleType = "Single line text"; CreateSupplied = "NO"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "DocumentFamily"; CompatibleType = "Single line text or compatible Choice"; CreateSupplied = "NO"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "FunctionalArea"; CompatibleType = "Single line text or compatible Choice"; CreateSupplied = "NO"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "IntakeStatus"; CompatibleType = "Single line text or compatible Choice"; CreateSupplied = "NO"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "WriteDisposition"; CompatibleType = "Single line text or compatible Choice"; CreateSupplied = "NO"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "SourcePath"; CompatibleType = "Single line or multiple lines of text"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "LastSourceSync"; CompatibleType = "Date and Time"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" }
)

$erpSourceDocumentsSchemaContract = @(
    [pscustomobject]@{ InternalName = "Title"; CompatibleType = "Single line text (display name Source Record Key)"; CreateSupplied = "YES"; Unique = "YES"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "SourceEventKey"; CompatibleType = "Single line text"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "ProjectNumber"; CompatibleType = "Single line text"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "DocumentFamily"; CompatibleType = "Single line text or compatible Choice"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "FunctionArea"; CompatibleType = "Single line text or compatible Choice (display name FunctionalArea)"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "ClassificationReason"; CompatibleType = "Single line or multiple lines of text"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "SourceDocumentURL"; CompatibleType = "Hyperlink or single line text URL"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "SourceProjectURL"; CompatibleType = "Hyperlink or single line text URL"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "SourceSystem"; CompatibleType = "Single line text or compatible Choice"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "IngestionMode"; CompatibleType = "Single line text or compatible Choice"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "SourceItemID"; CompatibleType = "Single line text"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "SourceVersion"; CompatibleType = "Single line text"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "SourceModified"; CompatibleType = "Date and Time or ISO text"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "SourcePath"; CompatibleType = "Single line or multiple lines of text"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "AttentionStatus"; CompatibleType = "Single line text or compatible Choice containing NEW/UPDATED/ERROR/REVIEWED"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "ReviewState"; CompatibleType = "Single line text or compatible Choice containing UNRESOLVED/REVIEWED"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" },
    [pscustomobject]@{ InternalName = "LastSourceSync"; CompatibleType = "Date and Time"; CreateSupplied = "YES"; Unique = "NO"; LookupTarget = "" }
)

$erpIntakeLogContractFields = @($erpIntakeLogSchemaContract | ForEach-Object { $_.InternalName })

Write-Host ""
Write-Host "v1.0.8 complete SharePoint schema-contract preflight" -ForegroundColor Cyan
Write-SchemaContract "ERP Projects" $erpProjectsSchemaContract
Write-SchemaContract "ERP Requisitions" $erpRequisitionsSchemaContract
Write-SchemaContract "ERP Intake Log" $erpIntakeLogSchemaContract
Write-SchemaContract "ERP Source Documents" $erpSourceDocumentsSchemaContract
Write-Host ""
Write-Host "Required-field compatibility rule:" -ForegroundColor Yellow
Write-Host "  Any field marked CreateSupplied=NO MUST be Optional in SharePoint."
Write-Host "  Fields marked CreateSupplied=YES may be Required only if every relevant create payload supplies them."
Write-Host ""
Write-Host "Lookup contract:" -ForegroundColor Yellow
Write-Host "  ERP Requisitions -> Project MUST be a lookup to ERP Projects."
Write-Host ""
Write-Host "Uniqueness contract:" -ForegroundColor Yellow
Write-Host "  ERP Intake Log -> Title -> Enforce unique values = Yes"
Write-Host "  ERP Source Documents -> Title (Source Record Key) -> Enforce unique values = Yes"
Write-Host "  ERP Projects -> ProjectNumber -> Enforce unique values = Yes"
Write-Host "  ERP Requisitions -> Title -> Enforce unique values = Yes"
Write-Host ""
Write-Host "Requisition identity warning:" -ForegroundColor Yellow
Write-Host "  This flow currently treats ERP Requisitions Title (parsed requisition number) as the stable requisition identity."
Write-Host "  If requisition numbers can repeat across projects, DO NOT attest the Requisitions Title unique constraint."
Write-Host "  Stop the build and revise the requisition identity contract first."
Write-Host "DocumentFamily compatibility in BOTH Source Documents and Intake Log:" -ForegroundColor Yellow
Write-Host "  Text is supported. If Choice, retain existing values and also allow:"
Write-Host "  RFQ, QUOTATION, REVIEW_COMMENTS, DOCUMENT_REGISTER, WORKPACK,"
Write-Host "  SHIPPING, RECEIVING, EXPENSE_SUPPORT, CREDIT_NOTE, CONTRACT, AFE,"
Write-Host "  TRANSMITTAL_SUPPORT (attachments are not automatically transmittal cover sheets)."
Write-Host "  These are document categories, not approved transactions or paid expenses."
Write-Host ""
Write-Host "This build does NOT use or require an ERP Intake Log LastError field." -ForegroundColor Green

function Confirm-SchemaContract {
    param([string]$Expected, [string]$Prompt)
    if ($SchemaContractVerified) {
        return $Expected
    }
    return (Read-Host $Prompt).Trim().ToUpperInvariant()
}

$projectsSchemaAttestation =
    Confirm-SchemaContract "PROJECTS SCHEMA VERIFIED" "Type PROJECTS SCHEMA VERIFIED after checking ERP Projects InternalName/type/required compatibility"

if ($projectsSchemaAttestation -ne "PROJECTS SCHEMA VERIFIED") {
    throw "v1.0.7A build cancelled: ERP Projects schema contract was not verified."
}

$requisitionsSchemaAttestation =
    Confirm-SchemaContract "REQUISITIONS SCHEMA VERIFIED" "Type REQUISITIONS SCHEMA VERIFIED after checking ERP Requisitions InternalName/type/required/lookup compatibility"

if ($requisitionsSchemaAttestation -ne "REQUISITIONS SCHEMA VERIFIED") {
    throw "v1.0.7A build cancelled: ERP Requisitions schema contract was not verified."
}

$intakeSchemaAttestation =
    Confirm-SchemaContract "INTAKE SCHEMA VERIFIED" "Type INTAKE SCHEMA VERIFIED after checking ERP Intake Log InternalName/type/required compatibility"

if ($intakeSchemaAttestation -ne "INTAKE SCHEMA VERIFIED") {
    throw "v1.0.7A build cancelled: ERP Intake Log schema contract was not verified."
}

$sourceDocumentsSchemaAttestation =
    Confirm-SchemaContract "SOURCE DOCUMENTS SCHEMA VERIFIED" "Type SOURCE DOCUMENTS SCHEMA VERIFIED after checking ERP Source Documents InternalName/type/required compatibility"

if ($sourceDocumentsSchemaAttestation -ne "SOURCE DOCUMENTS SCHEMA VERIFIED") {
    throw "v1.0.7A build cancelled: ERP Source Documents schema contract was not verified."
}

$uniqueAttestation =
    Confirm-SchemaContract "UNIQUE VERIFIED" "Type UNIQUE VERIFIED after confirming Intake Log Title, Source Documents Title (Source Record Key), Projects ProjectNumber, and Requisitions Title unique constraints"

if ($uniqueAttestation -ne "UNIQUE VERIFIED") {
    throw "v1.0.7A build cancelled: required SharePoint uniqueness constraints were not verified."
}

# Flow-level retry/staleness policy.
# RetryCount means NUMBER OF RETRIES AFTER THE INITIAL ATTEMPT.
$maxIntakeRetries = 3
$processingStaleMinutes = 60

Write-Host ""
Write-Host "Retry policy: max retries = $maxIntakeRetries; PROCESSING stale after $processingStaleMinutes minutes." -ForegroundColor Cyan

# ============================================================
# TEMP WORKSPACE
# ============================================================

$tempRoot = Join-Path `
    ([System.IO.Path]::GetTempPath()) `
    ("ERPFlowV107_" + [guid]::NewGuid())

$outerDir = Join-Path $tempRoot "outer"
$innerDir = Join-Path $tempRoot "inner"
$stagedOutputZip = $null
$backupOutputZip = $null

try {

New-Item -ItemType Directory -Path $outerDir -Force | Out-Null
New-Item -ItemType Directory -Path $innerDir -Force | Out-Null

Write-Host ""
Write-Host "Extracting v1.0.6 Rev A..."

Expand-Archive `
    -Path $sourceZip `
    -DestinationPath $outerDir `
    -Force

# ============================================================
# LOCATE FLOW DEFINITION
# ============================================================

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

if (!$definitionFile) {
    throw "definition.json was not found."
}

$flow =
    Get-Content `
        $definitionFile.FullName `
        -Raw |
    ConvertFrom-Json

if ($flow.properties -and $flow.properties.definition) {
    $definition = $flow.properties.definition
}
elseif ($flow.definition) {
    $definition = $flow.definition
}
else {
    throw "Workflow definition could not be located."
}

if (!$definition.triggers) {
    throw "Source flow contains no trigger."
}

$triggerName =
    $definition.triggers.PSObject.Properties.Name |
    Select-Object -First 1

if (!$triggerName) {
    throw "Source SharePoint trigger could not be identified."
}

Write-Host "Preserving trigger: $triggerName"

# v1.0.7A live-flow race protection.
# Serialize trigger runs so two new records cannot both pass
# Find Existing before either Create completes.
$sourceTrigger =
    $definition.triggers.$triggerName

if (
    -not $sourceTrigger.PSObject.Properties[
        "runtimeConfiguration"
    ]
) {
    $sourceTrigger |
        Add-Member `
            -MemberType NoteProperty `
            -Name "runtimeConfiguration" `
            -Value ([PSCustomObject]@{})
}

$triggerRuntime =
    $sourceTrigger.runtimeConfiguration

$concurrencyValue =
    [PSCustomObject]@{
        runs = 1
    }

if (
    -not $triggerRuntime.PSObject.Properties[
        "concurrency"
    ]
) {
    $triggerRuntime |
        Add-Member `
            -MemberType NoteProperty `
            -Name "concurrency" `
            -Value $concurrencyValue
}
else {
    $triggerRuntime.concurrency =
        $concurrencyValue
}

# ============================================================
# HELPERS
# ============================================================

function New-RunAfter {

    param(
        [string]$ActionName,
        [string[]]$Statuses = @("Succeeded")
    )

    $result = [ordered]@{}

    if (![string]::IsNullOrWhiteSpace($ActionName)) {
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

function New-InitializeVariable {

    param(
        [string]$Name,
        [string]$Type,
        $Value,
        [string]$After = ""
    )

    return [ordered]@{
        runAfter = New-RunAfter $After
        type     = "InitializeVariable"

        inputs = [ordered]@{
            variables = @(
                [ordered]@{
                    name  = $Name
                    type  = $Type
                    value = $Value
                }
            )
        }
    }
}

function New-SetVariable {

    param(
        [string]$Name,
        $Value,
        [string]$After = ""
    )

    return [ordered]@{
        runAfter = New-RunAfter $After
        type     = "SetVariable"

        inputs = [ordered]@{
            name  = $Name
            value = $Value
        }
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

    if (![string]::IsNullOrWhiteSpace($Filter)) {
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

            parameters =
                $parameters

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
        if ($Value) {
            return "1"
        }
        else {
            return "0"
        }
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

    $textValue =
        [string]$Value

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
                "@formatDateTime(" +
                "convertTimeZone(" +
                $textValue.Substring(1) +
                ",'UTC','Central Standard Time'),'M/d/yyyy h:mm tt')"
            )
        }

        return (
            "@string(" +
            $textValue.Substring(1) +
            ")"
        )
    }

    return $textValue
}

function New-SPValidateFormValues {

    param(
        [System.Collections.IDictionary]$Fields
    )

    $formValues =
        @()

    foreach ($key in $Fields.Keys) {

        $formValues +=
            [ordered]@{
                FieldName =
                    [string]$key

                FieldValue =
                    ConvertTo-PAFormValue $Fields[$key] ([string]$key)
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

    $bodyActionName =
        "Build_" +
        $ActionTag +
        "_Body"

    $requestActionName =
        "Send_" +
        $ActionTag +
        "_Request"

    $fieldErrorActionName =
        "Inspect_" +
        $ActionTag +
        "_Field_Errors"

    $validationActionName =
        "Validate_" +
        $ActionTag +
        "_Response"

    $validationPassActionName =
        $ActionTag +
        "_Field_Validation_Passed"

    $validationFailActionName =
        $ActionTag +
        "_Field_Validation_Failed"

    $payload =
        [ordered]@{
            listItemCreateInfo =
                [ordered]@{
                    FolderPath =
                        [ordered]@{
                            DecodedUrl =
                                $ListRootUrl
                        }

                    UnderlyingObjectType =
                        0
                }

            formValues =
                @(New-SPValidateFormValues $Fields)

            bNewDocumentUpdate =
                $false
        }

    $scopeActions =
        [ordered]@{}

    $scopeActions[$bodyActionName] =
        New-Compose $payload

    $scopeActions[$requestActionName] =
        [ordered]@{
            runAfter =
                New-RunAfter $bodyActionName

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
                                $erpMaintenanceSite

                            "parameters/method" =
                                "POST"

                            "parameters/uri" =
                                "_api/web/lists(guid'$ListId')/AddValidateUpdateItemUsingPath"

                            "parameters/headers" =
                                [ordered]@{
                                    Accept =
                                        "application/json;odata=nometadata"

                                    "Content-Type" =
                                        "application/json;odata=nometadata"
                                }

                            "parameters/body" =
                                "@string(coalesce(json(string(outputs('$bodyActionName')))?['inputs'],outputs('$bodyActionName')))"
                        }

                    authentication =
                        "@parameters('$authentication')"
                }
        }

    $scopeActions[$fieldErrorActionName] =
        [ordered]@{
            runAfter =
                New-RunAfter $requestActionName

            type =
                "Query"

            inputs =
                [ordered]@{
                    from =
                        "@coalesce(body('$requestActionName')?['value'],json('[]'))"

                    where =
                        "@or(equals(item()?['HasException'],true),not(empty(item()?['ErrorMessage'])))"
                }
        }

    $scopeActions[$validationActionName] =
        [ordered]@{
            runAfter =
                New-RunAfter $fieldErrorActionName

            type =
                "If"

            expression =
                New-Equals `
                    ("@length(body('" + $fieldErrorActionName + "'))") `
                    0

            actions =
                [ordered]@{
                    $validationPassActionName =
                        New-Compose `
                            "SHAREPOINT_FIELD_VALIDATION_PASSED"
                }

            else =
                [ordered]@{
                    actions =
                        [ordered]@{
                            $validationFailActionName =
                                New-Compose `
                                    "@int('SHAREPOINT_FIELD_VALIDATION_FAILED')"
                        }
                }
        }

    return [ordered]@{
        runAfter =
            New-RunAfter $After

        type =
            "Scope"

        actions =
            $scopeActions
    }
}

function New-SPHttpUpdateItem {

    param(
        [string]$ListId,
        $ItemId,
        [System.Collections.IDictionary]$Fields,
        [string]$ActionTag,
        [string]$After = ""
    )

    if ([string]::IsNullOrWhiteSpace($ActionTag)) {
        throw "New-SPHttpUpdateItem requires a unique ActionTag."
    }

    $bodyActionName =
        "Build_" +
        $ActionTag +
        "_Body"

    $requestActionName =
        "Send_" +
        $ActionTag +
        "_Request"

    $fieldErrorActionName =
        "Inspect_" +
        $ActionTag +
        "_Field_Errors"

    $validationActionName =
        "Validate_" +
        $ActionTag +
        "_Response"

    $validationPassActionName =
        $ActionTag +
        "_Field_Validation_Passed"

    $validationFailActionName =
        $ActionTag +
        "_Field_Validation_Failed"

    $itemText =
        [string]$ItemId

    if (-not $itemText.StartsWith("@")) {
        throw "New-SPHttpUpdateItem requires ItemId to be a Power Automate expression."
    }

    $itemExpression =
        $itemText.Substring(1)

    $uriExpression =
        "@concat('_api/web/lists(guid''" +
        $ListId +
        "'')/items(',string(" +
        $itemExpression +
        "),')/validateUpdateListItem')"

    $payload =
        [ordered]@{
            formValues =
                @(New-SPValidateFormValues $Fields)

            bNewDocumentUpdate =
                $false
        }

    $scopeActions =
        [ordered]@{}

    $scopeActions[$bodyActionName] =
        New-Compose $payload

    $scopeActions[$requestActionName] =
        [ordered]@{
            runAfter =
                New-RunAfter $bodyActionName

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
                                $erpMaintenanceSite

                            "parameters/method" =
                                "POST"

                            "parameters/uri" =
                                $uriExpression

                            "parameters/headers" =
                                [ordered]@{
                                    Accept =
                                        "application/json;odata=nometadata"

                                    "Content-Type" =
                                        "application/json;odata=nometadata"
                                }

                            "parameters/body" =
                                "@string(coalesce(json(string(outputs('$bodyActionName')))?['inputs'],outputs('$bodyActionName')))"
                        }

                    authentication =
                        "@parameters('$authentication')"
                }
        }

    $scopeActions[$fieldErrorActionName] =
        [ordered]@{
            runAfter =
                New-RunAfter $requestActionName

            type =
                "Query"

            inputs =
                [ordered]@{
                    from =
                        "@coalesce(body('$requestActionName')?['value'],json('[]'))"

                    where =
                        "@or(equals(item()?['HasException'],true),not(empty(item()?['ErrorMessage'])))"
                }
        }

    $scopeActions[$validationActionName] =
        [ordered]@{
            runAfter =
                New-RunAfter $fieldErrorActionName

            type =
                "If"

            expression =
                New-Equals `
                    ("@length(body('" + $fieldErrorActionName + "'))") `
                    0

            actions =
                [ordered]@{
                    $validationPassActionName =
                        New-Compose `
                            "SHAREPOINT_FIELD_VALIDATION_PASSED"
                }

            else =
                [ordered]@{
                    actions =
                        [ordered]@{
                            $validationFailActionName =
                                New-Compose `
                                    "@int('SHAREPOINT_FIELD_VALIDATION_FAILED')"
                        }
                }
        }

    return [ordered]@{
        runAfter =
            New-RunAfter $After

        type =
            "Scope"

        actions =
            $scopeActions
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

    $parameters =
        [ordered]@{
            dataset =
                $erpMaintenanceSite

            table =
                $ListId
        }

    foreach ($key in $Fields.Keys) {
        $parameters["item/$key"] =
            $Fields[$key]
    }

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
                            "PostItem"
                    }

                parameters =
                    $parameters

                authentication =
                    "@parameters('$authentication')"
            }
    }
}

function New-SPUpdateItem {

    param(
        [string]$ListId,
        $ItemId,
        [System.Collections.IDictionary]$Fields,
        [string]$After = "",
        [string]$ActionTag = ""
    )

    if (
        $ListId -eq $erpIntakeLogListId -or
        $ListId -eq $erpSourceDocumentsListId
    ) {

        return New-SPHttpUpdateItem `
            $ListId `
            $ItemId `
            $Fields `
            $ActionTag `
            $After
    }

    $parameters =
        [ordered]@{
            dataset =
                $erpMaintenanceSite

            table =
                $ListId

            id =
                $ItemId
        }

    foreach ($key in $Fields.Keys) {
        $parameters["item/$key"] =
            $Fields[$key]
    }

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
                            "PatchItem"
                    }

                parameters =
                    $parameters

                authentication =
                    "@parameters('$authentication')"
            }
    }
}

function New-Contains {

    param(
        [string]$Action,
        [string]$Text
    )

    return [ordered]@{
        contains = @(
            "@outputs('$Action')",
            $Text
        )
    }
}

function New-StartsWith {

    param(
        [string]$Action,
        [string]$Text
    )

    return [ordered]@{
        startsWith = @(
            "@outputs('$Action')",
            $Text
        )
    }
}

function New-EndsWith {

    param(
        [string]$Action,
        [string]$Text
    )

    return [ordered]@{
        endsWith = @(
            "@outputs('$Action')",
            $Text
        )
    }
}

function New-Equals {

    param(
        $Left,
        $Right
    )

    return [ordered]@{
        equals = @(
            $Left,
            $Right
        )
    }
}

function New-And {

    param(
        [object[]]$Expressions
    )

    return [ordered]@{
        and = $Expressions
    }
}

function New-Or {

    param(
        [object[]]$Expressions
    )

    return [ordered]@{
        or = $Expressions
    }
}

# ============================================================
# AUDIT OBJECT HELPER
# ============================================================
# Regression checks inspect the generated object tree directly whenever
# semantics matter. This avoids false failures caused by JSON escaping.
function Test-ObjectContainsLiteral {

    param(
        $Value,
        [string]$Needle
    )

    if ($null -eq $Value) {
        return $false
    }

    if ($Value -is [System.Collections.IDictionary]) {

        foreach ($key in $Value.Keys) {

            if (
                ([string]$key).IndexOf(
                    $Needle,
                    [System.StringComparison]::OrdinalIgnoreCase
                ) -ge 0
            ) {
                return $true
            }

            if (
                Test-ObjectContainsLiteral `
                    $Value[$key] `
                    $Needle
            ) {
                return $true
            }
        }

        return $false
    }

    if ($Value -is [pscustomobject]) {

        foreach ($property in $Value.PSObject.Properties) {

            if (
                ([string]$property.Name).IndexOf(
                    $Needle,
                    [System.StringComparison]::OrdinalIgnoreCase
                ) -ge 0
            ) {
                return $true
            }

            if (
                Test-ObjectContainsLiteral `
                    $property.Value `
                    $Needle
            ) {
                return $true
            }
        }

        return $false
    }

    if (
        $Value -is [System.Collections.IEnumerable] -and
        -not ($Value -is [string])
    ) {

        foreach ($item in $Value) {

            if (
                Test-ObjectContainsLiteral `
                    $item `
                    $Needle
            ) {
                return $true
            }
        }

        return $false
    }

    return (
        ([string]$Value).IndexOf(
            $Needle,
            [System.StringComparison]::OrdinalIgnoreCase
        ) -ge 0
    )
}


function Safe-Name {

    param(
        [string]$Name
    )

    return (
        $Name -replace '[^A-Za-z0-9_]', '_'
    )
}

function New-PatternRule {

    param(
        [string]$Name,
        [string]$Family,
        [string]$Reason,
        [string[]]$FileContains = @(),
        [string[]]$FileStarts = @(),
        [string[]]$FileEnds = @(),
        [string[]]$Tokens = @(),
        [string[]]$PathContains = @(),
        [object[]]$Extra = @()
    )

    $parts = @()

    foreach ($value in $FileContains) {
        $parts += (
            New-Contains `
                "Source_File_Name_Lower" `
                $value
        )
    }

    foreach ($value in $FileStarts) {
        $parts += (
            New-StartsWith `
                "Source_File_Name_Lower" `
                $value
        )
    }

    foreach ($value in $FileEnds) {
        $parts += (
            New-EndsWith `
                "Source_File_Name_Lower" `
                $value
        )
    }

    foreach ($value in $Tokens) {
        $parts += (
            New-Contains `
                "Source_File_Name_Tokens" `
                " $value "
        )
    }

    foreach ($value in $PathContains) {
        $parts += (
            New-Contains `
                "Source_Path_Lower" `
                $value
        )
    }

    foreach ($value in $Extra) {
        $parts += $value
    }

    if ($parts.Count -eq 0) {
        throw "Rule '$Name' contains no matching expressions."
    }

    if ($parts.Count -eq 1) {
        $match = $parts[0]
    }
    else {
        $match = New-Or $parts
    }

    return [PSCustomObject]@{
        Name   = $Name
        Family = $Family
        Reason = $Reason
        Match  = $match
    }
}

function ConvertTo-RuleExpression {
    param($Value)

    if ($Value -is [System.Collections.IDictionary]) {
        if ($Value.Count -ne 1) {
            throw "Classifier condition must contain exactly one operator."
        }
        $operator = @($Value.Keys)[0]
        $arguments = @($Value[$operator] | ForEach-Object { ConvertTo-RuleExpression $_ })
        return "$operator(" + ($arguments -join ",") + ")"
    }
    if ($Value -is [bool]) {
        return $Value.ToString().ToLowerInvariant()
    }
    if ($Value -isnot [string]) {
        throw "Unsupported classifier condition value."
    }
    if ($Value.StartsWith("@")) {
        return $Value.Substring(1)
    }
    return "'" + $Value.Replace("'", "''") + "'"
}

function New-ClassifierSequence {
    param([object[]]$Rules, [string]$Prefix)

    $candidates = @(
        foreach ($rule in $Rules) {
            [ordered]@{
                family = $rule.Family
                reason = $rule.Reason
                matched = "@" + (ConvertTo-RuleExpression $rule.Match)
            }
        }
        # A final match guarantees first() is safe and never invents a family.
        [ordered]@{
            family = "OTHER"
            reason = "No verified filename/path classification rule matched"
            matched = $true
        }
    )
    $build = "${Prefix}_Classification_Candidates"
    $matches = "${Prefix}_Classification_Matches"
    $family = "${Prefix}_Set_Document_Family"
    return [ordered]@{
        $build = New-Compose $candidates
        $matches = [ordered]@{
            type = "Query"
            runAfter = New-RunAfter $build
            inputs = [ordered]@{
                from = "@outputs('$build')"
                where = "@equals(item()?['matched'],true)"
            }
        }
        $family = New-SetVariable "Document Family" "@first(body('$matches'))?['family']" $matches
        "${Prefix}_Set_Classification_Reason" =
            New-SetVariable "Classification Reason" "@first(body('$matches'))?['reason']" $family
    }
}

function Get-WorkflowActionCount {

    param(
        $ActionMap
    )

    if (
        $null -eq $ActionMap -or
        $ActionMap -isnot [System.Collections.IDictionary]
    ) {
        return 0
    }

    $count =
        0

    foreach ($actionName in $ActionMap.Keys) {

        $action =
            $ActionMap[$actionName]

        if ($action -isnot [System.Collections.IDictionary]) {
            continue
        }

        $count++

        if (
            $action.Contains("actions") -and
            $action["actions"] -is [System.Collections.IDictionary]
        ) {
            $count +=
                Get-WorkflowActionCount `
                    $action["actions"]
        }

        if (
            $action.Contains("else") -and
            $action["else"] -is [System.Collections.IDictionary] -and
            $action["else"].Contains("actions")
        ) {
            $count +=
                Get-WorkflowActionCount `
                    $action["else"]["actions"]
        }

        if (
            $action.Contains("cases") -and
            $action["cases"] -is [System.Collections.IDictionary]
        ) {
            foreach ($caseName in $action["cases"].Keys) {

                $case =
                    $action["cases"][$caseName]

                if (
                    $case -is [System.Collections.IDictionary] -and
                    $case.Contains("actions")
                ) {
                    $count +=
                        Get-WorkflowActionCount `
                            $case["actions"]
                }
            }
        }

        if (
            $action.Contains("default") -and
            $action["default"] -is [System.Collections.IDictionary] -and
            $action["default"].Contains("actions")
        ) {
            $count +=
                Get-WorkflowActionCount `
                    $action["default"]["actions"]
        }
    }

    return $count
}

function Get-MaxWorkflowControlNestingInfo {

    param(
        $ActionMap,
        [int]$ParentControlDepth = 0,
        [string[]]$ParentControlPath = @()
    )

    $best =
        [PSCustomObject]@{
            Depth = $ParentControlDepth
            Path  = @($ParentControlPath)
        }

    if (
        $null -eq $ActionMap -or
        $ActionMap -isnot [System.Collections.IDictionary]
    ) {
        return $best
    }

    $controlTypes = @(
        "Scope",
        "If",
        "Switch",
        "Foreach",
        "Until"
    )

    foreach ($actionName in $ActionMap.Keys) {

        $action = $ActionMap[$actionName]

        if ($action -isnot [System.Collections.IDictionary]) {
            continue
        }

        $type =
            [string]$action["type"]

        $thisDepth =
            $ParentControlDepth

        $thisPath =
            @($ParentControlPath)

        if ($controlTypes -contains $type) {
            $thisDepth++
            $thisPath += [string]$actionName
        }

        if ($thisDepth -gt [int]$best.Depth) {
            $best =
                [PSCustomObject]@{
                    Depth = $thisDepth
                    Path  = @($thisPath)
                }
        }

        foreach ($childMap in @(
            $(if ($action.Contains("actions")) { $action["actions"] }),
            $(if (
                $action.Contains("else") -and
                $action["else"] -is [System.Collections.IDictionary] -and
                $action["else"].Contains("actions")
            ) { $action["else"]["actions"] }),
            $(if (
                $action.Contains("default") -and
                $action["default"] -is [System.Collections.IDictionary] -and
                $action["default"].Contains("actions")
            ) { $action["default"]["actions"] })
        )) {
            if ($childMap -is [System.Collections.IDictionary]) {
                $child =
                    Get-MaxWorkflowControlNestingInfo `
                        $childMap `
                        $thisDepth `
                        $thisPath

                if ([int]$child.Depth -gt [int]$best.Depth) {
                    $best = $child
                }
            }
        }

        if (
            $action.Contains("cases") -and
            $action["cases"] -is [System.Collections.IDictionary]
        ) {
            foreach ($caseName in $action["cases"].Keys) {

                $case =
                    $action["cases"][$caseName]

                if (
                    $case -is [System.Collections.IDictionary] -and
                    $case.Contains("actions") -and
                    $case["actions"] -is [System.Collections.IDictionary]
                ) {
                    $child =
                        Get-MaxWorkflowControlNestingInfo `
                            $case["actions"] `
                            $thisDepth `
                            $thisPath

                    if ([int]$child.Depth -gt [int]$best.Depth) {
                        $best = $child
                    }
                }
            }
        }
    }

    return $best
}

function Get-MaxWorkflowActionNameLength {

    param(
        $ActionMap
    )

    if (
        $null -eq $ActionMap -or
        $ActionMap -isnot [System.Collections.IDictionary]
    ) {
        return 0
    }

    $maxLength = 0

    foreach ($actionName in $ActionMap.Keys) {
        $nameLength = ([string]$actionName).Length
        if ($nameLength -gt $maxLength) {
            $maxLength = $nameLength
        }

        $action = $ActionMap[$actionName]
        if ($action -isnot [System.Collections.IDictionary]) {
            continue
        }

        foreach ($childMap in @(
            $(if ($action.Contains("actions")) { $action["actions"] }),
            $(if (
                $action.Contains("else") -and
                $action["else"] -is [System.Collections.IDictionary] -and
                $action["else"].Contains("actions")
            ) { $action["else"]["actions"] }),
            $(if (
                $action.Contains("default") -and
                $action["default"] -is [System.Collections.IDictionary] -and
                $action["default"].Contains("actions")
            ) { $action["default"]["actions"] })
        )) {
            if ($childMap -is [System.Collections.IDictionary]) {
                $childLength = Get-MaxWorkflowActionNameLength $childMap
                if ($childLength -gt $maxLength) {
                    $maxLength = $childLength
                }
            }
        }

        if (
            $action.Contains("cases") -and
            $action["cases"] -is [System.Collections.IDictionary]
        ) {
            foreach ($caseName in $action["cases"].Keys) {
                $case = $action["cases"][$caseName]
                if (
                    $case -is [System.Collections.IDictionary] -and
                    $case.Contains("actions") -and
                    $case["actions"] -is [System.Collections.IDictionary]
                ) {
                    $childLength = Get-MaxWorkflowActionNameLength $case["actions"]
                    if ($childLength -gt $maxLength) {
                        $maxLength = $childLength
                    }
                }
            }
        }
    }

    return $maxLength
}

function Get-MaxWorkflowExpressionLength {

    param(
        $Node
    )

    if ($null -eq $Node) {
        return 0
    }

    if ($Node -is [string]) {
        if ($Node.StartsWith("@")) {
            return $Node.Length
        }
        return 0
    }

    $maxLength = 0

    if ($Node -is [System.Collections.IDictionary]) {
        foreach ($key in $Node.Keys) {
            $length = Get-MaxWorkflowExpressionLength $Node[$key]
            if ($length -gt $maxLength) {
                $maxLength = $length
            }
        }
        return $maxLength
    }

    if (
        $Node -is [System.Collections.IEnumerable] -and
        $Node -isnot [string]
    ) {
        foreach ($item in $Node) {
            $length = Get-MaxWorkflowExpressionLength $item
            if ($length -gt $maxLength) {
                $maxLength = $length
            }
        }
    }

    return $maxLength
}

function Test-WorkflowRunAfterGraph {

    param(
        $ActionMap,
        [string]$Path = "ROOT"
    )

    $errors =
        New-Object System.Collections.Generic.List[string]

    if (
        $null -eq $ActionMap -or
        $ActionMap -isnot [System.Collections.IDictionary]
    ) {
        return @()
    }

    $validRunAfterStatuses = @(
        "Succeeded",
        "Failed",
        "Skipped",
        "TimedOut"
    )

    $indegree = @{}
    $dependents = @{}

    foreach ($actionName in $ActionMap.Keys) {
        $name = [string]$actionName
        $indegree[$name] = 0
        $dependents[$name] =
            New-Object System.Collections.Generic.List[string]
    }

    foreach ($actionName in $ActionMap.Keys) {

        $name = [string]$actionName
        $action = $ActionMap[$actionName]

        if ($action -isnot [System.Collections.IDictionary]) {
            continue
        }

        if (
            $action.Contains("runAfter") -and
            $action["runAfter"] -is [System.Collections.IDictionary]
        ) {
            foreach ($dependencyName in $action["runAfter"].Keys) {
                $dependency = [string]$dependencyName

                if (!$ActionMap.Contains($dependencyName)) {
                    $errors.Add(
                        "$Path/$name runAfter references missing same-scope action '$dependency'."
                    )
                    continue
                }

                $indegree[$name] = [int]$indegree[$name] + 1
                $dependents[$dependency].Add($name)

                foreach ($status in @($action["runAfter"][$dependencyName])) {
                    if ($validRunAfterStatuses -notcontains [string]$status) {
                        $errors.Add(
                            "$Path/$name runAfter uses invalid status '$status' for dependency '$dependency'."
                        )
                    }
                }
            }
        }
    }

    $queue =
        New-Object System.Collections.Generic.Queue[string]

    foreach ($name in $indegree.Keys) {
        if ([int]$indegree[$name] -eq 0) {
            $queue.Enqueue([string]$name)
        }
    }

    $processed = 0

    while ($queue.Count -gt 0) {
        $current = $queue.Dequeue()
        $processed++

        foreach ($dependent in $dependents[$current]) {
            $indegree[$dependent] = [int]$indegree[$dependent] - 1
            if ([int]$indegree[$dependent] -eq 0) {
                $queue.Enqueue([string]$dependent)
            }
        }
    }

    if ($processed -lt $ActionMap.Count) {
        $errors.Add(
            "$Path contains a circular runAfter dependency."
        )
    }

    foreach ($actionName in $ActionMap.Keys) {

        $name = [string]$actionName
        $action = $ActionMap[$actionName]

        if ($action -isnot [System.Collections.IDictionary]) {
            continue
        }

        $childMaps = @(
            [pscustomobject]@{ Name = "actions"; Map = $(if ($action.Contains("actions")) { $action["actions"] }) },
            [pscustomobject]@{ Name = "else"; Map = $(if (
                $action.Contains("else") -and
                $action["else"] -is [System.Collections.IDictionary] -and
                $action["else"].Contains("actions")
            ) { $action["else"]["actions"] }) },
            [pscustomobject]@{ Name = "default"; Map = $(if (
                $action.Contains("default") -and
                $action["default"] -is [System.Collections.IDictionary] -and
                $action["default"].Contains("actions")
            ) { $action["default"]["actions"] }) }
        )

        foreach ($child in $childMaps) {
            if ($child.Map -is [System.Collections.IDictionary]) {
                foreach ($childError in @(Test-WorkflowRunAfterGraph $child.Map "$Path/$name/$($child.Name)")) {
                    $errors.Add([string]$childError)
                }
            }
        }

        if (
            $action.Contains("cases") -and
            $action["cases"] -is [System.Collections.IDictionary]
        ) {
            foreach ($caseName in $action["cases"].Keys) {
                $case = $action["cases"][$caseName]
                if (
                    $case -is [System.Collections.IDictionary] -and
                    $case.Contains("actions") -and
                    $case["actions"] -is [System.Collections.IDictionary]
                ) {
                    foreach ($childError in @(Test-WorkflowRunAfterGraph $case["actions"] "$Path/$name/case:$caseName")) {
                        $errors.Add([string]$childError)
                    }
                }
            }
        }
    }

    return @($errors)
}

function Remove-ExcelTopLevelEntries {

    param(
        $Object
    )

    if (!$Object) {
        return
    }

    foreach ($property in @($Object.PSObject.Properties)) {

        $valueJson =
            $property.Value |
            ConvertTo-Json -Depth 30 -Compress

        if (
            $property.Name -match "excelonlinebusiness" -or
            $valueJson -match "excelonlinebusiness"
        ) {
            $Object.PSObject.Properties.Remove(
                $property.Name
            )
        }
    }
}

# ============================================================
# GLOBAL VARIABLES
# ============================================================

$erpMaintenanceSite =
    "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP"

$erpProjectsListId =
    "6f191c2a-5eef-43cd-af0f-c099bfae468f"

$erpRequisitionsListId =
    "40736b0b-e410-4578-af1e-a17c9606b196"

# ERP Source Documents list GUID was captured and validated during
# v1.0.7A deployment preflight. Do not replace it with a guessed list name.

$root = [ordered]@{}

$root["Initialize_Continue_Processing"] =
    New-InitializeVariable `
        "Continue Processing" `
        "boolean" `
        $true

$root["Initialize_Intake_Status"] =
    New-InitializeVariable `
        "Intake Status" `
        "string" `
        "NEW" `
        "Initialize_Continue_Processing"

$root["Initialize_Functional_Area"] =
    New-InitializeVariable `
        "Functional Area" `
        "string" `
        "UNCLASSIFIED" `
        "Initialize_Intake_Status"

$root["Initialize_Document_Family"] =
    New-InitializeVariable `
        "Document Family" `
        "string" `
        "UNCLASSIFIED" `
        "Initialize_Functional_Area"

$root["Initialize_Classification_Reason"] =
    New-InitializeVariable `
        "Classification Reason" `
        "string" `
        "" `
        "Initialize_Document_Family"

$root["Initialize_Project_Number"] =
    New-InitializeVariable `
        "Project Number Candidate" `
        "string" `
        "" `
        "Initialize_Classification_Reason"

$root["Initialize_Validation_Status"] =
    New-InitializeVariable `
        "Validation Status" `
        "string" `
        "NOT_EVALUATED" `
        "Initialize_Project_Number"

$root["Initialize_Write_Disposition"] =
    New-InitializeVariable `
        "Write Disposition" `
        "string" `
        "NOT_EVALUATED" `
        "Initialize_Validation_Status"

$root["Initialize_ERP_Project_ID"] =
    New-InitializeVariable `
        "ERP Project ID" `
        "integer" `
        0 `
        "Initialize_Write_Disposition"

$root["Initialize_ERP_Requisition_ID"] =
    New-InitializeVariable `
        "ERP Requisition ID" `
        "integer" `
        0 `
        "Initialize_ERP_Project_ID"

$root["Initialize_Ingestion_Mode"] =
    New-InitializeVariable `
        "Ingestion Mode" `
        "string" `
        "LIVE" `
        "Initialize_ERP_Requisition_ID"

$root["Initialize_ERP_Intake_Log_ID"] =
    New-InitializeVariable `
        "ERP Intake Log ID" `
        "integer" `
        0 `
        "Initialize_Ingestion_Mode"

$root["Initialize_Replay_Detected"] =
    New-InitializeVariable `
        "Replay Detected" `
        "boolean" `
        $false `
        "Initialize_ERP_Intake_Log_ID"

$root["Initialize_Intake_Retry_Count"] =
    New-InitializeVariable `
        "Intake Retry Count" `
        "integer" `
        0 `
        "Initialize_Replay_Detected"

# Local routing flag only. This variable is NEVER used by root CATCH to
# suppress failures. It only routes a validated post-claim collision into
# the shared existing-event state machine at a shallower nesting level.
$root["Initialize_Use_Refetched_Event_State_Machine"] =
    New-InitializeVariable `
        "Use Refetched Event State Machine" `
        "boolean" `
        $false `
        "Initialize_Intake_Retry_Count"

$root["Initialize_ERP_Source_Document_ID"] =
    New-InitializeVariable `
        "ERP Source Document ID" `
        "integer" `
        0 `
        "Initialize_Use_Refetched_Event_State_Machine"

# READY3 monotonic Source Document state.
# Both the normal-find path and create/collision-refetch path populate these
# snapshot variables. A SINGLE shared event-order gate then decides whether
# the registry may advance, must remain unchanged, or must reject a stale
# event as SUPERSEDED_NO_WRITE.
$root["Initialize_Persisted_Source_Document_Modified"] =
    New-InitializeVariable `
        "Persisted Source Document Modified" `
        "string" `
        "" `
        "Initialize_ERP_Source_Document_ID"

$root["Initialize_Persisted_Source_Document_Event_Key"] =
    New-InitializeVariable `
        "Persisted Source Document Event Key" `
        "string" `
        "" `
        "Initialize_Persisted_Source_Document_Modified"

$root["Initialize_Persisted_Source_Document_Attention_Status"] =
    New-InitializeVariable `
        "Persisted Source Document Attention Status" `
        "string" `
        "" `
        "Initialize_Persisted_Source_Document_Event_Key"

$root["Initialize_Persisted_Source_Document_Review_State"] =
    New-InitializeVariable `
        "Persisted Source Document Review State" `
        "string" `
        "" `
        "Initialize_Persisted_Source_Document_Attention_Status"

$root["Initialize_Source_Document_Event_Relation"] =
    New-InitializeVariable `
        "Source Document Event Relation" `
        "string" `
        "NOT_EVALUATED" `
        "Initialize_Persisted_Source_Document_Review_State"

$root["Initialize_Maintenance_Write_Succeeded"] =
    New-InitializeVariable `
        "Maintenance Write Succeeded" `
        "boolean" `
        $false `
        "Initialize_Source_Document_Event_Relation"

$root["Initialize_Processor_Available"] =
    New-InitializeVariable `
        "Processor Available" `
        "boolean" `
        $false `
        "Initialize_Maintenance_Write_Succeeded"

$root["Initialize_Processor_Name"] =
    New-InitializeVariable `
        "Processor Name" `
        "string" `
        "" `
        "Initialize_Processor_Available"

# ============================================================
# TRY SCOPE
# ============================================================

$try = [ordered]@{}

# ============================================================
# 01 — COMMON SOURCE INTAKE
# ============================================================

$try["Source_File_Name"] =
    New-Compose `
        "@coalesce(triggerOutputs()?['body/{FilenameWithExtension}'],'')"

$try["Source_File_Name_Lower"] =
    New-Compose `
        "@toLower(outputs('Source_File_Name'))" `
        "Source_File_Name"

$try["Source_Path"] =
    New-Compose `
        "@coalesce(triggerOutputs()?['body/{Path}'],'')" `
        "Source_File_Name_Lower"

$try["Source_Path_Lower"] =
    New-Compose `
        "@toLower(outputs('Source_Path'))" `
        "Source_Path"

$try["Source_Identifier"] =
    New-Compose `
        "@coalesce(triggerOutputs()?['body/{Identifier}'],'')" `
        "Source_Path_Lower"

# Stable identity for this source library.
# SharePoint list item ID remains stable across rename/move operations
# within the same document library. We no longer fall back to a path
# as the record identity.

$try["Source_Item_ID"] =
    New-Compose `
        "@string(coalesce(triggerOutputs()?['body/ID'],triggerOutputs()?['body/ItemId'],''))" `
        "Source_Identifier"

# Keep a true UniqueId/GUID only when SharePoint actually supplies one.
# Do not substitute Identifier/path into this field.

$try["Source_Unique_ID"] =
    New-Compose `
        "@coalesce(triggerOutputs()?['body/{UniqueId}'],triggerOutputs()?['body/UniqueId'],'')" `
        "Source_Item_ID"

$try["Source_Raw_Link"] =
    New-Compose `
        "@coalesce(triggerOutputs()?['body/{Link}'],'')" `
        "Source_Unique_ID"

$try["Source_Link_GUID_From_Raw_Link"] =
    New-Compose `
        "@toLower(if(contains(outputs('Source_Raw_Link'),'?d=w'),first(split(last(split(outputs('Source_Raw_Link'),'?d=w')),'&')),if(contains(outputs('Source_Raw_Link'),'&d=w'),first(split(last(split(outputs('Source_Raw_Link'),'&d=w')),'&')),'')))" `
        "Source_Raw_Link"

$sourceUniqueIdGuidExpression =
    "toLower(replace(replace(replace(outputs('Source_Unique_ID'),'{',''),'}',''),'-',''))"

$sourceUniqueIdNonHexExpression =
    $sourceUniqueIdGuidExpression

foreach ($hexCharacter in "0123456789abcdef".ToCharArray()) {
    $sourceUniqueIdNonHexExpression =
        "replace($sourceUniqueIdNonHexExpression,'$hexCharacter','')"
}

$sourceLinkGuidFromRawLinkExpression =
    "toLower(replace(replace(replace(outputs('Source_Link_GUID_From_Raw_Link'),'{',''),'}',''),'-',''))"

# Prefer the stable file GUID over assumptions about sharing-link formats.
$try["Source_Link_GUID_Candidate"] =
    New-Compose `
        ("@if(and(equals(length($sourceUniqueIdGuidExpression),32),empty($sourceUniqueIdNonHexExpression))," +
            "$sourceUniqueIdGuidExpression,if(startsWith(outputs('Source_Raw_Link'),'https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects/'),$sourceLinkGuidFromRawLinkExpression,''))") `
        "Source_Link_GUID_From_Raw_Link"

$sourceLinkGuidNonHexExpression =
    "outputs('Source_Link_GUID_Candidate')"

foreach ($hexCharacter in "0123456789abcdef".ToCharArray()) {
    $sourceLinkGuidNonHexExpression =
        "replace($sourceLinkGuidNonHexExpression,'$hexCharacter','')"
}

# Resolve the file by library item ID when the trigger omits its file GUID.
# A library display form is not a document-opening URL.
$sourceNoiseExpression =
    "or(equals(coalesce(triggerOutputs()?['body/{IsFolder}'],false),true)," +
    "startsWith(outputs('Source_File_Name_Lower'),'~$'),startsWith(outputs('Source_File_Name_Lower'),'._')," +
    "endsWith(outputs('Source_File_Name_Lower'),'.tmp'),endsWith(outputs('Source_File_Name_Lower'),'.temp')," +
    "equals(outputs('Source_File_Name_Lower'),'thumbs.db'),equals(outputs('Source_File_Name_Lower'),'desktop.ini')," +
    "equals(outputs('Source_File_Name_Lower'),'.ds_store'))"
$candidateGuidValid =
    "and(equals(length(outputs('Source_Link_GUID_Candidate')),32),empty($sourceLinkGuidNonHexExpression),not(equals(outputs('Source_Link_GUID_Candidate'),'00000000000000000000000000000000')))"
$try["Resolve_Source_File_Identity"] = [ordered]@{
    type = "If"
    runAfter = New-RunAfter "Source_Link_GUID_Candidate"
    expression = "@and(not($candidateGuidValid),isInt(outputs('Source_Item_ID')),not($sourceNoiseExpression))"
    actions = [ordered]@{
        "Read_Source_File_Identity" = [ordered]@{
            type = "OpenApiConnection"
            runAfter = [ordered]@{}
            inputs = [ordered]@{
                host = [ordered]@{
                    apiId = "/providers/Microsoft.PowerApps/apis/shared_sharepointonline"
                    connectionName = "shared_sharepointonline"
                    operationId = "HttpRequest"
                }
                parameters = [ordered]@{
                    dataset = "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects"
                    "parameters/method" = "GET"
                    "parameters/uri" = "_api/web/lists/getbytitle('600000 Projects')/items(@{outputs('Source_Item_ID')})/File?`$select=UniqueId"
                    "parameters/headers" = [ordered]@{ Accept = "application/json;odata=nometadata" }
                }
                authentication = "@parameters('$authentication')"
                retryPolicy = [ordered]@{ type = "exponential"; count = 2; interval = "PT10S" }
            }
        }
    }
    else = [ordered]@{ actions = [ordered]@{} }
}
$try["Source_File_GUID"] = New-Compose (
    "@if($candidateGuidValid,outputs('Source_Link_GUID_Candidate')," +
    "toLower(replace(replace(replace(coalesce(body('Read_Source_File_Identity')?['UniqueId'],''),'{',''),'}',''),'-','')))"
) "Resolve_Source_File_Identity"
$resolvedGuidNonHex = "outputs('Source_File_GUID')"
foreach ($hexCharacter in "0123456789abcdef".ToCharArray()) {
    $resolvedGuidNonHex = "replace($resolvedGuidNonHex,'$hexCharacter','')"
}
$sourceLinkExpression =
    "@if(or(not(isInt(outputs('Source_Item_ID'))),$sourceNoiseExpression),''," +
    "if(and(equals(length(outputs('Source_File_GUID')),32),empty($resolvedGuidNonHex),not(equals(outputs('Source_File_GUID'),'00000000000000000000000000000000')))," +
    "concat('https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects/_layouts/15/Doc.aspx?sourcedoc=%7B'," +
    "substring(outputs('Source_File_GUID'),0,8),'-'," +
    "substring(outputs('Source_File_GUID'),8,4),'-'," +
    "substring(outputs('Source_File_GUID'),12,4),'-'," +
    "substring(outputs('Source_File_GUID'),16,4),'-'," +
    "substring(outputs('Source_File_GUID'),20,12),'%7D&action=default')," +
    "int('SOURCE_FILE_GUID_NOT_RESOLVED')))"

$try["Source_Link"] =
    New-Compose `
        $sourceLinkExpression `
        "Source_File_GUID"

$try["Source_Created"] =
    New-Compose `
        "@coalesce(triggerOutputs()?['body/Created'],'')" `
        "Source_Link"

$try["Source_Modified"] =
    New-Compose `
        "@coalesce(triggerOutputs()?['body/Modified'],'')" `
        "Source_Created"

$try["Source_Version"] =
    New-Compose `
        "@coalesce(triggerOutputs()?['body/{VersionNumber}'],triggerOutputs()?['body/OData__UIVersionString'],'')" `
        "Source_Modified"

$try["File_Extension"] =
    New-Compose `
        "@if(contains(outputs('Source_File_Name_Lower'),'.'),last(split(outputs('Source_File_Name_Lower'),'.')),'')" `
        "Source_Version"

# Tokenize common separators so SAT remains distinct from SATCOM.

$try["Source_File_Name_Tokens"] =
    New-Compose `
        "@concat(' ',replace(replace(replace(replace(replace(outputs('Source_File_Name_Lower'),'-',' '),'_',' '),'.',' '),'(',' '),')',' '),' ')" `
        "File_Extension"

$try["Source_Record_Key"] =
    New-Compose `
        "@if(empty(outputs('Source_Item_ID')),'',concat('SI_PROJECTS|600000_PROJECTS|',string(outputs('Source_Item_ID'))))" `
        "Source_File_Name_Tokens"

# Event identity includes BOTH version and modified timestamp.
# This preserves replay identity even when a rename/move does not
# increment the document version.

$try["Source_Event_Key"] =
    New-Compose `
        "@if(empty(outputs('Source_Record_Key')),'',concat(outputs('Source_Record_Key'),'|v=',if(empty(outputs('Source_Version')),'NA',outputs('Source_Version')),'|m=',string(outputs('Source_Modified'))))" `
        "Source_Record_Key"

# ============================================================
# 02 — SAFETY / IDENTITY
# ============================================================

$safetyNoise = "@$sourceNoiseExpression"

$try["Safety_Gate_Source_Noise"] = [ordered]@{
    runAfter   = New-RunAfter "Source_Event_Key"
    type       = "If"
    expression = $safetyNoise

    actions = [ordered]@{
        "Set_Do_Not_Process" =
            New-SetVariable `
                "Continue Processing" `
                $false

        "Set_Status_Ignored" =
            New-SetVariable `
                "Intake Status" `
                "IGNORED_SOURCE_NOISE" `
                "Set_Do_Not_Process"

        "Set_Write_Disposition_Ignored" =
            New-SetVariable `
                "Write Disposition" `
                "IGNORED_NO_WRITE" `
                "Set_Status_Ignored"
    }

    else = [ordered]@{
        actions = [ordered]@{}
    }
}


# ============================================================
# 02B — IDENTITY VALIDATION
# Stable identity MUST be valid before a keyed Intake Log claim is attempted.
# Noise already marked Continue Processing = false is left untouched.
# ============================================================

$identityInvalidExpression =
    New-And @(
        (
            New-Equals `
                "@variables('Continue Processing')" `
                $true
        ),
        (
            New-Or @(
                (
                    New-Equals `
                        "@empty(outputs('Source_Item_ID'))" `
                        $true
                ),
                (
                    New-Equals `
                        "@empty(outputs('Source_Record_Key'))" `
                        $true
                ),
                (
                    New-Equals `
                        "@empty(outputs('Source_Event_Key'))" `
                        $true
                ),
                (
                    New-Equals `
                        "@empty(outputs('Source_Modified'))" `
                        $true
                )
            )
        )
    )

$try["Identity_Validation_Gate"] = [ordered]@{
    runAfter   = New-RunAfter "Safety_Gate_Source_Noise"
    type       = "If"
    expression = $identityInvalidExpression

    actions = [ordered]@{
        "Set_Do_Not_Process_Invalid_Identity" =
            New-SetVariable `
                "Continue Processing" `
                $false

        "Set_Status_Invalid_Identity" =
            New-SetVariable `
                "Intake Status" `
                "NEEDS_REVIEW" `
                "Set_Do_Not_Process_Invalid_Identity"

        "Set_Write_Disposition_Invalid_Identity" =
            New-SetVariable `
                "Write Disposition" `
                "INVALID_IDENTITY_NO_INTAKE_CLAIM" `
                "Set_Status_Invalid_Identity"

        "Set_Validation_Invalid_Identity" =
            New-SetVariable `
                "Validation Status" `
                "NEEDS_REVIEW" `
                "Set_Write_Disposition_Invalid_Identity"
    }

    else = [ordered]@{
        actions = [ordered]@{}
    }
}


# ============================================================
# 03 — PERSISTENT INTAKE / REPLAY LOG
# ERP Intake Log display name SourceEventKey maps to internal field Title; Title MUST be unique.
# ============================================================

function New-ExistingIntakeEventHandling {

    param(
        [string]$FindActionName,
        [string]$Suffix = ""
    )

    $actions =
        [ordered]@{}

    $setIdName =
        "Set_ERP_Intake_Log_ID_Existing" +
        $Suffix

    $retryableDecisionName =
        "Existing_Event_Retryable_Decision" +
        $Suffix

    $retryLimitDecisionName =
        "Retry_Limit_Decision" +
        $Suffix

    $setRetryCountName =
        "Set_Intake_Retry_Count" +
        $Suffix

    $setReplayFalseRetryName =
        "Set_Replay_Detected_False_For_Retry" +
        $Suffix

    $setContinueRetryName =
        "Set_Continue_Processing_Retry" +
        $Suffix

    $setStatusRetryName =
        "Set_Status_Retrying" +
        $Suffix

    $setDispositionRetryName =
        "Set_Write_Disposition_Retry" +
        $Suffix

    $retryUpdateTag =
        "Update_ERP_Intake_Event_Retry" +
        $Suffix

    $retryPersistenceGateName =
        "Persist_ERP_Intake_Event_Retry" +
        $Suffix

    $terminalStateDecisionName =
        "Terminal_Retry_State_Decision" +
        $Suffix

    $activeProcessingDecisionName =
        "Active_Processing_Decision" +
        $Suffix

    $replayUpdateTag =
        "Update_ERP_Intake_Event_Replay" +
        $Suffix

    $replayPersistenceGateName =
        "Persist_ERP_Intake_Event_Replay" +
        $Suffix

    $retryExhaustedUpdateTag =
        "Update_ERP_Intake_Event_Retry_Exhausted" +
        $Suffix

    $retryExhaustedPersistenceGateName =
        "Persist_ERP_Intake_Event_Retry_Exhausted" +
        $Suffix

    $existing =
        "first(body('" +
        $FindActionName +
        "')?['value'])"

    $processStatusExpression =
        "@toUpper(string(coalesce(" +
        $existing +
        "?['ProcessStatus'],'')))"

    $retryStatusExpression =
        "@toUpper(string(coalesce(" +
        $existing +
        "?['RetryStatus'],'')))"

    $retryCountExpression =
        "@int(coalesce(" +
        $existing +
        "?['RetryCount'],0))"

    $staleExpression =
        "@lessOrEquals(" +
        "ticks(coalesce(" +
        $existing +
        "?['LastSeen'],'1900-01-01T00:00:00Z'))," +
        "ticks(addMinutes(utcNow(),-" +
        [string]$processingStaleMinutes +
        ")))"

    $retryableExpression =
        New-Or @(
            (
                New-Equals `
                    $retryStatusExpression `
                    "RETRY_REQUIRED"
            ),
            (
                New-And @(
                    (
                        New-Equals `
                            $processStatusExpression `
                            "ERROR"
                    ),
                    (
                        New-Equals `
                            ("@not(equals(" + $retryStatusExpression.Substring(1) + ",'RETRY_EXHAUSTED'))") `
                            $true
                    )
                )
            ),
            (
                New-And @(
                    (
                        New-Equals `
                            $processStatusExpression `
                            "PROCESSING"
                    ),
                    (
                        New-Equals `
                            $staleExpression `
                            $true
                    )
                )
            )
        )

    $actions[$setIdName] =
        New-SetVariable `
            "ERP Intake Log ID" `
            ("@" + $existing + "?['ID']")

    $actions[$retryableDecisionName] = [ordered]@{
        runAfter   = New-RunAfter $setIdName
        type       = "If"
        expression = $retryableExpression

        actions = [ordered]@{
            $retryLimitDecisionName = [ordered]@{
                runAfter = [ordered]@{}
                type     = "If"

                expression =
                    New-Equals `
                        ("@less(" + $retryCountExpression.Substring(1) + "," + [string]$maxIntakeRetries + ")") `
                        $true

                actions = [ordered]@{
                    $setRetryCountName =
                        New-SetVariable `
                            "Intake Retry Count" `
                            ("@add(" + $retryCountExpression.Substring(1) + ",1)")

                    $setReplayFalseRetryName =
                        New-SetVariable `
                            "Replay Detected" `
                            $false `
                            $setRetryCountName

                    $setContinueRetryName =
                        New-SetVariable `
                            "Continue Processing" `
                            $true `
                            $setReplayFalseRetryName

                    $setStatusRetryName =
                        New-SetVariable `
                            "Intake Status" `
                            "RETRYING" `
                            $setContinueRetryName

                    $setDispositionRetryName =
                        New-SetVariable `
                            "Write Disposition" `
                            "RETRY_PROCESSING" `
                            $setStatusRetryName

                }

                else = [ordered]@{
                    actions = [ordered]@{
                        ("Set_Replay_Detected_False_Retry_Exhausted" + $Suffix) =
                            New-SetVariable `
                                "Replay Detected" `
                                $false

                        ("Set_Do_Not_Process_Retry_Exhausted" + $Suffix) =
                            New-SetVariable `
                                "Continue Processing" `
                                $false `
                                ("Set_Replay_Detected_False_Retry_Exhausted" + $Suffix)

                        ("Set_Status_Retry_Exhausted" + $Suffix) =
                            New-SetVariable `
                                "Intake Status" `
                                "RETRY_EXHAUSTED" `
                                ("Set_Do_Not_Process_Retry_Exhausted" + $Suffix)

                        ("Set_Write_Disposition_Retry_Exhausted" + $Suffix) =
                            New-SetVariable `
                                "Write Disposition" `
                                "NEEDS_ATTENTION_RETRY_EXHAUSTED" `
                                ("Set_Status_Retry_Exhausted" + $Suffix)

                    }
                }
            }
        }

        else = [ordered]@{
            actions = [ordered]@{
                $terminalStateDecisionName = [ordered]@{
                    runAfter = [ordered]@{}
                    type     = "If"

                    expression =
                        New-Equals `
                            $retryStatusExpression `
                            "RETRY_EXHAUSTED"

                    actions = [ordered]@{
                        ("Set_Replay_Detected_False_Terminal" + $Suffix) =
                            New-SetVariable `
                                "Replay Detected" `
                                $false

                        ("Set_Do_Not_Process_Terminal" + $Suffix) =
                            New-SetVariable `
                                "Continue Processing" `
                                $false `
                                ("Set_Replay_Detected_False_Terminal" + $Suffix)

                        ("Set_Status_Terminal_Retry_Exhausted" + $Suffix) =
                            New-SetVariable `
                                "Intake Status" `
                                "RETRY_EXHAUSTED" `
                                ("Set_Do_Not_Process_Terminal" + $Suffix)

                        ("Set_Write_Disposition_Terminal_Retry_Exhausted" + $Suffix) =
                            New-SetVariable `
                                "Write Disposition" `
                                "NEEDS_ATTENTION_RETRY_EXHAUSTED" `
                                ("Set_Status_Terminal_Retry_Exhausted" + $Suffix)
                    }

                    else = [ordered]@{
                        actions = [ordered]@{
                            $activeProcessingDecisionName = [ordered]@{
                                runAfter = [ordered]@{}
                                type     = "If"

                                expression =
                                    New-Equals `
                                        $processStatusExpression `
                                        "PROCESSING"

                                actions = [ordered]@{
                                    ("Set_Replay_Detected_False_Active" + $Suffix) =
                                        New-SetVariable `
                                            "Replay Detected" `
                                            $false

                                    ("Set_Do_Not_Process_Active" + $Suffix) =
                                        New-SetVariable `
                                            "Continue Processing" `
                                            $false `
                                            ("Set_Replay_Detected_False_Active" + $Suffix)

                                    ("Set_Status_Already_In_Progress" + $Suffix) =
                                        New-SetVariable `
                                            "Intake Status" `
                                            "ALREADY_IN_PROGRESS" `
                                            ("Set_Do_Not_Process_Active" + $Suffix)

                                    ("Set_Write_Disposition_Already_In_Progress" + $Suffix) =
                                        New-SetVariable `
                                            "Write Disposition" `
                                            "NO_WRITE_ACTIVE_PROCESSING" `
                                            ("Set_Status_Already_In_Progress" + $Suffix)
                                }

                                else = [ordered]@{
                                    actions = [ordered]@{
                                        ("Set_Replay_Detected_True" + $Suffix) =
                                            New-SetVariable `
                                                "Replay Detected" `
                                                $true

                                        ("Set_Do_Not_Process_Replay" + $Suffix) =
                                            New-SetVariable `
                                                "Continue Processing" `
                                                $false `
                                                ("Set_Replay_Detected_True" + $Suffix)

                                        ("Set_Status_Replay_No_Change" + $Suffix) =
                                            New-SetVariable `
                                                "Intake Status" `
                                                "EXISTING_NO_CHANGE" `
                                                ("Set_Do_Not_Process_Replay" + $Suffix)

                                        ("Set_Write_Disposition_Replay" + $Suffix) =
                                            New-SetVariable `
                                                "Write Disposition" `
                                                "NO_CHANGE_REPLAY" `
                                                ("Set_Status_Replay_No_Change" + $Suffix)

                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    # v1.0.7A CONTROL-DEPTH HARDENING:
    # Persist retry state OUTSIDE Retry_Limit_Decision. The retry decision
    # only sets state variables; the sibling gate owns the REST update.
    # This preserves behavior while keeping the collision retry write path
    # below the Power Automate control-nesting ceiling.
    $actions[$retryPersistenceGateName] = [ordered]@{
        runAfter =
            New-RunAfter $retryableDecisionName

        type =
            "If"

        expression =
            New-Equals `
                "@variables('Intake Status')" `
                "RETRYING"

        actions = [ordered]@{
            $retryUpdateTag =
                New-SPUpdateItem `
                    $erpIntakeLogListId `
                    "@variables('ERP Intake Log ID')" `
                    ([ordered]@{
                        "Title" = "@outputs('Source_Event_Key')"
                        "SourceRecordKey" = "@outputs('Source_Record_Key')"
                        "IngestionMode" = "@variables('Ingestion Mode')"
                        "FirstSeen" = ("@coalesce(" + $existing + "?['FirstSeen'],utcNow())")
                        "LastSeen" = "@utcNow()"
                        "ProcessStatus" = "PROCESSING"
                        "RetryStatus" = "RETRYING"
                        "RetryCount" = "@variables('Intake Retry Count')"
                        "ReplayDetected" = $false
                        "ReplayCount" = ("@int(coalesce(" + $existing + "?['ReplayCount'],0))")
                        "SourceSystem" = "Systems Integration Projects"
                        "SourceItemID" = "@outputs('Source_Item_ID')"
                        "FileName" = "@outputs('Source_File_Name')"
                        "SourceDocumentURL" = "@outputs('Source_Link')"
                        "SourcePath" = "@outputs('Source_Path')"
                        "LastSourceSync" = "@utcNow()"
                    }) `
                    "" `
                    $retryUpdateTag
        }

        else = [ordered]@{
            actions = [ordered]@{
                ("Retry_Persistence_Not_Required" + $Suffix) =
                    New-Compose "NO_RETRY_STATE_TO_PERSIST"
            }
        }
    }

    # Persist a newly reached retry-exhausted state outside the nested
    # Retry_Limit_Decision. A row that was already RETRY_EXHAUSTED is not
    # rewritten merely because the same terminal event is seen again.
    $actions[$retryExhaustedPersistenceGateName] = [ordered]@{
        runAfter =
            New-RunAfter $retryableDecisionName

        type =
            "If"

        expression =
            New-And @(
                (
                    New-Equals `
                        "@variables('Intake Status')" `
                        "RETRY_EXHAUSTED"
                ),
                (
                    New-Equals `
                        ("@not(equals(" + $retryStatusExpression.Substring(1) + ",'RETRY_EXHAUSTED'))") `
                        $true
                )
            )

        actions = [ordered]@{
            $retryExhaustedUpdateTag =
                New-SPUpdateItem `
                    $erpIntakeLogListId `
                    "@variables('ERP Intake Log ID')" `
                    ([ordered]@{
                        "Title" = "@outputs('Source_Event_Key')"
                        "SourceRecordKey" = "@outputs('Source_Record_Key')"
                        "IngestionMode" = "@variables('Ingestion Mode')"
                        "FirstSeen" = ("@coalesce(" + $existing + "?['FirstSeen'],utcNow())")
                        "LastSeen" = "@utcNow()"
                        "ProcessStatus" = "ERROR"
                        "RetryStatus" = "RETRY_EXHAUSTED"
                        "RetryCount" = $retryCountExpression
                        "ReplayDetected" = $false
                        "ReplayCount" = ("@int(coalesce(" + $existing + "?['ReplayCount'],0))")
                        "SourceSystem" = "Systems Integration Projects"
                        "SourceItemID" = "@outputs('Source_Item_ID')"
                        "FileName" = "@outputs('Source_File_Name')"
                        "SourceDocumentURL" = "@outputs('Source_Link')"
                        "SourcePath" = "@outputs('Source_Path')"
                        "IntakeStatus" = "RETRY_EXHAUSTED"
                        "WriteDisposition" = "NEEDS_ATTENTION_RETRY_EXHAUSTED"
                        "LastSourceSync" = "@utcNow()"
                    }) `
                    "" `
                    $retryExhaustedUpdateTag
        }

        else = [ordered]@{
            actions = [ordered]@{
                ("Retry_Exhausted_Persistence_Not_Required" + $Suffix) =
                    New-Compose "NO_NEW_RETRY_EXHAUSTED_STATE_TO_PERSIST"
            }
        }
    }

    # v1.0.7A FIX:
    # Persist exact-replay telemetry OUTSIDE the nested
    # Terminal_Retry_State_Decision -> Active_Processing_Decision branch.
    #
    # This preserves all replay semantics while removing the REST update
    # Scope + validation If from the deepest collision path.
    $actions[$replayPersistenceGateName] = [ordered]@{
        runAfter =
            New-RunAfter $retryableDecisionName

        type =
            "If"

        expression =
            New-Equals `
                "@variables('Replay Detected')" `
                $true

        actions = [ordered]@{
            $replayUpdateTag =
                New-SPUpdateItem `
                    $erpIntakeLogListId `
                    "@variables('ERP Intake Log ID')" `
                    ([ordered]@{
                        "Title" = "@outputs('Source_Event_Key')"
                        "SourceRecordKey" = "@outputs('Source_Record_Key')"
                        "IngestionMode" = "@variables('Ingestion Mode')"
                        "FirstSeen" = ("@coalesce(" + $existing + "?['FirstSeen'],utcNow())")
                        "LastSeen" = "@utcNow()"
                        "ProcessStatus" = ("@coalesce(" + $existing + "?['ProcessStatus'],'SUCCESS')")
                        "RetryStatus" = ("@coalesce(" + $existing + "?['RetryStatus'],'NONE')")
                        "RetryCount" = $retryCountExpression
                        "ReplayDetected" = $true
                        "ReplayCount" = ("@add(int(coalesce(" + $existing + "?['ReplayCount'],0)),1)")
                        "LastReplaySeen" = "@utcNow()"
                        "SourceSystem" = "Systems Integration Projects"
                        "SourceItemID" = "@outputs('Source_Item_ID')"
                        "FileName" = "@outputs('Source_File_Name')"
                        "SourceDocumentURL" = "@outputs('Source_Link')"
                        "SourcePath" = "@outputs('Source_Path')"
                        "LastSourceSync" = "@utcNow()"
                    }) `
                    "" `
                    $replayUpdateTag
        }

        else = [ordered]@{
            actions = [ordered]@{
                ("Replay_Persistence_Not_Required" + $Suffix) =
                    New-Compose `
                        "NO_EXACT_REPLAY_TO_PERSIST"
            }
        }
    }

    return $actions
}

$replayActions = [ordered]@{}

$replayActions["Find_ERP_Intake_Event"] =
    New-SPGetItems `
        $erpIntakeLogListId `
        "Title eq '@{outputs('Source_Event_Key')}'" `
        1

$intakeCreateFields =
    [ordered]@{
        "Title" = "@outputs('Source_Event_Key')"
        "SourceRecordKey" = "@outputs('Source_Record_Key')"
        "IngestionMode" = "@variables('Ingestion Mode')"
        "FirstSeen" = "@utcNow()"
        "LastSeen" = "@utcNow()"
        "ProcessStatus" = "PROCESSING"
        "RetryStatus" = "NONE"
        "RetryCount" = 0
        "ReplayDetected" = $false
        "ReplayCount" = 0
        "SourceSystem" = "Systems Integration Projects"
        "SourceItemID" = "@outputs('Source_Item_ID')"
        "FileName" = "@outputs('Source_File_Name')"
        "SourceDocumentURL" = "@outputs('Source_Link')"
        "SourcePath" = "@outputs('Source_Path')"
        "LastSourceSync" = "@utcNow()"
    }

$intakeCreatePayload =
    [ordered]@{
        listItemCreateInfo =
            [ordered]@{
                FolderPath =
                    [ordered]@{
                        DecodedUrl =
                            "$erpMaintenanceSite/Lists/ERP Intake Log"
                    }

                UnderlyingObjectType =
                    0
            }

        formValues =
            @(New-SPValidateFormValues $intakeCreateFields)

        bNewDocumentUpdate =
            $false
    }

# ============================================================
# v1.0.7A EVENT CLAIM
# ============================================================
# The initial claim attempt is isolated inside its own Scope.
#
# Why:
# A cross-flow race can legitimately cause the unique Intake Log Title
# create to fail even though another flow successfully created the same
# event row.  The claim Scope is therefore followed by an explicit
# runAfter handler that runs after Succeeded / Failed / TimedOut.
#
# A validated collision is NOT a special simplified state machine.
# After refetch, collision validation sets a local routing variable. A sibling
# action then runs New-ExistingIntakeEventHandling, exactly like a normal
# pre-existing event, without deep nesting:
#   SUCCESS                -> replay / existing no change
#   active PROCESSING      -> already in progress
#   stale PROCESSING       -> bounded retry
#   ERROR / RETRY_REQUIRED -> bounded retry
#   RETRY_EXHAUSTED        -> terminal needs attention
#
# Real claim/schema failures remain failures and propagate to root CATCH.

$claimAttemptActions =
    [ordered]@{
        "Build_Create_ERP_Intake_Event_Body" =
            New-Compose `
                $intakeCreatePayload

        "Send_Create_ERP_Intake_Event_Request" = [ordered]@{
            runAfter =
                New-RunAfter "Build_Create_ERP_Intake_Event_Body"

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
                                $erpMaintenanceSite

                            "parameters/method" =
                                "POST"

                            "parameters/uri" =
                                "_api/web/lists(guid'$erpIntakeLogListId')/AddValidateUpdateItemUsingPath"

                            "parameters/headers" =
                                [ordered]@{
                                    Accept =
                                        "application/json;odata=nometadata"

                                    "Content-Type" =
                                        "application/json;odata=nometadata"
                                }

                            "parameters/body" =
                                "@string(coalesce(json(string(outputs('Build_Create_ERP_Intake_Event_Body')))?['inputs'],outputs('Build_Create_ERP_Intake_Event_Body')))"
                        }

                    authentication =
                        "@parameters('$authentication')"
                }
        }

        "Inspect_Create_ERP_Intake_Event_Field_Errors" = [ordered]@{
            runAfter =
                New-RunAfter `
                    "Send_Create_ERP_Intake_Event_Request" `
                    @(
                        "Succeeded",
                        "Failed",
                        "TimedOut"
                    )

            type =
                "Query"

            inputs =
                [ordered]@{
                    from =
                        "@coalesce(outputs('Send_Create_ERP_Intake_Event_Request')?['body']?['value'],json('[]'))"

                    where =
                        "@or(equals(item()?['HasException'],true),not(empty(item()?['ErrorMessage'])))"
                }
        }
    }

$findAfterClaimAction =
    New-SPGetItems `
        $erpIntakeLogListId `
        "Title eq '@{outputs('Source_Event_Key')}'" `
        1

$findAfterClaimAction["runAfter"] =
    New-RunAfter `
        "Attempt_Create_ERP_Intake_Event_Claim" `
        @(
            "Succeeded",
            "Failed",
            "TimedOut"
        )

$collisionExistingEventActions =
    New-ExistingIntakeEventHandling `
        "Find_ERP_Intake_Event_After_Claim" `
        "_Collision"

$replayActions["Replay_Event_Decision"] = [ordered]@{
    runAfter = New-RunAfter "Find_ERP_Intake_Event"
    type     = "If"

    expression =
        New-Equals `
            "@length(body('Find_ERP_Intake_Event')?['value'])" `
            0

    actions = [ordered]@{
        "Attempt_Create_ERP_Intake_Event_Claim" = [ordered]@{
            runAfter = [ordered]@{}
            type     = "Scope"
            actions  = $claimAttemptActions
        }

        "Find_ERP_Intake_Event_After_Claim" =
            $findAfterClaimAction

        "Resolve_ERP_Intake_Event_Claim" = [ordered]@{
            runAfter =
                New-RunAfter "Find_ERP_Intake_Event_After_Claim"

            type =
                "If"

            expression =
                New-Equals `
                    "@greater(length(body('Find_ERP_Intake_Event_After_Claim')?['value']),0)" `
                    $true

            actions = [ordered]@{
                "Validate_Claim_Row_Identity" = [ordered]@{
                    runAfter = [ordered]@{}
                    type     = "If"

                    expression =
                        New-And @(
                            (
                                New-Equals `
                                    "@coalesce(first(body('Find_ERP_Intake_Event_After_Claim')?['value'])?['Title'],'')" `
                                    "@outputs('Source_Event_Key')"
                            ),
                            (
                                New-Equals `
                                    "@coalesce(first(body('Find_ERP_Intake_Event_After_Claim')?['value'])?['SourceRecordKey'],'')" `
                                    "@outputs('Source_Record_Key')"
                            ),
                            (
                                New-Equals `
                                    "@empty(first(body('Find_ERP_Intake_Event_After_Claim')?['value'])?['ProcessStatus'])" `
                                    $false
                            )
                        )

                    actions = [ordered]@{
                        "Set_ERP_Intake_Log_ID_Post_Claim" =
                            New-SetVariable `
                                "ERP Intake Log ID" `
                                "@first(body('Find_ERP_Intake_Event_After_Claim')?['value'])?['ID']"

                        "Claim_Attempt_Clean_Decision" = [ordered]@{
                            runAfter =
                                New-RunAfter "Set_ERP_Intake_Log_ID_Post_Claim"

                            type     = "If"

                            expression =
                                New-And @(
                                    (
                                        New-Equals `
                                            "@toUpper(string(coalesce(actions('Send_Create_ERP_Intake_Event_Request')?['status'],'')))" `
                                            "SUCCEEDED"
                                    ),
                                    (
                                        New-Or @(
                                            (
                                                New-Equals `
                                                    "@outputs('Send_Create_ERP_Intake_Event_Request')?['statusCode']" `
                                                    200
                                            ),
                                            (
                                                New-Equals `
                                                    "@outputs('Send_Create_ERP_Intake_Event_Request')?['statusCode']" `
                                                    201
                                            )
                                        )
                                    ),
                                    (
                                        New-Equals `
                                            "@length(body('Inspect_Create_ERP_Intake_Event_Field_Errors'))" `
                                            0
                                    )
                                )

                            actions = [ordered]@{
                                "New_Intake_Event_Claim_Confirmed" =
                                    New-Compose `
                                        "NEW_EVENT_CLAIM_CONFIRMED"
                            }

                            else = [ordered]@{
                                actions = [ordered]@{
                                    "Validate_Claim_Collision_Evidence" = [ordered]@{
                                        runAfter = [ordered]@{}
                                        type     = "If"

                                        expression =
                                            New-Or @(
                                                (
                                                    New-And @(
                                                        (
                                                            New-Equals `
                                                                "@not(equals(toUpper(string(coalesce(actions('Send_Create_ERP_Intake_Event_Request')?['status'],''))),'SUCCEEDED'))" `
                                                                $true
                                                        ),
                                                        (
                                                            New-Equals `
                                                                "@length(body('Inspect_Create_ERP_Intake_Event_Field_Errors'))" `
                                                                0
                                                        )
                                                    )
                                                ),
                                                (
                                                    New-And @(
                                                        (
                                                            New-Equals `
                                                                "@length(body('Inspect_Create_ERP_Intake_Event_Field_Errors'))" `
                                                                1
                                                        ),
                                                        (
                                                            New-Equals `
                                                                "@toLower(string(coalesce(first(body('Inspect_Create_ERP_Intake_Event_Field_Errors'))?['FieldName'],'')))" `
                                                                "title"
                                                        )
                                                    )
                                                )
                                            )

                                        actions = [ordered]@{
                                            "Set_Use_Refetched_Event_State_Machine" =
                                                New-SetVariable `
                                                    "Use Refetched Event State Machine" `
                                                    $true

                                            "Validated_Claim_Collision_Routed" =
                                                New-Compose `
                                                    "VALIDATED_CLAIM_COLLISION_ROUTE_TO_SHARED_STATE_MACHINE" `
                                                    "Set_Use_Refetched_Event_State_Machine"
                                        }

                                        else = [ordered]@{
                                            actions = [ordered]@{
                                                "Claim_Collision_Rejected_Diagnostics" =
                                                    New-Compose `
                                                        ([ordered]@{
                                                            reason =
                                                                "CLAIM_ATTEMPT_FAILED_FOR_NON_COLLISION_REASON"

                                                            claimScopeStatus =
                                                                "@actions('Attempt_Create_ERP_Intake_Event_Claim')?['status']"

                                                            requestActionStatus =
                                                                "@actions('Send_Create_ERP_Intake_Event_Request')?['status']"

                                                            requestStatusCode =
                                                                "@outputs('Send_Create_ERP_Intake_Event_Request')?['statusCode']"

                                                            fieldErrors =
                                                                "@body('Inspect_Create_ERP_Intake_Event_Field_Errors')"

                                                            sourceRecordKey =
                                                                "@outputs('Source_Record_Key')"

                                                            sourceEventKey =
                                                                "@outputs('Source_Event_Key')"
                                                        })

                                                "Fail_NonCollision_Claim_Error" =
                                                    New-Compose `
                                                        "@int('INTAKE_EVENT_CLAIM_NONCOLLISION_FAILURE')" `
                                                        "Claim_Collision_Rejected_Diagnostics"
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }

                    else = [ordered]@{
                        actions = [ordered]@{
                            "Claim_Row_Invalid_Diagnostics" =
                                New-Compose `
                                    ([ordered]@{
                                        reason =
                                            "POST_CLAIM_ROW_EXISTS_BUT_IDENTITY_DOES_NOT_MATCH_CURRENT_EVENT"

                                        sourceRecordKey =
                                            "@outputs('Source_Record_Key')"

                                        sourceEventKey =
                                            "@outputs('Source_Event_Key')"

                                        returnedTitle =
                                            "@coalesce(first(body('Find_ERP_Intake_Event_After_Claim')?['value'])?['Title'],'')"

                                        returnedSourceRecordKey =
                                            "@coalesce(first(body('Find_ERP_Intake_Event_After_Claim')?['value'])?['SourceRecordKey'],'')"

                                        fieldErrors =
                                            "@body('Inspect_Create_ERP_Intake_Event_Field_Errors')"
                                    })

                            "Fail_Invalid_Claim_Row" =
                                New-Compose `
                                    "@int('INTAKE_EVENT_CLAIM_ROW_INVALID')" `
                                    "Claim_Row_Invalid_Diagnostics"
                        }
                    }
                }
            }

            else = [ordered]@{
                actions = [ordered]@{
                    "Claim_Failure_Diagnostics" =
                        New-Compose `
                            ([ordered]@{
                                reason =
                                    "INTAKE_EVENT_CREATE_OR_COLLISION_CLAIM_FAILED_WITH_NO_EVENT_ROW"

                                claimScopeStatus =
                                    "@actions('Attempt_Create_ERP_Intake_Event_Claim')?['status']"

                                requestActionStatus =
                                    "@actions('Send_Create_ERP_Intake_Event_Request')?['status']"

                                requestStatusCode =
                                    "@outputs('Send_Create_ERP_Intake_Event_Request')?['statusCode']"

                                fieldErrors =
                                    "@body('Inspect_Create_ERP_Intake_Event_Field_Errors')"

                                sourceRecordKey =
                                    "@outputs('Source_Record_Key')"

                                sourceEventKey =
                                    "@outputs('Source_Event_Key')"
                            })

                    "Fail_Intake_Event_Claim" =
                        New-Compose `
                            "@int('INTAKE_EVENT_CLAIM_FAILED')" `
                            "Claim_Failure_Diagnostics"
                }
            }
        }

        # Keep the full existing-event handler OUTSIDE the nested collision
        # validation conditions. This preserves the exact same state machine.
        # The generated max-depth/path audit below is the authoritative
        # control-nesting check.
        "Process_Refetched_Existing_Event_After_Claim" = [ordered]@{
            runAfter =
                New-RunAfter "Resolve_ERP_Intake_Event_Claim"

            type =
                "If"

            expression =
                New-Equals `
                    "@variables('Use Refetched Event State Machine')" `
                    $true

            actions =
                $collisionExistingEventActions

            else = [ordered]@{
                actions = [ordered]@{
                    "Refetched_Event_State_Machine_Not_Required" =
                        New-Compose "NEW_EVENT_CLAIM_CONFIRMED_NO_COLLISION_STATE_PROCESSING"
                }
            }
        }
    }

    else = [ordered]@{
        actions =
            (New-ExistingIntakeEventHandling `
                "Find_ERP_Intake_Event")
    }
}

$try["Persistent_Replay_Gate"] = [ordered]@{
    runAfter = New-RunAfter "Identity_Validation_Gate"
    type     = "If"

    expression =
        New-Equals `
            "@variables('Continue Processing')" `
            $true

    actions = $replayActions

    else = [ordered]@{
        actions = [ordered]@{
            "Replay_Check_Skipped_For_Noise_Or_Invalid_Identity" =
                New-Compose "@if(equals(variables('Intake Status'),'IGNORED_SOURCE_NOISE'),'SOURCE_NOISE_NOT_LOGGED','INVALID_IDENTITY_NOT_LOGGED')"
        }
    }
}

$try["Replay_Protection_State"] =
    New-Compose `
        ([ordered]@{
            sourceRecordKey = "@outputs('Source_Record_Key')"
            sourceEventKey = "@outputs('Source_Event_Key')"
            ingestionMode = "@variables('Ingestion Mode')"
            stableKeysGenerated = "@and(not(empty(outputs('Source_Record_Key'))),not(empty(outputs('Source_Event_Key'))))"
            eventDiscriminatorValid = "@not(empty(outputs('Source_Modified')))"
            persistentReplayStoreAvailable = $true
            duplicateCheckAvailable = $true
            replayDetected = "@variables('Replay Detected')"
            replayEnforcement = "ENABLED"
            retryCount = "@variables('Intake Retry Count')"
            intakeLogId = "@variables('ERP Intake Log ID')"
            productionWriteAllowed = $false
            safetyRule = "EXACT_COMPLETED_REPLAY_STOPS; ACTIVE_PROCESSING_STOPS; ONLY_STALE_PROCESSING_OR_RETRYABLE_ERROR_MAY_RETRY; RETRIES_ARE_BOUNDED; COLLISION_REFETCH_IS_ENABLED"

            maxRetries = $maxIntakeRetries

            processingStaleMinutes = $processingStaleMinutes
        }) `
        "Persistent_Replay_Gate"

# ============================================================
# ELIGIBLE SOURCE TREE
# ============================================================

$process = [ordered]@{}

# ============================================================
# 04 — PROJECT CONTEXT
# ============================================================

# PRESERVED REV D FIX:
# 1. If path contains "600000 Projects/" use the next segment.
# 2. Otherwise support a library-relative path beginning with "/".
# 3. Otherwise use the first path segment.
#
# This preserves project context when SharePoint returns paths such as:
#   600000 Projects/625003 - .../Procurement/...
#   /625003 - .../Procurement/...
#   625003 - .../Procurement/...

$process["Project_Folder_Candidate"] =
    New-Compose `
        "@if(contains(outputs('Source_Path_Lower'),'600000 projects/'),first(split(last(split(outputs('Source_Path_Lower'),'600000 projects/')),'/')),if(startsWith(outputs('Source_Path_Lower'),'/'),if(greater(length(split(outputs('Source_Path_Lower'),'/')),1),first(skip(split(outputs('Source_Path_Lower'),'/'),1)),''),first(split(outputs('Source_Path_Lower'),'/'))))"

# Preserve the original folder casing/spelling for manager-facing links.

$process["Project_Folder_Source_Name"] =
    New-Compose `
        "@if(contains(outputs('Source_Path'),'600000 Projects/'),first(split(last(split(outputs('Source_Path'),'600000 Projects/')),'/')),if(startsWith(outputs('Source_Path'),'/'),if(greater(length(split(outputs('Source_Path'),'/')),1),first(skip(split(outputs('Source_Path'),'/'),1)),''),first(split(outputs('Source_Path'),'/'))))" `
        "Project_Folder_Candidate"

$process["Source_Project_URL"] =
    New-Compose `
        "@if(empty(outputs('Project_Folder_Source_Name')),'',concat('https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects/600000%20Projects/',uriComponent(outputs('Project_Folder_Source_Name'))))" `
        "Project_Folder_Source_Name"

# Manager-facing project label used only when an ERP Project row does not
# already exist. Existing project names are never overwritten by v1.0.7A.

$process["Project_Display_Name_Candidate"] =
    New-Compose `
        "@if(empty(outputs('Project_Folder_Source_Name')),'',if(contains(outputs('Project_Folder_Source_Name'),' - '),trim(last(split(outputs('Project_Folder_Source_Name'),' - '))),outputs('Project_Folder_Source_Name')))" `
        "Source_Project_URL"

$process["Project_Number_From_Folder"] =
    New-Compose `
        "@if(greaterOrEquals(length(outputs('Project_Folder_Candidate')),6),substring(outputs('Project_Folder_Candidate'),0,6),'')" `
        "Project_Display_Name_Candidate"

$process["Project_Number_From_File"] =
    New-Compose `
        "@if(greaterOrEquals(length(outputs('Source_File_Name_Lower')),6),substring(outputs('Source_File_Name_Lower'),0,6),'')" `
        "Project_Number_From_Folder"

# PRESERVED REV D FIX:
# Project folder is authoritative.
# Filename is fallback only.

$process["Derived_Project_Number"] =
    New-Compose `
        "@if(and(equals(length(outputs('Project_Number_From_Folder')),6),isInt(outputs('Project_Number_From_Folder'))),outputs('Project_Number_From_Folder'),if(and(equals(length(outputs('Project_Number_From_File')),6),isInt(outputs('Project_Number_From_File'))),outputs('Project_Number_From_File'),''))" `
        "Project_Number_From_File"

$process["Set_Project_Number"] =
    New-SetVariable `
        "Project Number Candidate" `
        "@outputs('Derived_Project_Number')" `
        "Derived_Project_Number"

$process["Procurement_State"] =
    New-Compose `
        "@if(contains(outputs('Source_Path_Lower'),'/procurement/open/'),'OPEN',if(contains(outputs('Source_Path_Lower'),'/procurement/closed/'),'CLOSED',if(contains(outputs('Source_Path_Lower'),'/procurement/'),'PROCUREMENT_OTHER','NOT_PROCUREMENT')))" `
        "Set_Project_Number"

$process["Transaction_Folder_Candidate"] =
    New-Compose `
        "@if(contains(outputs('Source_Path_Lower'),'/procurement/open/'),first(split(last(split(outputs('Source_Path_Lower'),'/procurement/open/')),'/')),if(contains(outputs('Source_Path_Lower'),'/procurement/closed/'),first(split(last(split(outputs('Source_Path_Lower'),'/procurement/closed/')),'/')),if(contains(outputs('Source_Path_Lower'),'/procurement/'),first(split(last(split(outputs('Source_Path_Lower'),'/procurement/')),'/')),'')))" `
        "Procurement_State"

$process["Transaction_PO_Candidate"] =
    New-Compose `
        "@if(or(startsWith(outputs('Transaction_Folder_Candidate'),'po '),startsWith(outputs('Transaction_Folder_Candidate'),'po4')),first(split(outputs('Transaction_Folder_Candidate'),' ')),'')" `
        "Transaction_Folder_Candidate"

$process["Transaction_PR_Context_Present"] =
    New-Compose `
        "@or(startsWith(outputs('Transaction_Folder_Candidate'),'pr '),contains(outputs('Transaction_Folder_Candidate'),' pr '),contains(outputs('Transaction_Folder_Candidate'),'- pr '),contains(outputs('Transaction_Folder_Candidate'),'-pr '))" `
        "Transaction_PO_Candidate"

$process["Transaction_PR_Candidate"] =
    New-Compose `
        "@if(outputs('Transaction_PR_Context_Present'),if(contains(outputs('Transaction_Folder_Candidate'),'pr '),trim(first(split(last(split(outputs('Transaction_Folder_Candidate'),'pr ')),' - '))),outputs('Transaction_Folder_Candidate')),'')" `
        "Transaction_PR_Context_Present"

# Derive a requisition identifier conservatively. v1.0.7A creates/updates an
# ERP Requisition index row only when the candidate looks like
# <project-number>-<suffix>. Ambiguous multi-PR transaction folders such as
# "625003-16 & 17" are not allowed to create a requisition record.

$process["Requisition_Number_Raw_From_File"] =
    New-Compose `
        "@if(contains(outputs('Source_File_Name_Lower'),'pr '),trim(first(split(first(split(last(split(outputs('Source_File_Name_Lower'),'pr ')),'.')),' '))),'')" `
        "Transaction_PR_Candidate"

$process["Requisition_Number_Unverified"] =
    New-Compose `
        "@if(and(startsWith(outputs('Requisition_Number_Raw_From_File'),variables('Project Number Candidate')),contains(outputs('Requisition_Number_Raw_From_File'),'-'),not(contains(outputs('Requisition_Number_Raw_From_File'),'&'))),concat('PR ',outputs('Requisition_Number_Raw_From_File')),if(and(not(empty(outputs('Requisition_Number_Raw_From_File'))),isInt(outputs('Requisition_Number_Raw_From_File'))),concat('PR ',variables('Project Number Candidate'),'-',outputs('Requisition_Number_Raw_From_File')),if(and(startsWith(outputs('Transaction_PR_Candidate'),variables('Project Number Candidate')),contains(outputs('Transaction_PR_Candidate'),'-'),not(contains(outputs('Transaction_PR_Candidate'),'&'))),concat('PR ',outputs('Transaction_PR_Candidate')),'')))" `
        "Requisition_Number_Raw_From_File"

$process["Requisition_Number_Candidate"] =
    New-Compose (
        "@if(and(not(empty(variables('Project Number Candidate')))," +
        "startsWith(outputs('Requisition_Number_Unverified'),concat('PR ',variables('Project Number Candidate'),'-'))," +
        "equals(length(split(outputs('Requisition_Number_Unverified'),'-')),2)," +
        "isInt(last(split(outputs('Requisition_Number_Unverified'),'-')))," +
        "not(contains(outputs('Source_File_Name_Lower'),concat(outputs('Requisition_Number_Raw_From_File'),' &')))," +
        "not(contains(outputs('Source_File_Name_Lower'),concat(outputs('Requisition_Number_Raw_From_File'),' and '))))," +
        "outputs('Requisition_Number_Unverified'),'')"
    ) "Requisition_Number_Unverified"

$process["Transaction_Metadata"] =
    New-Compose `
        ([ordered]@{
            projectNumber =
                "@variables('Project Number Candidate')"

            projectFolder =
                "@outputs('Project_Folder_Candidate')"

            projectFolderSourceName =
                "@outputs('Project_Folder_Source_Name')"

            sourceProjectUrl =
                "@if(equals(variables('Continue Processing'),true),coalesce(outputs('Source_Project_URL'),''),'')"

            sourceItemId =
                "@outputs('Source_Item_ID')"

            sourceDocumentUrl =
                "@outputs('Source_Link')"

            procurementState =
                "@outputs('Procurement_State')"

            transactionFolder =
                "@outputs('Transaction_Folder_Candidate')"

            poCandidate =
                "@outputs('Transaction_PO_Candidate')"

            prContextPresent =
                "@outputs('Transaction_PR_Context_Present')"

            prCandidate =
                "@outputs('Transaction_PR_Candidate')"

            requisitionNumberCandidate =
                "@outputs('Requisition_Number_Candidate')"

            sourceVersion =
                "@outputs('Source_Version')"
        }) `
        "Requisition_Number_Candidate"

# ============================================================
# FILE TYPE
# ============================================================

$fileTypeExpression =
"@if(or(equals(outputs('File_Extension'),'xlsx'),equals(outputs('File_Extension'),'xlsm'),equals(outputs('File_Extension'),'xls')),'EXCEL',if(equals(outputs('File_Extension'),'pdf'),'PDF',if(or(equals(outputs('File_Extension'),'docx'),equals(outputs('File_Extension'),'doc')),'WORD',if(or(equals(outputs('File_Extension'),'pptx'),equals(outputs('File_Extension'),'ppt')),'POWERPOINT',if(or(equals(outputs('File_Extension'),'csv'),equals(outputs('File_Extension'),'txt'),equals(outputs('File_Extension'),'xml'),equals(outputs('File_Extension'),'json')),'DATA',if(or(equals(outputs('File_Extension'),'jpg'),equals(outputs('File_Extension'),'jpeg'),equals(outputs('File_Extension'),'png'),equals(outputs('File_Extension'),'tif'),equals(outputs('File_Extension'),'tiff')),'IMAGE',if(or(equals(outputs('File_Extension'),'zip'),equals(outputs('File_Extension'),'rar'),equals(outputs('File_Extension'),'7z')),'ARCHIVE','OTHER')))))))"

$process["File_Type"] =
    New-Compose `
        $fileTypeExpression `
        "Transaction_Metadata"

# ============================================================
# FUNCTIONAL AREA
# ============================================================

$functionalAreaExpression =
"@if(contains(outputs('Source_Path_Lower'),'/procurement/'),'PROCUREMENT',if(or(contains(outputs('Source_Path_Lower'),'/commercial/'),contains(outputs('Source_Path_Lower'),'/bids/'),contains(outputs('Source_Path_Lower'),'/bid/')),'COMMERCIAL',if(or(contains(outputs('Source_Path_Lower'),'/documentation/'),contains(outputs('Source_Path_Lower'),'/transmittals/'),contains(outputs('Source_Path_Lower'),'/transmittal/')),'DOCUMENT_CONTROL',if(or(contains(outputs('Source_Path_Lower'),'/engineering/'),contains(outputs('Source_Path_Lower'),'/design/')),'ENGINEERING',if(contains(outputs('Source_Path_Lower'),'/implementation/'),'IMPLEMENTATION',if(or(contains(outputs('Source_Path_Lower'),'/project management/'),contains(outputs('Source_Path_Lower'),'/project controls/')),'PROJECT_MANAGEMENT',if(contains(outputs('Source_Path_Lower'),'/photos/'),'PHOTOS','PROJECT_GENERAL')))))))"

$process["Functional_Area_Derived"] =
    New-Compose `
        $functionalAreaExpression `
        "File_Type"

$process["Set_Functional_Area"] =
    New-SetVariable `
        "Functional Area" `
        "@outputs('Functional_Area_Derived')" `
        "Functional_Area_Derived"

# ============================================================
# 05 — CLASSIFICATION RULE LIBRARY
# ============================================================

$R = [ordered]@{}

$R.PO =
    New-PatternRule `
        "Purchase_Order" `
        "PURCHASE_ORDER" `
        "Matched purchase-order naming pattern" `
        -FileContains @(
            "purchase order",
            "po request",
            " - po - ",
            "-po-"
        ) `
        -FileStarts @(
            "po4",
            "po "
        )

$R.PR =
    New-PatternRule `
        "Purchase_Requisition" `
        "PURCHASE_REQUISITION" `
        "Matched purchase-requisition naming pattern" `
        -FileContains @(
            "purchase requisition",
            "prq",
            "pr form",
            " - pr - ",
            "-pr-",
            " pr for ",
            "new pr form"
        ) `
        -FileStarts @(
            "pr ",
            "prq ",
            "copy of pr "
        )

$R.RFQ =
    New-PatternRule `
        "RFQ" `
        "RFQ" `
        "Matched request-for-quotation filename" `
        -FileContains @("request for quotation", "request for quote") `
        -Tokens @("rfq")

$R.Quote =
    New-PatternRule `
        "Quote_RFQ" `
        "QUOTATION" `
        "Matched supplier quotation filename" `
        -FileContains @(
            "quotation",
            "quote",
            "nessco_qt-",
            "nessco_qt_",
            " qt0",
            " qt2"
        ) `
        -FileStarts @(
            "qt0",
            "qt2",
            "q-"
        )

$R.BOM =
    New-PatternRule `
        "BOM_MTO" `
        "BOM_MTO" `
        "Matched BOM/MTO/material-take-off context" `
        -FileContains @(
            "bill of material",
            "material take off",
            "material take-off"
        ) `
        -Tokens @(
            "bom",
            "mto"
        ) `
        -PathContains @(
            "/boms/"
        )

$R.TBE =
    New-PatternRule `
        "TBE" `
        "TBE" `
        "Matched technical bid evaluation" `
        -FileContains @(
            "technical bid evaluation"
        ) `
        -Tokens @(
            "tbe"
        )

$R.Transmittal =
    New-PatternRule `
        "Transmittal" `
        "TRANSMITTAL" `
        "Matched transmittal cover-sheet filename" `
        -FileContains @(
            "transmittal"
        ) `
        -Tokens @("trn")

$R.TransmittalSupport =
    New-PatternRule `
        "Transmittal_Support" `
        "TRANSMITTAL_SUPPORT" `
        "File in a transmittal package; exact document type requires review" `
        -PathContains @(
            "/transmittals/",
            "/transmittal/",
            "/_transmittals/"
        )

$R.ReviewComments =
    New-PatternRule `
        "Review_Comments" `
        "REVIEW_COMMENTS" `
        "Matched document review comments or comments-response sheet" `
        -FileContains @("reviewcomments", "review comments", "comments response", "comment response") `
        -Tokens @("crs")

$R.Register =
    New-PatternRule `
        "Document_Register" `
        "DOCUMENT_REGISTER" `
        "Matched supplier document register" `
        -FileContains @("supplier document register") `
        -Tokens @("sdr", "smdr") `
        -PathContains @("/_supplier document register (sdr)/")

$R.Clarification =
    New-PatternRule `
        "Clarification_RFI_TQ" `
        "CLARIFICATION_RFI_TQ" `
        "Matched clarification/RFI/TQ/exception record" `
        -FileContains @(
            "clarification",
            "exceptions",
            "pre&post bid",
            "prepost bid"
        ) `
        -Tokens @(
            "rfi",
            "tq"
        )

$R.Bid =
    New-PatternRule `
        "Bid_Proposal" `
        "BID_PROPOSAL" `
        "Matched bid/proposal/commercial submission" `
        -FileContains @(
            "commercial bid form",
            "proposal approval",
            "proposal",
            "tender",
            " bid "
        )

$R.Comparison =
    New-PatternRule `
        "Comparison_Evaluation" `
        "COMPARISON_EVALUATION" `
        "Matched comparison/evaluation record" `
        -FileContains @(
            "comparison",
            "comparrison",
            "evaluation"
        )

$R.ProcurementStatus =
    New-PatternRule `
        "Procurement_Status" `
        "PROCUREMENT_STATUS_PROGRESS" `
        "Matched procurement-status/vendor-progress record" `
        -FileContains @(
            "procurement status",
            "vendor progress",
            "expediting"
        )

$R.WorkOrder =
    New-PatternRule `
        "Work_Order" `
        "WORK_ORDER" `
        "Matched work-order naming pattern" `
        -FileContains @(
            "work order"
        ) `
        -Tokens @(
            "wo"
        )

$R.ServiceReport =
    New-PatternRule `
        "Service_Report" `
        "SERVICE_REPORT" `
        "Matched service-report record" `
        -FileContains @(
            "service report",
            "field service report"
        ) `
        -Tokens @(
            "fsr"
        )

$R.ServiceRequest =
    New-PatternRule `
        "Service_Request_Callout" `
        "SERVICE_REQUEST_CALLOUT" `
        "Matched service request/callout/site-support record" `
        -FileContains @(
            "service request",
            "callout",
            "call out",
            "site support",
            "onsite support"
        )

$R.Test =
    New-PatternRule `
        "FAT_SAT_Test" `
        "TEST_FAT_SAT" `
        "Matched FAT/SAT/test record using bounded tokens" `
        -FileContains @(
            "factory acceptance test",
            "site acceptance test",
            "test procedure",
            "test protocol"
        ) `
        -Tokens @(
            "fat",
            "sat"
        ) `
        -PathContains @(
            "/fat procedures/"
        )

$R.Datasheet =
    New-PatternRule `
        "Datasheet" `
        "DATASHEET" `
        "Matched equipment datasheet" `
        -FileContains @(
            "datasheet",
            "data sheet"
        ) `
        -PathContains @(
            "/equipment datasheets/"
        )

$R.Manual =
    New-PatternRule `
        "Manual_IOM" `
        "MANUAL_IOM" `
        "Matched manual/IOM record" `
        -FileContains @(
            "manual"
        ) `
        -Tokens @(
            "iom"
        ) `
        -PathContains @(
            "/ioms/"
        )

$R.Submittal =
    New-PatternRule `
        "SDRL_SDDR_Submittal" `
        "SDRL_SDDR_SUBMITTAL" `
        "Matched SDRL/SDDR/submittal record" `
        -FileContains @(
            "submittal"
        ) `
        -Tokens @(
            "sdrl",
            "sddr"
        )

$R.Drawing =
    New-PatternRule `
        "Drawing" `
        "DRAWING" `
        "Matched drawing/layout record" `
        -FileContains @(
            "drawing",
            "layout"
        ) `
        -Tokens @(
            "dwg"
        )

$R.Workpack =
    New-PatternRule `
        "Workpack" `
        "WORKPACK" `
        "Matched workpack filename (not proof of an issued work order)" `
        -FileContains @("workpack", "work pack")

$R.Change =
    New-PatternRule `
        "Change_Order" `
        "CHANGE_ORDER" `
        "Matched change/variation record" `
        -FileContains @(
            "change order",
            "change request",
            "variation"
        )

$R.Shipping =
    New-PatternRule `
        "Shipping" `
        "SHIPPING" `
        "Matched shipping or dispatch evidence (not proof of receipt)" `
        -FileContains @(
            "packing list",
            "bill of lading",
            "waybill",
            "shipment",
            "shipping"
        )

$R.Receiving =
    New-PatternRule `
        "Receiving" `
        "RECEIVING" `
        "Matched goods-received or delivery evidence; quantities require extraction" `
        -FileContains @("goods received", "goods receipt", "packing slip", "delivery note", "proof of delivery") `
        -Tokens @("grn")

$R.Expense =
    New-PatternRule `
        "Expense_Support" `
        "EXPENSE_SUPPORT" `
        "Matched expense or receipt evidence; no amount or paid status inferred" `
        -FileContains @("expense report", "combined receipts", "hotel charges") `
        -Extra @(
            (New-And @(
                (New-Contains "Source_Path_Lower" "/commercial/invoicing/"),
                (New-Or @(
                    (New-Contains "Source_Path_Lower" " expenses"),
                    (New-Contains "Source_File_Name_Lower" "receipt")
                ))
            ))
        )

$R.Credit =
    New-PatternRule `
        "Credit_Note" `
        "CREDIT_NOTE" `
        "Matched credit note or credit request; approval and amount not inferred" `
        -FileContains @("credit note", "credit request")

$R.Contract =
    New-PatternRule `
        "Contract" `
        "CONTRACT" `
        "Matched commercial contract folder or contract filename" `
        -FileContains @("contract", "mutual nda") `
        -PathContains @("/commercial/contract/")

$R.AFE =
    New-PatternRule `
        "AFE" `
        "AFE" `
        "Matched authorization-for-expenditure context; approval and spend not inferred" `
        -Tokens @("afe")

$R.Invoice =
    New-PatternRule `
        "Invoice" `
        "INVOICE" `
        "Matched invoice record" `
        -FileContains @(
            "invoice"
        )

$R.Schedule =
    New-PatternRule `
        "Schedule_Manpower" `
        "SCHEDULE_MANPOWER" `
        "Matched schedule/manpower record" `
        -FileContains @(
            "schedule",
            "manpower"
        )

$R.Certificate =
    New-PatternRule `
        "Certificate_Compliance" `
        "CERTIFICATE_COMPLIANCE" `
        "Matched certificate/compliance record" `
        -FileContains @(
            "certificate",
            "certification",
            "compliance"
        )

$R.Photo =
    New-PatternRule `
        "Project_Photo" `
        "PHOTO_IMAGE" `
        "Image located in project Photos context" `
        -Extra @(
            (
                New-And @(
                    (
                        New-Equals `
                            "@outputs('File_Type')" `
                            "IMAGE"
                    ),
                    (
                        New-Contains `
                            "Source_Path_Lower" `
                            "/photos/"
                    )
                )
            )
        )

# ============================================================
# 05 — ACTION-OPTIMIZED GLOBAL DOCUMENT CLASSIFIER
#
# Functional Area remains derived and persisted as context.
# Each verified document-family rule executes exactly ONCE.
# This replaces the duplicated per-area trees + fallback tree.
# ============================================================

$globalClassificationRules = @(
    $R.PO,
    $R.PR,
    $R.RFQ,
    $R.Quote,
    $R.BOM,
    $R.TBE,
    $R.ReviewComments,
    $R.Register,
    $R.Transmittal,
    $R.Clarification,
    $R.Bid,
    $R.Comparison,
    $R.ProcurementStatus,
    $R.WorkOrder,
    $R.ServiceReport,
    $R.ServiceRequest,
    $R.Test,
    $R.Datasheet,
    $R.Manual,
    $R.Submittal,
    $R.Drawing,
    $R.Workpack,
    $R.Change,
    $R.Receiving,
    $R.Shipping,
    $R.Expense,
    $R.Credit,
    $R.Invoice,
    $R.Contract,
    $R.AFE,
    $R.Schedule,
    $R.Certificate,
    $R.Photo,
    $R.TransmittalSupport
)

$process["Global_Document_Classifier"] = [ordered]@{
    runAfter =
        New-RunAfter "Set_Functional_Area"

    type =
        "Scope"

    actions =
        New-ClassifierSequence `
            $globalClassificationRules `
            "GLOBAL"
}

$process["Classification_Result"] =
    New-Compose `
        ([ordered]@{
            functionalArea =
                "@variables('Functional Area')"

            documentFamily =
                "@variables('Document Family')"

            reason =
                "@variables('Classification Reason')"

            classifierMode =
                "GLOBAL_BULK_ORDERED_RULE_LIBRARY"

            ruleExecutionPolicy =
                "EVALUATE_CANDIDATES_ONCE_FIRST_MATCH_WINS"
        }) `
        "Global_Document_Classifier"

# ============================================================
# MAINTENANCE ROUTING CONTRACT
#
# Generic maintenance routing is REAL and independent of all
# family-specific production processors.
# ============================================================

$process["Maintenance_Routing_Decision"] =
    New-Compose `
        ([ordered]@{
            maintenanceProcessorName =
                "GENERIC_ERP_MAINTENANCE_INDEXER"

            maintenanceProcessorAvailable =
                $true

            maintenanceWriteAllowed =
                $true

            maintenanceTarget =
                "Houston Operations ERP"

            productionProcessorRequired =
                $false

            policy =
                "MAINTENANCE_INDEXING_IS_INDEPENDENT_OF_FAMILY_SPECIFIC_PRODUCTION_PROCESSORS"
        }) `
        "Global_Document_Classifier"

# ============================================================
# FILE HANDLING HINT
# ============================================================

$extractionStrategy =
"@if(equals(outputs('File_Type'),'EXCEL'),'STRUCTURED_WORKBOOK',if(equals(outputs('File_Type'),'PDF'),'PDF_DOCUMENT',if(or(equals(outputs('File_Type'),'WORD'),equals(outputs('File_Type'),'POWERPOINT')),'OFFICE_DOCUMENT',if(equals(outputs('File_Type'),'DATA'),'STRUCTURED_DATA',if(equals(outputs('File_Type'),'IMAGE'),'IMAGE_RECORD',if(equals(outputs('File_Type'),'ARCHIVE'),'ARCHIVE_REVIEW','UNKNOWN_FILE_TYPE'))))))"

$process["File_Handling_Strategy"] =
    New-Compose `
        $extractionStrategy `
        "Maintenance_Routing_Decision"

# ============================================================
# 06 — MAINTENANCE VALIDATE / NORMALIZE
# ============================================================

$process["Relationship_Context"] =
    New-Compose `
        ([ordered]@{
            projectNumber =
                "@variables('Project Number Candidate')"

            projectFolder =
                "@outputs('Project_Folder_Candidate')"

            procurementState =
                "@outputs('Procurement_State')"

            transactionFolder =
                "@outputs('Transaction_Folder_Candidate')"

            transactionPOCandidate =
                "@outputs('Transaction_PO_Candidate')"

            transactionPRCandidate =
                "@outputs('Transaction_PR_Candidate')"

            sourceVersion =
                "@outputs('Source_Version')"

            relationshipsFullyValidated =
                $false

            relationshipValidationReason =
                "Requires real family-specific processor"
        }) `
        "File_Handling_Strategy"

# Positive comparisons only.
# No legacy/risky { not: ... } condition object.

# v1.0.7A maintenance validation is intentionally permissive:
# unknown/unmapped families and uncommon file extensions are still
# valuable maintenance records and must reach Needs Mapping/Review.
# Production processing remains separately locked.
$commonValidationExpression =
    New-And @(
        (
            New-Equals `
                "@empty(outputs('Source_Item_ID'))" `
                $false
        ),
        (
            New-Equals `
                "@empty(outputs('Source_Record_Key'))" `
                $false
        ),
        (
            New-Equals `
                "@empty(outputs('Source_Event_Key'))" `
                $false
        ),
        (
            New-Equals `
                "@empty(variables('Project Number Candidate'))" `
                $false
        )
    )

$process["Common_Validation_Gate"] = [ordered]@{
    runAfter   = New-RunAfter "Relationship_Context"
    type       = "If"
    expression = $commonValidationExpression

    actions = [ordered]@{
        "Set_Validation_Passed" =
            New-SetVariable `
                "Validation Status" `
                "COMMON_VALIDATION_PASSED"
    }

    else = [ordered]@{
        actions = [ordered]@{
            "Set_Validation_Review" =
                New-SetVariable `
                    "Validation Status" `
                    "NEEDS_REVIEW"

            "Set_Status_Needs_Review" =
                New-SetVariable `
                    "Intake Status" `
                    "NEEDS_REVIEW" `
                    "Set_Validation_Review"
        }
    }
}

$process["Validation_Record"] =
    New-Compose `
        ([ordered]@{
            commonValidation =
                "@variables('Validation Status')"

            sourceIdentityPresent =
                "@not(empty(outputs('Source_Item_ID')))"

            stableRecordKeyPresent =
                "@not(empty(outputs('Source_Record_Key')))"

            sourceUniqueGuidPresent =
                "@not(empty(outputs('Source_Unique_ID')))"

            sourceEventIdentityPresent =
                "@not(empty(outputs('Source_Event_Key')))"

            projectNumberPresent =
                "@not(empty(variables('Project Number Candidate')))"

            revisionContextPresent =
                "@not(empty(outputs('Source_Version')))"

            documentClassified =
                "@not(equals(variables('Document Family'),'OTHER'))"

            fileTypeSupported =
                "@not(equals(outputs('File_Type'),'OTHER'))"

            familySpecificRequiredFieldsValidated =
                $false

            familySpecificValidationReason =
                "Processor not implemented"

            processorAvailable =
                $false

            productionWriteAllowed =
                $false
        }) `
        "Common_Validation_Gate"

# ============================================================
# 07 — HOUSTON OPERATIONS ERP MAINTENANCE / INDEX WRITE
#
# v1.0.7A first persistent-write increment.
#
# IMPORTANT:
# - These are MAINTENANCE / INDEX writes only.
# - Houston Operations production ERP is still write-locked.
# - Every create is guarded by Find Existing.
# - Requisition skeleton rows are created only for a conservative,
#   unambiguous PR number candidate.
# - Material Demand processing is NOT part of Flow 1; v1.0.7A never reads/writes demand lines.
#   material demand lines because no family-specific item parser exists yet.
# ============================================================

$maintenanceActions = [ordered]@{}

$maintenanceActions["Find_ERP_Project"] =
    New-SPGetItems `
        $erpProjectsListId `
        "ProjectNumber eq '@{variables('Project Number Candidate')}'" `
        1

$projectFindAfterCreate =
    New-SPGetItems `
        $erpProjectsListId `
        "ProjectNumber eq '@{variables('Project Number Candidate')}'" `
        1

$projectFindAfterCreate["runAfter"] =
    New-RunAfter `
        "Create_ERP_Project_Index" `
        @("Succeeded","Failed","TimedOut")

$maintenanceActions["Project_Maintenance_Upsert"] = [ordered]@{
    runAfter = New-RunAfter "Find_ERP_Project"
    type     = "If"

    expression =
        New-Equals `
            "@length(body('Find_ERP_Project')?['value'])" `
            0

    actions = [ordered]@{
        "Create_ERP_Project_Index" =
            New-SPCreateItem `
                $erpProjectsListId `
                $(
                    $projectCreateFields = [ordered]@{
                        "Title" =
                            "@outputs('Project_Display_Name_Candidate')"

                        "ProjectNumber" =
                            "@variables('Project Number Candidate')"

                        "SourceSystem" =
                            "Systems Integration Projects"

                        "LastSourceSync" =
                            "@utcNow()"
                    }

                    $projectCreateFields[
                        $erpProjectsSourceProjectUrlField
                    ] =
                        "@outputs('Source_Project_URL')"

                    $projectCreateFields
                )

        # Cross-flow race recovery:
        # refetch even when Create failed/timed out because another flow may
        # have won the ProjectNumber unique-key claim.
        "Find_ERP_Project_After_Create" =
            $projectFindAfterCreate

        "Validate_ERP_Project_After_Create" = [ordered]@{
            runAfter = New-RunAfter "Find_ERP_Project_After_Create"
            type     = "If"

            expression =
                New-And @(
                    (
                        New-Equals `
                            "@greater(length(body('Find_ERP_Project_After_Create')?['value']),0)" `
                            $true
                    ),
                    (
                        New-Equals `
                            "@coalesce(first(body('Find_ERP_Project_After_Create')?['value'])?['ProjectNumber'],'')" `
                            "@variables('Project Number Candidate')"
                    )
                )

            actions = [ordered]@{
                "Update_ERP_Project_After_Create_Claim" =
                    New-SPUpdateItem `
                        $erpProjectsListId `
                        "@first(body('Find_ERP_Project_After_Create')?['value'])?['ID']" `
                        $(
                            $projectClaimUpdateFields = [ordered]@{
                                "Title" =
                                    "@coalesce(first(body('Find_ERP_Project_After_Create')?['value'])?['Title'],outputs('Project_Display_Name_Candidate'))"

                                "ProjectNumber" =
                                    "@variables('Project Number Candidate')"

                                "SourceSystem" =
                                    "Systems Integration Projects"

                                "LastSourceSync" =
                                    "@utcNow()"
                            }

                            $projectClaimUpdateFields[
                                $erpProjectsSourceProjectUrlField
                            ] =
                                "@outputs('Source_Project_URL')"

                            $projectClaimUpdateFields
                        )

                "Set_ERP_Project_ID_After_Create_Claim" =
                    New-SetVariable `
                        "ERP Project ID" `
                        "@first(body('Find_ERP_Project_After_Create')?['value'])?['ID']" `
                        "Update_ERP_Project_After_Create_Claim"
            }

            else = [ordered]@{
                actions = [ordered]@{
                    "Fail_ERP_Project_Create_Claim" =
                        New-Compose `
                            "@int('ERP_PROJECT_CREATE_OR_COLLISION_UNRESOLVED')"
                }
            }
        }
    }

    else = [ordered]@{
        actions = [ordered]@{
            "Update_ERP_Project_Index" =
                New-SPUpdateItem `
                    $erpProjectsListId `
                    "@first(body('Find_ERP_Project')?['value'])?['ID']" `
                    $(
                        $projectUpdateFields = [ordered]@{
                            "Title" =
                                "@coalesce(first(body('Find_ERP_Project')?['value'])?['Title'],outputs('Project_Display_Name_Candidate'))"

                            "ProjectNumber" =
                                "@variables('Project Number Candidate')"

                            "SourceSystem" =
                                "Systems Integration Projects"

                            "LastSourceSync" =
                                "@utcNow()"
                        }

                        $projectUpdateFields[
                            $erpProjectsSourceProjectUrlField
                        ] =
                            "@outputs('Source_Project_URL')"

                        $projectUpdateFields
                    )

            "Set_ERP_Project_ID_Existing" =
                New-SetVariable `
                    "ERP Project ID" `
                    "@first(body('Find_ERP_Project')?['value'])?['ID']" `
                    "Update_ERP_Project_Index"
        }
    }
}

# ============================================================
# GENERIC ERP SOURCE DOCUMENT REGISTRY
#
# Every eligible source file gets an idempotent maintenance row,
# regardless of whether a family-specific production processor exists.
# Title (display name Source Record Key) MUST be UNIQUE in the SharePoint list.
#
# v1.0.7A MONOTONICITY CONTRACT
# ----------------------------
# BOTH resolution paths:
#   A) normal Find existing
#   B) Create -> collision/ambiguous commit -> refetch
# only resolve the persisted row and snapshot its current event state.
#
# Exactly ONE shared Source_Document_Event_Order_Gate decides whether the
# registry may advance:
#   incoming newer -> update registry; UPDATED / UNRESOLVED
#   exact same event -> NO WRITE; preserve persisted review/attention state
#   incoming older / non-newer different event -> NO WRITE;
#       Write Disposition = SUPERSEDED_NO_WRITE
#
# Older events are still audited/finalized in ERP Intake Log, but they may
# never move ERP Source Documents backward.
# ============================================================

$maintenanceActions["Find_ERP_Source_Document"] =
    New-SPGetItems `
        $erpSourceDocumentsListId `
        "Title eq '@{outputs('Source_Record_Key')}'" `
        1 `
        "Project_Maintenance_Upsert"

$sourceDocumentFindAfterCreate =
    New-SPGetItems `
        $erpSourceDocumentsListId `
        "Title eq '@{outputs('Source_Record_Key')}'" `
        1

$sourceDocumentFindAfterCreate["runAfter"] =
    New-RunAfter `
        "Create_ERP_Source_Document_Index" `
        @("Succeeded","Failed","TimedOut")

$maintenanceActions["Source_Document_Maintenance_Upsert"] = [ordered]@{
    runAfter =
        New-RunAfter "Find_ERP_Source_Document"

    type =
        "If"

    expression =
        New-Equals `
            "@length(body('Find_ERP_Source_Document')?['value'])" `
            0

    actions = [ordered]@{
        "Create_ERP_Source_Document_Index" =
            New-SPCreateItem `
                $erpSourceDocumentsListId `
                ([ordered]@{
                    "Title" = "@outputs('Source_Record_Key')"
                    "SourceEventKey" = "@outputs('Source_Event_Key')"
                    "ProjectNumber" = "@variables('Project Number Candidate')"
                    "DocumentFamily" = "@variables('Document Family')"
                    "FunctionArea" = "@variables('Functional Area')"
                    "ClassificationReason" = "@variables('Classification Reason')"
                    "SourceDocumentURL" = "@outputs('Source_Link')"
                    "SourceProjectURL" = "@outputs('Source_Project_URL')"
                    "SourceSystem" = "Systems Integration Projects"
                    "IngestionMode" = "@variables('Ingestion Mode')"
                    "SourceItemID" = "@outputs('Source_Item_ID')"
                    "SourceVersion" = "@outputs('Source_Version')"
                    "SourceModified" = "@outputs('Source_Modified')"
                    "SourcePath" = "@outputs('Source_Path')"
                    "AttentionStatus" = "NEW"
                    "ReviewState" = "UNRESOLVED"
                    "LastSourceSync" = "@utcNow()"
                }) `
                "" `
                "Create_ERP_Source_Document_Index"

        # Run after success/failure/timeout to recover a legitimate
        # SourceRecordKey unique-key collision or ambiguous commit.
        "Find_ERP_Source_Document_After_Create" =
            $sourceDocumentFindAfterCreate

        "Validate_ERP_Source_Document_After_Create" = [ordered]@{
            runAfter = New-RunAfter "Find_ERP_Source_Document_After_Create"
            type     = "If"

            expression =
                New-And @(
                    (
                        New-Equals `
                            "@greater(length(body('Find_ERP_Source_Document_After_Create')?['value']),0)" `
                            $true
                    ),
                    (
                        New-Equals `
                            "@coalesce(first(body('Find_ERP_Source_Document_After_Create')?['value'])?['Title'],'')" `
                            "@outputs('Source_Record_Key')"
                    )
                )

            actions = [ordered]@{
                # Resolve the persisted row only. Do NOT update it here.
                # The shared monotonic gate below is the sole update authority.
                "Set_ERP_Source_Document_ID_After_Create_Claim" =
                    New-SetVariable `
                        "ERP Source Document ID" `
                        "@first(body('Find_ERP_Source_Document_After_Create')?['value'])?['ID']"

                "Snapshot_Source_Document_Modified_After_Create_Claim" =
                    New-SetVariable `
                        "Persisted Source Document Modified" `
                        "@coalesce(first(body('Find_ERP_Source_Document_After_Create')?['value'])?['SourceModified'],'')" `
                        "Set_ERP_Source_Document_ID_After_Create_Claim"

                "Snapshot_Source_Document_Event_Key_After_Create_Claim" =
                    New-SetVariable `
                        "Persisted Source Document Event Key" `
                        "@coalesce(first(body('Find_ERP_Source_Document_After_Create')?['value'])?['SourceEventKey'],'')" `
                        "Snapshot_Source_Document_Modified_After_Create_Claim"

                "Snapshot_Source_Document_Attention_After_Create_Claim" =
                    New-SetVariable `
                        "Persisted Source Document Attention Status" `
                        "@coalesce(first(body('Find_ERP_Source_Document_After_Create')?['value'])?['AttentionStatus'],'')" `
                        "Snapshot_Source_Document_Event_Key_After_Create_Claim"

                "Snapshot_Source_Document_Review_After_Create_Claim" =
                    New-SetVariable `
                        "Persisted Source Document Review State" `
                        "@coalesce(first(body('Find_ERP_Source_Document_After_Create')?['value'])?['ReviewState'],'')" `
                        "Snapshot_Source_Document_Attention_After_Create_Claim"
            }

            else = [ordered]@{
                actions = [ordered]@{
                    "Fail_ERP_Source_Document_Create_Claim" =
                        New-Compose `
                            "@int('ERP_SOURCE_DOCUMENT_CREATE_OR_COLLISION_UNRESOLVED')"
                }
            }
        }
    }

    else = [ordered]@{
        actions = [ordered]@{
            # Existing row path resolves/snapshots only. It deliberately does
            # NOT update the registry before the shared monotonic gate.
            "Set_ERP_Source_Document_ID_Existing" =
                New-SetVariable `
                    "ERP Source Document ID" `
                    "@first(body('Find_ERP_Source_Document')?['value'])?['ID']"

            "Snapshot_Source_Document_Modified_Existing" =
                New-SetVariable `
                    "Persisted Source Document Modified" `
                    "@coalesce(first(body('Find_ERP_Source_Document')?['value'])?['SourceModified'],'')" `
                    "Set_ERP_Source_Document_ID_Existing"

            "Snapshot_Source_Document_Event_Key_Existing" =
                New-SetVariable `
                    "Persisted Source Document Event Key" `
                    "@coalesce(first(body('Find_ERP_Source_Document')?['value'])?['SourceEventKey'],'')" `
                    "Snapshot_Source_Document_Modified_Existing"

            "Snapshot_Source_Document_Attention_Existing" =
                New-SetVariable `
                    "Persisted Source Document Attention Status" `
                    "@coalesce(first(body('Find_ERP_Source_Document')?['value'])?['AttentionStatus'],'')" `
                    "Snapshot_Source_Document_Event_Key_Existing"

            "Snapshot_Source_Document_Review_Existing" =
                New-SetVariable `
                    "Persisted Source Document Review State" `
                    "@coalesce(first(body('Find_ERP_Source_Document')?['value'])?['ReviewState'],'')" `
                    "Snapshot_Source_Document_Attention_Existing"
        }
    }
}

# ============================================================
# SINGLE SHARED SOURCE-DOCUMENT EVENT-ORDER STATE MACHINE
#
# This is intentionally outside both source-document resolution branches.
# No branch is permitted to write ERP Source Documents directly.
# ============================================================

$maintenanceActions["Source_Document_Event_Order_Gate"] = [ordered]@{
    runAfter =
        New-RunAfter "Source_Document_Maintenance_Upsert"

    type =
        "If"

    # Incoming SourceModified strictly newer than persisted state.
    expression =
        "@greater(ticks(formatDateTime(outputs('Source_Modified'),'yyyy-MM-ddTHH:mm:00Z')),ticks(if(empty(variables('Persisted Source Document Modified')),'1900-01-01T00:00:00Z',variables('Persisted Source Document Modified'))))"

    actions = [ordered]@{
        "Set_Source_Document_Event_Relation_Newer" =
            New-SetVariable `
                "Source Document Event Relation" `
                "NEWER"

        "Update_ERP_Source_Document_Monotonic_Newer" =
            New-SPUpdateItem `
                $erpSourceDocumentsListId `
                "@variables('ERP Source Document ID')" `
                ([ordered]@{
                    "Title" = "@outputs('Source_Record_Key')"
                    "SourceEventKey" = "@outputs('Source_Event_Key')"
                    "ProjectNumber" = "@variables('Project Number Candidate')"
                    "DocumentFamily" = "@variables('Document Family')"
                    "FunctionArea" = "@variables('Functional Area')"
                    "ClassificationReason" = "@variables('Classification Reason')"
                    "SourceDocumentURL" = "@outputs('Source_Link')"
                    "SourceProjectURL" = "@outputs('Source_Project_URL')"
                    "SourceSystem" = "Systems Integration Projects"
                    "IngestionMode" = "@variables('Ingestion Mode')"
                    "SourceItemID" = "@outputs('Source_Item_ID')"
                    "SourceVersion" = "@outputs('Source_Version')"
                    "SourceModified" = "@outputs('Source_Modified')"
                    "SourcePath" = "@outputs('Source_Path')"
                    "AttentionStatus" = "UPDATED"
                    "ReviewState" = "UNRESOLVED"
                    "LastSourceSync" = "@utcNow()"
                }) `
                "Set_Source_Document_Event_Relation_Newer" `
                "Update_ERP_Source_Document_Monotonic_Newer"

        "Source_Document_Newer_Event_Record" =
            New-Compose `
                ([ordered]@{
                    disposition = "UPDATED_NEWER_EVENT"
                    incomingSourceModified = "@outputs('Source_Modified')"
                    persistedSourceModified = "@variables('Persisted Source Document Modified')"
                    incomingSourceEventKey = "@outputs('Source_Event_Key')"
                    persistedSourceEventKey = "@variables('Persisted Source Document Event Key')"
                    attentionStatus = "UPDATED"
                    reviewState = "UNRESOLVED"
                }) `
                "Update_ERP_Source_Document_Monotonic_Newer"
    }

    else = [ordered]@{
        actions = [ordered]@{
            "Source_Document_Same_Event_Decision" = [ordered]@{
                type =
                    "If"

                # "Same event" requires both canonical event key equality and
                # identical SourceModified ordering value. Same-event handling
                # performs NO Source Document update and therefore cannot reset
                # an already REVIEWED record.
                expression =
                    New-And @(
                        (
                            New-Equals `
                                "@variables('Persisted Source Document Event Key')" `
                                "@outputs('Source_Event_Key')"
                        ),
                        (
                            New-Equals `
                                "@ticks(if(empty(variables('Persisted Source Document Modified')),'1900-01-01T00:00:00Z',variables('Persisted Source Document Modified')))" `
                                "@ticks(formatDateTime(outputs('Source_Modified'),'yyyy-MM-ddTHH:mm:00Z'))"
                        )
                    )

                actions = [ordered]@{
                    "Set_Source_Document_Event_Relation_Same" =
                        New-SetVariable `
                            "Source Document Event Relation" `
                            "SAME"

                    # v1.0.7A keeps SAME-event identification shallow.
                    # Stale ERROR recovery occurs in the sibling maintenance-level
                    # Source_Document_Same_Event_Error_Clear_Gate below.
                    "Source_Document_Same_Event_No_Write" =
                        New-Compose `
                            ([ordered]@{
                                disposition = "SAME_EVENT_NO_WRITE"
                                sourceEventKey = "@outputs('Source_Event_Key')"
                                sourceModified = "@outputs('Source_Modified')"
                                preservedAttentionStatus = "@variables('Persisted Source Document Attention Status')"
                                preservedReviewState = "@variables('Persisted Source Document Review State')"
                                registryWritePerformed = $false
                            }) `
                            "Set_Source_Document_Event_Relation_Same"
                }

                else = [ordered]@{
                    actions = [ordered]@{
                        # Incoming event is not newer and is not the exact same
                        # event. Never move the record-level registry backward.
                        "Set_Source_Document_Event_Relation_Superseded" =
                            New-SetVariable `
                                "Source Document Event Relation" `
                                "SUPERSEDED"

                        "Set_Write_Disposition_Superseded_No_Write" =
                            New-SetVariable `
                                "Write Disposition" `
                                "SUPERSEDED_NO_WRITE" `
                                "Set_Source_Document_Event_Relation_Superseded"

                        "Source_Document_Superseded_No_Write" =
                            New-Compose `
                                ([ordered]@{
                                    disposition = "SUPERSEDED_NO_WRITE"
                                    incomingSourceEventKey = "@outputs('Source_Event_Key')"
                                    incomingSourceModified = "@outputs('Source_Modified')"
                                    persistedSourceEventKey = "@variables('Persisted Source Document Event Key')"
                                    persistedSourceModified = "@variables('Persisted Source Document Modified')"
                                    preservedAttentionStatus = "@variables('Persisted Source Document Attention Status')"
                                    preservedReviewState = "@variables('Persisted Source Document Review State')"
                                    registryWritePerformed = $false
                                    reason = "Incoming source event is older/non-newer than the persisted Source Document state."
                                }) `
                                "Set_Write_Disposition_Superseded_No_Write"
                    }
                }
            }
        }
    }
}

# ============================================================
# v1.0.7A - SAME-EVENT STALE ERROR RECOVERY
# ============================================================
# Maintenance-level sibling gate. This deliberately stays OUTSIDE the
# already-deep Source_Document_Event_Order_Gate so the business rule is
# preserved without adding another control level to that branch.
#
# Fires only for:
#   relation = SAME
#   persisted AttentionStatus = ERROR
#
# The write is restricted to attention/review/sync fields.
$maintenanceActions["Source_Document_Same_Event_Error_Clear_Gate"] = [ordered]@{
    runAfter =
        New-RunAfter "Source_Document_Event_Order_Gate"

    type =
        "If"

    expression =
        New-And @(
            (
                New-Equals `
                    "@variables('Source Document Event Relation')" `
                    "SAME"
            ),
            (
                New-Equals `
                    "@toUpper(variables('Persisted Source Document Attention Status'))" `
                    "ERROR"
            )
        )

    actions = [ordered]@{
        "Update_ERP_Source_Document_Same_Event_Clear" =
            New-SPUpdateItem `
                $erpSourceDocumentsListId `
                "@variables('ERP Source Document ID')" `
                ([ordered]@{
                    "AttentionStatus" = "UPDATED"
                    "ReviewState" = "@if(equals(variables('Persisted Source Document Review State'),'REVIEWED'),'REVIEWED','UNRESOLVED')"
                    "LastSourceSync" = "@utcNow()"
                }) `
                "" `
                "Update_ERP_Source_Document_Same_Event_Clear"

        "Source_Document_Same_Event_Clear_Record" =
            New-Compose `
                ([ordered]@{
                    disposition = "SAME_EVENT_STALE_ERROR_CLEARED"
                    sourceEventKey = "@outputs('Source_Event_Key')"
                    sourceModified = "@outputs('Source_Modified')"
                    previousAttentionStatus = "@variables('Persisted Source Document Attention Status')"
                    resultingAttentionStatus = "UPDATED"
                    resultingReviewState = "@if(equals(variables('Persisted Source Document Review State'),'REVIEWED'),'REVIEWED','UNRESOLVED')"
                    registryWritePerformed = $true
                }) `
                "Update_ERP_Source_Document_Same_Event_Clear"
    }

    else = [ordered]@{
        actions = [ordered]@{
            "Source_Document_Same_Event_Error_Clear_Not_Required" =
                New-Compose `
                    ([ordered]@{
                        disposition = "NO_STALE_ERROR_CLEAR_REQUIRED"
                        eventRelation = "@variables('Source Document Event Relation')"
                        persistedAttentionStatus = "@variables('Persisted Source Document Attention Status')"
                        registryWritePerformed = $false
                    })
        }
    }
}


$prMaintenanceActions = [ordered]@{}

$prMaintenanceActions["Find_ERP_Requisition"] =
    New-SPGetItems `
        $erpRequisitionsListId `
        "Title eq '@{outputs('Requisition_Number_Candidate')}'" `
        1

$requisitionFindAfterCreate =
    New-SPGetItems `
        $erpRequisitionsListId `
        "Title eq '@{outputs('Requisition_Number_Candidate')}'" `
        1

$requisitionFindAfterCreate["runAfter"] =
    New-RunAfter `
        "Create_ERP_Requisition_Index" `
        @("Succeeded","Failed","TimedOut")

$prMaintenanceActions["Requisition_Maintenance_Upsert"] = [ordered]@{
    runAfter = New-RunAfter "Find_ERP_Requisition"
    type     = "If"

    expression =
        New-Equals `
            "@length(body('Find_ERP_Requisition')?['value'])" `
            0

    actions = [ordered]@{
        "Create_ERP_Requisition_Index" =
            New-SPCreateItem `
                $erpRequisitionsListId `
                ([ordered]@{
                    "Title" =
                        "@outputs('Requisition_Number_Candidate')"

                    "Project/Id" =
                        "@variables('ERP Project ID')"

                    "Sourcesystem" =
                        "Systems Integration Projects"

                    "SourceDocumentURL" =
                        "@outputs('Source_Link')"

                    "LastSourceSync" =
                        "@utcNow()"
                })

        "Find_ERP_Requisition_After_Create" =
            $requisitionFindAfterCreate

        "Validate_ERP_Requisition_After_Create" = [ordered]@{
            runAfter = New-RunAfter "Find_ERP_Requisition_After_Create"
            type     = "If"

            expression =
                New-And @(
                    (
                        New-Equals `
                            "@greater(length(body('Find_ERP_Requisition_After_Create')?['value']),0)" `
                            $true
                    ),
                    (
                        New-Equals `
                            "@coalesce(first(body('Find_ERP_Requisition_After_Create')?['value'])?['Title'],'')" `
                            "@outputs('Requisition_Number_Candidate')"
                    )
                )

            actions = [ordered]@{
                "Update_ERP_Requisition_After_Create_Claim" =
                    New-SPUpdateItem `
                        $erpRequisitionsListId `
                        "@first(body('Find_ERP_Requisition_After_Create')?['value'])?['ID']" `
                        ([ordered]@{
                            "Title" =
                                "@outputs('Requisition_Number_Candidate')"

                            "Project/Id" =
                                "@variables('ERP Project ID')"

                            "Sourcesystem" =
                                "Systems Integration Projects"

                            "SourceDocumentURL" =
                                "@outputs('Source_Link')"

                            "LastSourceSync" =
                                "@utcNow()"
                        })

                "Set_ERP_Requisition_ID_After_Create_Claim" =
                    New-SetVariable `
                        "ERP Requisition ID" `
                        "@first(body('Find_ERP_Requisition_After_Create')?['value'])?['ID']" `
                        "Update_ERP_Requisition_After_Create_Claim"
            }

            else = [ordered]@{
                actions = [ordered]@{
                    "Fail_ERP_Requisition_Create_Claim" =
                        New-Compose `
                            "@int('ERP_REQUISITION_CREATE_OR_COLLISION_UNRESOLVED')"
                }
            }
        }
    }

    else = [ordered]@{
        actions = [ordered]@{
            "Update_ERP_Requisition_Index" =
                New-SPUpdateItem `
                    $erpRequisitionsListId `
                    "@first(body('Find_ERP_Requisition')?['value'])?['ID']" `
                    ([ordered]@{
                        "Title" =
                            "@outputs('Requisition_Number_Candidate')"

                        "Project/Id" =
                            "@variables('ERP Project ID')"

                        "Sourcesystem" =
                            "Systems Integration Projects"

                        "SourceDocumentURL" =
                            "@outputs('Source_Link')"

                        "LastSourceSync" =
                            "@utcNow()"
                    })

            "Set_ERP_Requisition_ID_Existing" =
                New-SetVariable `
                    "ERP Requisition ID" `
                    "@first(body('Find_ERP_Requisition')?['value'])?['ID']" `
                    "Update_ERP_Requisition_Index"
        }
    }
}

$maintenanceActions["PR_Maintenance_Router"] = [ordered]@{
    runAfter = New-RunAfter "Source_Document_Same_Event_Error_Clear_Gate"
    type     = "If"

    expression =
        New-And @(
            (
                New-Equals `
                    "@variables('Document Family')" `
                    "PURCHASE_REQUISITION"
            ),
            (
                New-Equals `
                    "@empty(outputs('Requisition_Number_Candidate'))" `
                    $false
            ),
            (
                New-Equals `
                    "@not(equals(variables('Write Disposition'),'SUPERSEDED_NO_WRITE'))" `
                    $true
            )
        )

    actions =
        $prMaintenanceActions

    else = [ordered]@{
        actions = [ordered]@{
            "Maintenance_PR_Write_Skipped" =
                New-Compose `
                    ([ordered]@{
                        documentFamily =
                            "@variables('Document Family')"

                        requisitionNumberCandidate =
                            "@outputs('Requisition_Number_Candidate')"

                        reason =
                            "Not an unambiguous purchase requisition; no requisition index row written."
                    })
        }
    }
}


$maintenanceActions["Set_Maintenance_Write_Succeeded"] =
    New-SetVariable `
        "Maintenance Write Succeeded" `
        $true `
        "PR_Maintenance_Router"

$process["Maintenance_Write_Gate"] = [ordered]@{
    runAfter = New-RunAfter "Validation_Record"
    type     = "If"

    expression =
        New-Equals `
            "@variables('Validation Status')" `
            "COMMON_VALIDATION_PASSED"

    actions =
        $maintenanceActions

    else = [ordered]@{
        actions = [ordered]@{
            "Set_Status_Maintenance_Blocked" =
                New-SetVariable `
                    "Intake Status" `
                    "NEEDS_REVIEW"

            "Set_Write_Disposition_Maintenance_Blocked" =
                New-SetVariable `
                    "Write Disposition" `
                    "MAINTENANCE_BLOCKED_NO_PRODUCTION_WRITE" `
                    "Set_Status_Maintenance_Blocked"

            "Maintenance_Write_Blocked" =
                New-Compose `
                    ([ordered]@{
                        status =
                            "BLOCKED"

                        reason =
                            "Common maintenance validation did not pass."

                        projectNumber =
                            "@variables('Project Number Candidate')"

                        sourceRecordKey =
                            "@outputs('Source_Record_Key')"
                    }) `
                    "Set_Write_Disposition_Maintenance_Blocked"
        }
    }
}

$process["Maintenance_Write_Status"] =
    New-Compose `
        ([ordered]@{
            implementationStatus =
                "@if(variables('Maintenance Write Succeeded'),'PERSISTED','BLOCKED_OR_NOT_PERSISTED')"

            maintenanceWriteSucceeded =
                "@variables('Maintenance Write Succeeded')"

            targetSite =
                "Houston Operations ERP"

            maintenanceProcessorName =
                "GENERIC_ERP_MAINTENANCE_INDEXER"

            maintenanceProcessorAvailable =
                $true

            maintenanceWriteIndependentOfProductionProcessor =
                $true

            projectUpsert =
                $true

            sourceDocumentRegistry =
                $true

            sourceDocumentRegistryList =
                "ERP Source Documents"

            unknownNeedsMappingPersisted =
                $true

            ingestionMode =
                "@variables('Ingestion Mode')"

            liveEventAttentionState =
                "LIVE_CREATE_NEW; LIVE_CHANGED_EVENT_UPDATED_AND_UNRESOLVED; EXACT_REPLAY_PRESERVES_EXISTING_STATE"

            liveTriggerConcurrencyRuns =
                1

            requisitionIndexUpsert =
                "PURCHASE_REQUISITION_ONLY_WHEN_UNAMBIGUOUS"

            materialDemandHandling =
                "DEFERRED_TO_REAL_PR_MATERIAL_PROCESSOR"

            existingDemandLineLinkRefresh =
                $false

            materialDemandCreation =
                $false

            sourceProjectUrlPersistence =
                $true

            sourceDocumentUrlPersistence =
                $true

            lastSourceSyncPersistence =
                $true

            persistentReplayProtection =
                $true

            productionWriteAllowed =
                $false
        }) `
        "Maintenance_Write_Gate"

# ============================================================
# 08 — ATTENTION / REVIEW STATE
# ============================================================

$process["Stage_08_Attention_Review_State"] =
    New-Compose `
        ([ordered]@{
            maintenanceWriteSucceeded =
                "@variables('Maintenance Write Succeeded')"

            persistence =
                "@if(variables('Maintenance Write Succeeded'),'ERP Source Documents','NOT_PERSISTED')"

            liveNew =
                "NEW / UNRESOLVED"

            liveChanged =
                "UPDATED / UNRESOLVED"

            managerAcknowledgement =
                "REVIEWED"

            processingProblem =
                "ERROR / UNRESOLVED"

            exactReplay =
                "PRESERVE_EXISTING_DOCUMENT_REVIEW_STATE"

            viewFormatting =
                "SUPPLIED_SEPARATELY"

            persisted =
                "@variables('Maintenance Write Succeeded')"
        }) `
        "Maintenance_Write_Status"

# ============================================================
# 09 — PROCESSING DISPOSITION
#
# v1.0.7A contains NO family-specific production processors.
# Per architecture, only real implemented processors may appear here.
# Therefore v1.0.7A records the deferred route and stops production progression.
# ============================================================

$process["Stage_09_Processing_Disposition"] =
    New-Compose `
        ([ordered]@{
            maintenanceWriteSucceeded =
                "@variables('Maintenance Write Succeeded')"

            documentFamily =
                "@variables('Document Family')"

            processorName =
                "@variables('Processor Name')"

            processorAvailable =
                "@variables('Processor Available')"

            productionWriteAllowed =
                $false

            status =
                "@if(equals(variables('Maintenance Write Succeeded'),false),'MAINTENANCE_NOT_PERSISTED',if(equals(variables('Document Family'),'OTHER'),'NEEDS_MAPPING',if(equals(variables('Processor Available'),true),'READY_FOR_PROCESSING','NEEDS_PROCESSOR_BUILD')))"

            policy =
                "ONLY_REAL_IMPLEMENTED_FAMILY_PROCESSORS_MAY_PROCEED_TO_PRODUCTION"
        }) `
        "Stage_08_Attention_Review_State"

$process["Stage_09_Set_Final_Live_Status"] = [ordered]@{
    runAfter =
        New-RunAfter "Stage_09_Processing_Disposition"

    type =
        "If"

    expression =
        New-Equals `
            "@variables('Maintenance Write Succeeded')" `
            $true

    actions = [ordered]@{
        "Set_Live_Status_Processing_Disposition" =
            New-SetVariable `
                "Intake Status" `
                "@if(equals(variables('Document Family'),'OTHER'),'NEEDS_MAPPING',if(equals(variables('Processor Available'),true),'READY_FOR_PROCESSING','NEEDS_PROCESSOR_BUILD'))"

        "Set_Live_Write_Disposition" =
            New-SetVariable `
                "Write Disposition" `
                "@if(equals(variables('Source Document Event Relation'),'SUPERSEDED'),'SUPERSEDED_NO_WRITE',if(equals(variables('Processor Available'),true),'READY_FOR_FLOW3_PROCESSING','MAINTENANCE_ONLY_NO_PRODUCTION_WRITE'))" `
                "Set_Live_Status_Processing_Disposition"
    }

    else = [ordered]@{
        actions = [ordered]@{
            "Production_Route_Not_Entered" =
                New-Compose `
                    "MAINTENANCE_NOT_PERSISTED"
        }
    }
}

# ============================================================
# 10 — LIVE AUDIT / FINALIZATION
#
# Finalize the live intake event and persist its maintenance disposition.
# Flow 2 reconciliation/inventory is intentionally separate.
# ============================================================

$try["PROCESS_Eligible_Source"] = [ordered]@{
    runAfter = New-RunAfter "Replay_Protection_State"
    type     = "If"

    expression =
        New-Equals `
            "@variables('Continue Processing')" `
            $true

    actions =
        $process

    else = [ordered]@{
        actions = [ordered]@{
            "Live_Intake_Not_Processed" =
                New-Compose `
                    ([ordered]@{
                        status =
                            "@variables('Intake Status')"

                        writeDisposition =
                            "@variables('Write Disposition')"

                        replayDetected =
                            "@variables('Replay Detected')"

                        sourceRecordKey =
                            "@outputs('Source_Record_Key')"

                        sourceEventKey =
                            "@outputs('Source_Event_Key')"

                        fileName =
                            "@outputs('Source_File_Name')"

                        reason =
                            "@if(variables('Replay Detected'),'EXACT_EVENT_REPLAY','SOURCE_NOISE_OR_SAFETY_BLOCK')"

                        productionWriteAllowed =
                            $false
                    })
        }
    }
}

$try["Live_Audit_Finalization_Record"] =
    New-Compose `
        ([ordered]@{
            sourceRecordKey =
                "@outputs('Source_Record_Key')"

            sourceEventKey =
                "@outputs('Source_Event_Key')"

            sourceSystem =
                "Systems Integration Projects"

            ingestionMode =
                "@variables('Ingestion Mode')"

            replayDetected =
                "@variables('Replay Detected')"

            intakeLogId =
                "@variables('ERP Intake Log ID')"

            fileName =
                "@outputs('Source_File_Name')"

            sourcePath =
                "@outputs('Source_Path')"

            sourceItemId =
                "@outputs('Source_Item_ID')"

            sourceDocumentUrl =
                "@outputs('Source_Link')"

            version =
                "@outputs('Source_Version')"

            modified =
                "@outputs('Source_Modified')"

            projectNumber =
                "@variables('Project Number Candidate')"

            functionalArea =
                "@variables('Functional Area')"

            documentFamily =
                "@variables('Document Family')"

            classificationReason =
                "@variables('Classification Reason')"

            route = [ordered]@{
                maintenanceWriteSucceeded =
                    "@variables('Maintenance Write Succeeded')"

                processorAvailable =
                    "@variables('Processor Available')"

                processorName =
                    "@variables('Processor Name')"

                status =
                    "@if(equals(variables('Maintenance Write Succeeded'),false),'MAINTENANCE_NOT_PERSISTED',if(equals(variables('Document Family'),'OTHER'),'NEEDS_MAPPING',if(equals(variables('Processor Available'),true),'READY_FOR_PROCESSING','NEEDS_PROCESSOR_BUILD')))"

                productionWriteAllowed =
                    $false
            }

            validationStatus =
                "@variables('Validation Status')"

            writeDisposition =
                "@variables('Write Disposition')"

            intakeStatus =
                "@variables('Intake Status')"

            auditMode =
                "RUN_HISTORY_PLUS_MAINTENANCE_STATE"

            persistentAuditStoreAvailable =
                $true

            persistentReplayProtectionAvailable =
                $true

            retryQueueAvailable =
                $false

            productionWriteAllowed =
                $false
        }) `
        "PROCESS_Eligible_Source"

$try["Persist_Intake_Log_Final_State"] = [ordered]@{
    runAfter = New-RunAfter "Live_Audit_Finalization_Record"
    type     = "If"

    expression =
        New-And @(
            (
                New-Equals `
                    "@greater(variables('ERP Intake Log ID'),0)" `
                    $true
            ),
            (
                New-Equals `
                    "@variables('Replay Detected')" `
                    $false
            ),
            (
                New-Equals `
                    "@variables('Continue Processing')" `
                    $true
            )
        )

    actions = [ordered]@{
        "Update_ERP_Intake_Event_Success" =
            New-SPUpdateItem `
                $erpIntakeLogListId `
                "@variables('ERP Intake Log ID')" `
                ([ordered]@{
                    "Title" = "@outputs('Source_Event_Key')"
                    "SourceRecordKey" = "@outputs('Source_Record_Key')"
                    "IngestionMode" = "@variables('Ingestion Mode')"
                    "LastSeen" = "@utcNow()"
                    "ProcessStatus" = "@if(variables('Maintenance Write Succeeded'),'SUCCESS','NEEDS_REVIEW')"
                    "RetryStatus" = "NONE"
                    "RetryCount" = "@variables('Intake Retry Count')"
                    "ReplayDetected" = $false
                    "SourceSystem" = "Systems Integration Projects"
                    "SourceItemID" = "@outputs('Source_Item_ID')"
                    "FileName" = "@outputs('Source_File_Name')"
                    "SourceDocumentURL" = "@outputs('Source_Link')"
                    "SourceProjectURL" = "@coalesce(outputs('Source_Project_URL'),'')"
                    "ProjectNumer" = "@variables('Project Number Candidate')"
                    "DocumentFamily" = "@variables('Document Family')"
                    "FunctionalArea" = "@variables('Functional Area')"
                    "IntakeStatus" = "@variables('Intake Status')"
                    "WriteDisposition" = "@variables('Write Disposition')"
                    "SourcePath" = "@outputs('Source_Path')"
                    "LastSourceSync" = "@utcNow()"
                }) `
                "" `
                "Update_ERP_Intake_Event_Success"
    }

    else = [ordered]@{
        actions = [ordered]@{
            "Persistent_Intake_Final_Update_Skipped" =
                New-Compose `
                    "@if(variables('Replay Detected'),'EXACT_REPLAY_ALREADY_RECORDED',if(equals(variables('Continue Processing'),false),'SOURCE_NOT_ELIGIBLE_OR_NOISE','NO_INTAKE_LOG_ROW'))"
        }
    }
}

# ============================================================
# ROOT TRY / CATCH
# ============================================================
# Expected Intake Log claim collisions are handled LOCALLY inside
# Replay_Event_Decision by:
#   Attempt claim scope -> refetch -> validate identity/evidence ->
#   New-ExistingIntakeEventHandling
#
# Therefore the root CATCH remains reserved for REAL unhandled failures.
# There is deliberately no broad "collision handled" bypass here.

$root["TRY_Intake_Orchestration"] = [ordered]@{
    runAfter = New-RunAfter "Initialize_Processor_Name"
    type     = "Scope"
    actions  = $try
}

$root["CATCH_Intake_Error"] = [ordered]@{
    runAfter =
        New-RunAfter `
            "TRY_Intake_Orchestration" `
            @(
                "Failed",
                "TimedOut"
            )

    type =
        "Scope"

    actions = [ordered]@{
        "Error_Context" =
            New-Compose `
                ([ordered]@{
                    sourceSystem =
                        "Systems Integration Projects"

                    fileName =
                        "@coalesce(triggerOutputs()?['body/{FilenameWithExtension}'],'')"

                    sourcePath =
                        "@coalesce(triggerOutputs()?['body/{Path}'],'')"

                    identifier =
                        "@coalesce(triggerOutputs()?['body/{Identifier}'],'')"

                    itemId =
                        "@coalesce(triggerOutputs()?['body/ID'],triggerOutputs()?['body/ItemId'],'')"

                    modified =
                        "@coalesce(triggerOutputs()?['body/Modified'],'')"

                    errorClass =
                        "ERP_INTAKE_ORCHESTRATION_FAILURE"

                    retryQueueAvailable =
                        $false

                    productionWriteAllowed =
                        $false

                    guidance =
                        "Inspect the failed action in TRY_Intake_Orchestration. Expected claim collisions are handled locally and should not reach this CATCH."
                })

        "Persist_Intake_Error_When_Available" = [ordered]@{
            runAfter = New-RunAfter "Error_Context"
            type     = "If"

            # Exact completed replay must never have its original
            # ProcessStatus/RetryStatus overwritten merely because replay
            # telemetry persistence failed. Intake Log catch persistence is
            # therefore allowed only for non-replay processing failures.
            expression =
                New-And @(
                    (
                        New-Equals `
                            "@greater(variables('ERP Intake Log ID'),0)" `
                            $true
                    ),
                    (
                        New-Equals `
                            "@variables('Replay Detected')" `
                            $false
                    )
                )

            actions = [ordered]@{
                "Update_ERP_Intake_Event_Error" =
                    New-SPUpdateItem `
                        $erpIntakeLogListId `
                        "@variables('ERP Intake Log ID')" `
                        ([ordered]@{
                            "Title" = "@outputs('Source_Event_Key')"
                            "SourceRecordKey" = "@outputs('Source_Record_Key')"
                            "IngestionMode" = "@variables('Ingestion Mode')"
                            "LastSeen" = "@utcNow()"
                            "ProcessStatus" = "ERROR"
                            "RetryStatus" = "@if(greaterOrEquals(variables('Intake Retry Count'),$maxIntakeRetries),'RETRY_EXHAUSTED','RETRY_REQUIRED')"
                            "ReplayDetected" = $false
                            "SourceSystem" = "Systems Integration Projects"
                            "SourceItemID" = "@string(coalesce(triggerOutputs()?['body/ID'],triggerOutputs()?['body/ItemId'],''))"
                            "FileName" = "@coalesce(triggerOutputs()?['body/{FilenameWithExtension}'],'')"
                            "SourceDocumentURL" = "@outputs('Source_Link')"
                            "SourcePath" = "@coalesce(triggerOutputs()?['body/{Path}'],'')"
                            "IntakeStatus" = "@if(greaterOrEquals(variables('Intake Retry Count'),$maxIntakeRetries),'RETRY_EXHAUSTED','ERROR')"
                            "WriteDisposition" = "@if(greaterOrEquals(variables('Intake Retry Count'),$maxIntakeRetries),'NEEDS_ATTENTION_RETRY_EXHAUSTED','RETRY_REQUIRED')"
                            "LastSourceSync" = "@utcNow()"
                        }) `
                        "" `
                        "Update_ERP_Intake_Event_Error"
            }

            else = [ordered]@{
                actions = [ordered]@{
                    "Persistent_Error_Log_Unavailable" =
                        New-Compose "ERROR_OCCURRED_BEFORE_INTAKE_LOG_ROW_WAS_CREATED"
                }
            }
        }

        "Persist_Source_Document_Error_When_Available" = [ordered]@{
            runAfter =
                New-RunAfter `
                    "Persist_Intake_Error_When_Available" `
                    @(
                        "Succeeded",
                        "Failed",
                        "TimedOut"
                    )

            type =
                "If"

            expression =
                New-And @(
                    (
                        New-Equals `
                            "@greater(variables('ERP Source Document ID'),0)" `
                            $true
                    ),
                    (
                        New-Or @(
                            (
                                New-Equals `
                                    "@variables('Source Document Event Relation')" `
                                    "NEWER"
                            ),
                            (
                                New-Equals `
                                    "@variables('Source Document Event Relation')" `
                                    "SAME"
                            )
                        )
                    )
                )

            actions = [ordered]@{
                "Update_ERP_Source_Document_Error" =
                    New-SPUpdateItem `
                        $erpSourceDocumentsListId `
                        "@variables('ERP Source Document ID')" `
                        ([ordered]@{
                            # Error persistence must never change source-event identity
                            # or move the registry backward. Intake Log carries the
                            # event-specific error; this row only receives attention.
                            "AttentionStatus" = "ERROR"
                            "ReviewState" = "@if(and(equals(variables('Persisted Source Document Event Key'),outputs('Source_Event_Key')),equals(variables('Persisted Source Document Review State'),'REVIEWED')),'REVIEWED','UNRESOLVED')"
                            "LastSourceSync" = "@utcNow()"
                        }) `
                        "" `
                        "Update_ERP_Source_Document_Error"
            }

            else = [ordered]@{
                actions = [ordered]@{
                    "Source_Document_Error_State_Unavailable" =
                        New-Compose "SOURCE_DOCUMENT_ERROR_NOT_PERSISTED_ID_UNAVAILABLE_OR_EVENT_RELATION_NOT_NEWER_OR_SAME"
                }
            }
        }

        "Terminate_Failed" = [ordered]@{
            runAfter =
                New-RunAfter `
                    "Persist_Source_Document_Error_When_Available" `
                    @(
                        "Succeeded",
                        "Failed",
                        "TimedOut"
                    )

            type =
                "Terminate"

            inputs = [ordered]@{
                runStatus = "Failed"
            }
        }
    }
}

# ============================================================
# v1.0.7A IMPORT-SAFETY AUDIT
# Power Automate rejects SetVariable actions whose value reads the same
# variable being updated.
# ============================================================

function Get-SelfReferentialSetVariableActions {

    param(
        $Node,
        [string]$Path = "root"
    )

    $issues = @()

    if ($null -eq $Node) {
        return $issues
    }

    if ($Node -is [System.Collections.IDictionary]) {

        if (
            $Node.Contains("type") -and
            [string]$Node["type"] -eq "SetVariable" -and
            $Node.Contains("inputs") -and
            $Node["inputs"] -is [System.Collections.IDictionary]
        ) {
            $variableName =
                [string]$Node["inputs"]["name"]

            $variableValue =
                [string]$Node["inputs"]["value"]

            if (-not [string]::IsNullOrWhiteSpace($variableName)) {

                $singleQuoteReference =
                    "variables('" +
                    $variableName +
                    "')"

                $doubleQuoteReference =
                    'variables("' +
                    $variableName +
                    '")'

                if (
                    $variableValue.IndexOf(
                        $singleQuoteReference,
                        [System.StringComparison]::OrdinalIgnoreCase
                    ) -ge 0 -or
                    $variableValue.IndexOf(
                        $doubleQuoteReference,
                        [System.StringComparison]::OrdinalIgnoreCase
                    ) -ge 0
                ) {
                    $issues +=
                        (
                            $Path +
                            " -> " +
                            $variableName
                        )
                }
            }
        }

        foreach ($key in $Node.Keys) {
            $issues += @(
                Get-SelfReferentialSetVariableActions `
                    $Node[$key] `
                    ($Path + "." + [string]$key)
            )
        }

        return $issues
    }

    if (
        $Node -is [System.Collections.IEnumerable] -and
        $Node -isnot [string]
    ) {
        $index = 0

        foreach ($item in $Node) {
            $issues += @(
                Get-SelfReferentialSetVariableActions `
                    $item `
                    ($Path + "[" + $index + "]")
            )
            $index++
        }
    }

    return $issues
}

$selfReferentialSetVariableActions =
    @(
        Get-SelfReferentialSetVariableActions `
            $root
    )

if ($selfReferentialSetVariableActions.Count -gt 0) {
    throw (
        "SETVARIABLE SELF-REFERENCE SAFETY FAILURE:`n" +
        ($selfReferentialSetVariableActions -join "`n")
    )
}

# ============================================================
# REPLACE OLD TREE
# ============================================================

$generatedActionCount =
    Get-WorkflowActionCount `
        $root

$powerAutomateActionLimit =
    500

$v107ActionSafetyTarget =
    450

$powerAutomateNestingLimit =
    8

$powerAutomateActionNameLimit =
    80

$powerAutomateExpressionLimit =
    8192

$generatedControlNestingInfo =
    Get-MaxWorkflowControlNestingInfo $root

$generatedMaxControlNestingDepth =
    [int]$generatedControlNestingInfo.Depth

$generatedMaxControlNestingPath =
    (@($generatedControlNestingInfo.Path) -join " > ")

$generatedMaxActionNameLength =
    Get-MaxWorkflowActionNameLength $root

$generatedMaxExpressionLength =
    Get-MaxWorkflowExpressionLength $root

$runAfterGraphErrors =
    @(Test-WorkflowRunAfterGraph $root)

if ($runAfterGraphErrors.Count -gt 0) {
    throw (
        "RUNAFTER GRAPH SAFETY FAILURE:`n" +
        ($runAfterGraphErrors -join "`n")
    )
}

if ($generatedActionCount -gt $v107ActionSafetyTarget) {
    throw "ACTION COUNT SAFETY FAILURE: v1.0.7A generated $generatedActionCount actions. v1.0.7A safety target is $v107ActionSafetyTarget and Power Automate hard limit is $powerAutomateActionLimit."
}

if ($generatedMaxControlNestingDepth -gt $powerAutomateNestingLimit) {
    throw (
        "NESTING DEPTH SAFETY FAILURE: v1.0.7A generated control nesting depth " +
        "$generatedMaxControlNestingDepth. Power Automate limit is $powerAutomateNestingLimit.`n" +
        "Deepest control path: $generatedMaxControlNestingPath"
    )
}

if ($generatedMaxActionNameLength -gt $powerAutomateActionNameLimit) {
    throw "ACTION NAME SAFETY FAILURE: v1.0.7A generated an action name length of $generatedMaxActionNameLength. Power Automate limit is $powerAutomateActionNameLimit characters."
}

if ($generatedMaxExpressionLength -gt $powerAutomateExpressionLimit) {
    throw "EXPRESSION LENGTH SAFETY FAILURE: v1.0.7A generated an expression length of $generatedMaxExpressionLength. Power Automate limit is $powerAutomateExpressionLimit characters."
}

$definition.actions =
    [PSCustomObject]$root

$definition.contentVersion =
    "1.0.8.0"

if ($flow.properties) {
    $flow.properties.displayName =
        $newName
}

# ============================================================
# REMOVE EXCEL / OFFICE SCRIPT CONNECTION
# ============================================================

if (
    $flow.properties -and
    $flow.properties.connectionReferences
) {
    Remove-ExcelTopLevelEntries `
        $flow.properties.connectionReferences
}

# ============================================================
# SERIALIZE + REGRESSION AUDIT
# ============================================================

$utf8NoBom =
    New-Object System.Text.UTF8Encoding($false)

$flowJson =
    $flow |
    ConvertTo-Json -Depth 100

$null =
    $flowJson |
    ConvertFrom-Json

Write-Host ""
Write-Host "Running v1.0.8 regression audit..."
Write-Host "Monotonic + same-event recovery checks: enabled" -ForegroundColor Cyan

# Office Script / Excel regression.
if ($flowJson -match "RunScriptProd") {
    throw "REGRESSION: RunScriptProd still exists."
}

if ($flowJson -match "ReadPRQSheet_Versa") {
    throw "REGRESSION: Versa PRQ dependency still exists."
}

if ($flowJson -match "excelonlinebusiness") {
    throw "REGRESSION: Excel Online dependency still exists."
}

# Maintenance writes are allowed ONLY to Houston Operations ERP.
# Production writes to Houston Operations remain prohibited.
if (!($flowJson -match '"operationId"\s*:\s*"PostItem"')) {
    throw "REGRESSION: v1.0.7A maintenance create action missing."
}

if (!($flowJson -match '"operationId"\s*:\s*"PatchItem"')) {
    throw "REGRESSION: v1.0.7A maintenance update action missing."
}

if ($flowJson -match '"operationId"\s*:\s*"DeleteItem"') {
    throw "SAFETY FAILURE: DeleteItem exists."
}

if (
    $flowJson -match
    '"dataset"\s*:\s*"https://nesscogroup\.sharepoint\.com/sites/HoustonOperations"'
) {
    throw "SAFETY FAILURE: Houston Operations production-site mutation target exists."
}

if (!($flowJson -match [regex]::Escape($erpMaintenanceSite))) {
    throw "REGRESSION: Houston Operations ERP maintenance target missing."
}

# Production-write flag must remain false.
if ($flowJson -match '"productionWriteAllowed"\s*:\s*true') {
    throw "SAFETY FAILURE: Production writing was enabled."
}

if ($flowJson -match '"productionProcessorAvailable"\s*:\s*true') {
    throw "SAFETY FAILURE: Nonexistent production processor marked available."
}

if (!($flowJson -match '"maintenanceProcessorName"\s*:\s*"GENERIC_ERP_MAINTENANCE_INDEXER"')) {
    throw "REGRESSION: Generic ERP maintenance processor routing is missing."
}

if (!($flowJson -match '"maintenanceProcessorAvailable"\s*:\s*true')) {
    throw "REGRESSION: Generic ERP maintenance processor is not enabled."
}

if (!($flowJson -match '"maintenanceWriteAllowed"\s*:\s*true')) {
    throw "REGRESSION: Maintenance write route is not enabled."
}

$maintenanceGateAction =
    $process["Maintenance_Write_Gate"]

if (Test-ObjectContainsLiteral $maintenanceGateAction "processorAvailable") {
    throw "REGRESSION: Maintenance Write Gate incorrectly depends on the family-specific production processor."
}


if (!($flowJson -match "Set_Maintenance_Write_Succeeded")) {
    throw "REGRESSION: Maintenance success state is not explicitly tracked."
}

if ($flowJson -match "Business_Router") {
    throw "REGRESSION: v1.0.7A contains a family production router even though no real processors exist."
}

if (!($flowJson -match "MAINTENANCE_NOT_PERSISTED")) {
    throw "REGRESSION: Processor status is not guarded by maintenance persistence outcome."
}


if (
    $flowJson -notmatch "READY_FOR_PROCESSING" -or
    $flowJson -notmatch "READY_FOR_FLOW3_PROCESSING"
) {
    throw "REGRESSION: Flow 1 READY_FOR_PROCESSING disposition branch is missing."
}

if ($flowJson -match '"productionWriteAllowed"\s*:\s*true') {
    throw "SAFETY FAILURE: Flow 1 enables production writes."
}




# Deployment prerequisites must be explicit/verified.
if (
    $erpSourceDocumentsListId -notmatch
        '^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$'
) {
    throw "REGRESSION: ERP Source Documents list GUID is not verified."
}

if (
    $erpIntakeLogListId -notmatch
        '^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$'
) {
    throw "REGRESSION: ERP Intake Log list GUID is not verified."
}

if ([string]::IsNullOrWhiteSpace($erpProjectsSourceProjectUrlField)) {
    throw "REGRESSION: ERP Projects Source Project URL internal field name is not verified."
}

if ($projectsSchemaAttestation -ne "PROJECTS SCHEMA VERIFIED") {
    throw "REGRESSION: ERP Projects schema contract was not verified."
}

if ($requisitionsSchemaAttestation -ne "REQUISITIONS SCHEMA VERIFIED") {
    throw "REGRESSION: ERP Requisitions schema contract was not verified."
}

if ($intakeSchemaAttestation -ne "INTAKE SCHEMA VERIFIED") {
    throw "REGRESSION: ERP Intake Log schema contract was not verified."
}

if ($sourceDocumentsSchemaAttestation -ne "SOURCE DOCUMENTS SCHEMA VERIFIED") {
    throw "REGRESSION: ERP Source Documents schema contract was not verified."
}

if ($uniqueAttestation -ne "UNIQUE VERIFIED") {
    throw "REGRESSION: v1.0.7A required uniqueness constraints were not verified."
}

if ($erpIntakeLogContractFields -contains "LastError") {
    throw "SCHEMA REGRESSION: LastError is incorrectly included in the v1.0.7A Intake Log contract."
}

# Live trigger must be serialized to reduce Find/Create races.
if (
    $definition.triggers.$triggerName.runtimeConfiguration.concurrency.runs `
        -ne 1
) {
    throw "REGRESSION: Live SharePoint trigger concurrency is not locked to 1."
}


# Identity validation must occur after safety/noise handling and BEFORE
# any keyed Intake Log event claim.
$identityRunAfter =
    $try["Identity_Validation_Gate"]["runAfter"].Keys

if ($identityRunAfter -notcontains "Safety_Gate_Source_Noise") {
    throw "REGRESSION: Identity_Validation_Gate does not run after Safety_Gate_Source_Noise."
}

$identityValidationAction =
    $try["Identity_Validation_Gate"]

if (
    -not (Test-ObjectContainsLiteral $identityValidationAction "Source_Item_ID") -or
    -not (Test-ObjectContainsLiteral $identityValidationAction "Source_Record_Key") -or
    -not (Test-ObjectContainsLiteral $identityValidationAction "Source_Event_Key") -or
    -not (Test-ObjectContainsLiteral $identityValidationAction "Source_Modified")
) {
    throw "REGRESSION: Pre-claim identity validation is incomplete."
}

# Replay order must remain linear and non-circular.
$persistentReplayRunAfter =
    $try["Persistent_Replay_Gate"]["runAfter"].Keys

if ($persistentReplayRunAfter -notcontains "Identity_Validation_Gate") {
    throw "REGRESSION: Persistent_Replay_Gate does not run after Identity_Validation_Gate."
}

$replayStateRunAfter =
    $try["Replay_Protection_State"]["runAfter"].Keys

if ($replayStateRunAfter -notcontains "Persistent_Replay_Gate") {
    throw "REGRESSION: Replay_Protection_State does not run after Persistent_Replay_Gate."
}

$eligibleRunAfter =
    $try["PROCESS_Eligible_Source"]["runAfter"].Keys

if ($eligibleRunAfter -notcontains "Replay_Protection_State") {
    throw "REGRESSION: PROCESS_Eligible_Source bypasses replay protection."
}

if (
    $try["PROCESS_Eligible_Source"]["actions"] -ne
        $process
) {
    throw "REGRESSION: PROCESS_Eligible_Source does not own the Flow 1 processing tree."
}

$liveAuditRunAfter =
    $try["Live_Audit_Finalization_Record"]["runAfter"].Keys

if ($liveAuditRunAfter -notcontains "PROCESS_Eligible_Source") {
    throw "REGRESSION: Live audit/finalization does not run after PROCESS_Eligible_Source."
}

if ($persistentReplayRunAfter -contains "Replay_Protection_State") {
    throw "REGRESSION: Circular replay dependency detected."
}

$replayDecisionAction =
    $replayActions["Replay_Event_Decision"]

if (
    -not (Test-ObjectContainsLiteral $replayDecisionAction "RETRY_REQUIRED") -or
    -not (Test-ObjectContainsLiteral $replayDecisionAction "RETRYING") -or
    -not (Test-ObjectContainsLiteral $replayDecisionAction "PROCESSING") -or
    -not (Test-ObjectContainsLiteral $replayDecisionAction "RETRY_EXHAUSTED") -or
    -not (Test-ObjectContainsLiteral $replayDecisionAction "ALREADY_IN_PROGRESS") -or
    -not (Test-ObjectContainsLiteral $replayDecisionAction "NO_WRITE_ACTIVE_PROCESSING")
) {
    throw "REGRESSION: v1.0.7A event-state handling is incomplete."
}

if (
    -not (Test-ObjectContainsLiteral $replayDecisionAction "LastSeen") -or
    -not (Test-ObjectContainsLiteral $replayDecisionAction "addMinutes") -or
    -not (Test-ObjectContainsLiteral $replayDecisionAction ([string]$processingStaleMinutes))
) {
    throw "REGRESSION: PROCESSING recovery is not using a real staleness threshold."
}

if (
    -not (Test-ObjectContainsLiteral $replayDecisionAction "RetryCount") -or
    -not (Test-ObjectContainsLiteral $replayDecisionAction ([string]$maxIntakeRetries))
) {
    throw "REGRESSION: Bounded retry policy is missing."
}

$normalReplayPersistence =
    $replayActions["Replay_Event_Decision"]["else"]["actions"]["Persist_ERP_Intake_Event_Replay"]

$collisionReplayPersistence =
    $collisionExistingEventActions["Persist_ERP_Intake_Event_Replay_Collision"]

# Inspect the generated REST validateUpdateListItem payload STRUCTURALLY rather
# than grepping serialized JSON. New-SPUpdateItem returns a persistence-gate
# action whose child Update_ERP_* action is itself the REST Scope; the Build_*
# Compose lives inside that child Scope. Keep this helper aligned with that
# actual generated action topology so the audit itself cannot null-index the
# gate one level too early.
function Get-SPHttpUpdateFormValueFromGate {

    param(
        [System.Collections.IDictionary]$PersistenceGate,
        [string]$UpdateActionName,
        [string]$FieldName
    )

    if ($null -eq $PersistenceGate) {
        throw "REGRESSION AUDIT ERROR: Persistence gate is null for $UpdateActionName."
    }

    $gateActions =
        $PersistenceGate["actions"]

    if ($null -eq $gateActions) {
        throw "REGRESSION AUDIT ERROR: Persistence gate has no actions collection for $UpdateActionName."
    }

    $updateScope =
        $gateActions[$UpdateActionName]

    if ($null -eq $updateScope) {
        throw "REGRESSION AUDIT ERROR: Update scope $UpdateActionName is missing from its persistence gate."
    }

    $bodyActionName =
        "Build_" +
        $UpdateActionName +
        "_Body"

    $scopeActionsForAudit =
        $updateScope["actions"]

    if ($null -eq $scopeActionsForAudit) {
        throw "REGRESSION AUDIT ERROR: Update scope $UpdateActionName has no child actions."
    }

    $bodyAction =
        $scopeActionsForAudit[$bodyActionName]

    if ($null -eq $bodyAction) {
        throw "REGRESSION AUDIT ERROR: $bodyActionName is missing from $UpdateActionName."
    }

    $formValues =
        $bodyAction["inputs"]["formValues"]

    if ($null -eq $formValues) {
        throw "REGRESSION AUDIT ERROR: $bodyActionName has no formValues payload."
    }

    return (
        $formValues |
        Where-Object { $_["FieldName"] -eq $FieldName } |
        Select-Object -First 1
    )
}

$normalReplayProcessStatusField =
    Get-SPHttpUpdateFormValueFromGate `
        $normalReplayPersistence `
        "Update_ERP_Intake_Event_Replay" `
        "ProcessStatus"

$collisionReplayProcessStatusField =
    Get-SPHttpUpdateFormValueFromGate `
        $collisionReplayPersistence `
        "Update_ERP_Intake_Event_Replay_Collision" `
        "ProcessStatus"

$normalReplayRetryStatusField =
    Get-SPHttpUpdateFormValueFromGate `
        $normalReplayPersistence `
        "Update_ERP_Intake_Event_Replay" `
        "RetryStatus"

$collisionReplayRetryStatusField =
    Get-SPHttpUpdateFormValueFromGate `
        $collisionReplayPersistence `
        "Update_ERP_Intake_Event_Replay_Collision" `
        "RetryStatus"

if (
    $null -eq $normalReplayProcessStatusField -or
    $null -eq $collisionReplayProcessStatusField -or
    $null -eq $normalReplayRetryStatusField -or
    $null -eq $collisionReplayRetryStatusField
) {
    throw "REGRESSION: Exact replay persistence payload is missing ProcessStatus or RetryStatus."
}

$normalReplayProcessStatusValue =
    [string]$normalReplayProcessStatusField["FieldValue"]

$collisionReplayProcessStatusValue =
    [string]$collisionReplayProcessStatusField["FieldValue"]

$normalReplayRetryStatusValue =
    [string]$normalReplayRetryStatusField["FieldValue"]

$collisionReplayRetryStatusValue =
    [string]$collisionReplayRetryStatusField["FieldValue"]

if (
    $normalReplayProcessStatusValue -match "REPLAY_NO_CHANGE" -or
    $collisionReplayProcessStatusValue -match "REPLAY_NO_CHANGE"
) {
    throw "REGRESSION: Exact replay writes REPLAY_NO_CHANGE into the persisted ProcessStatus field."
}

if (
    $normalReplayProcessStatusValue -notmatch "Find_ERP_Intake_Event" -or
    $normalReplayProcessStatusValue -notmatch "ProcessStatus" -or
    $collisionReplayProcessStatusValue -notmatch "Find_ERP_Intake_Event_After_Claim" -or
    $collisionReplayProcessStatusValue -notmatch "ProcessStatus" -or
    $normalReplayRetryStatusValue -notmatch "Find_ERP_Intake_Event" -or
    $normalReplayRetryStatusValue -notmatch "RetryStatus" -or
    $collisionReplayRetryStatusValue -notmatch "Find_ERP_Intake_Event_After_Claim" -or
    $collisionReplayRetryStatusValue -notmatch "RetryStatus"
) {
    throw "REGRESSION: Exact replay persistence does not preserve the existing ProcessStatus / RetryStatus."
}

if (-not (Test-ObjectContainsLiteral $replayDecisionAction "ReplayCount")) {
    throw "REGRESSION: Exact replay is not tracked separately from original processing outcome."
}

if (
    -not (Test-ObjectContainsLiteral $replayDecisionAction "Attempt_Create_ERP_Intake_Event_Claim") -or
    -not (Test-ObjectContainsLiteral $replayDecisionAction "Find_ERP_Intake_Event_After_Claim") -or
    -not (Test-ObjectContainsLiteral $replayDecisionAction "Validate_Claim_Row_Identity") -or
    -not (Test-ObjectContainsLiteral $replayDecisionAction "Validate_Claim_Collision_Evidence")
) {
    throw "REGRESSION: Event-claim collision isolation/refetch/validation path is missing."
}

if (
    -not (Test-ObjectContainsLiteral $replayDecisionAction "Process_Refetched_Existing_Event_After_Claim") -or
    -not (Test-ObjectContainsLiteral $replayDecisionAction "Set_Use_Refetched_Event_State_Machine") -or
    -not (Test-ObjectContainsLiteral $replayDecisionAction "Existing_Event_Retryable_Decision_Collision") -or
    -not (Test-ObjectContainsLiteral $replayDecisionAction "Update_ERP_Intake_Event_Replay_Collision") -or
    -not (Test-ObjectContainsLiteral $replayDecisionAction "Update_ERP_Intake_Event_Retry_Collision") -or
    -not (Test-ObjectContainsLiteral $replayDecisionAction "Update_ERP_Intake_Event_Retry_Exhausted_Collision")
) {
    throw "REGRESSION: Collision refetch does not route through the full shared existing-event retry/replay state machine."
}

$collisionEvidenceAction =
    $replayActions["Replay_Event_Decision"]["actions"]["Resolve_ERP_Intake_Event_Claim"]["actions"]["Validate_Claim_Row_Identity"]["actions"]["Claim_Attempt_Clean_Decision"]["else"]["actions"]["Validate_Claim_Collision_Evidence"]

if (
    (Test-ObjectContainsLiteral $collisionEvidenceAction "Existing_Event_Retryable_Decision_Collision") -or
    (Test-ObjectContainsLiteral $collisionEvidenceAction "Retry_Limit_Decision_Collision")
) {
    throw "REGRESSION: Collision state machine is nested inside collision validation. Keep collision validation local and use the generated max-depth/path audit as the authoritative nesting check."
}

$collisionRetryLimitAction =
    $collisionExistingEventActions["Existing_Event_Retryable_Decision_Collision"]["actions"]["Retry_Limit_Decision_Collision"]

if (
    (Test-ObjectContainsLiteral $collisionRetryLimitAction "Update_ERP_Intake_Event_Retry_Collision") -or
    (Test-ObjectContainsLiteral $collisionRetryLimitAction "Update_ERP_Intake_Event_Retry_Exhausted_Collision")
) {
    throw "NESTING REGRESSION: Collision retry REST persistence is still nested inside Retry_Limit_Decision_Collision."
}

if (
    $null -eq $collisionExistingEventActions["Persist_ERP_Intake_Event_Retry_Collision"] -or
    -not (
        Test-ObjectContainsLiteral `
            $collisionExistingEventActions["Persist_ERP_Intake_Event_Retry_Collision"] `
            "Update_ERP_Intake_Event_Retry_Collision"
    )
) {
    throw "REGRESSION: Collision retry persistence was not flattened into the sibling retry-persistence gate."
}

if (
    $null -eq $collisionExistingEventActions["Persist_ERP_Intake_Event_Retry_Exhausted_Collision"] -or
    -not (
        Test-ObjectContainsLiteral `
            $collisionExistingEventActions["Persist_ERP_Intake_Event_Retry_Exhausted_Collision"] `
            "Update_ERP_Intake_Event_Retry_Exhausted_Collision"
    )
) {
    throw "REGRESSION: Collision retry-exhausted persistence was not flattened into the sibling retry-exhausted gate."
}

$collisionActiveReplayBranch =
    $collisionExistingEventActions["Existing_Event_Retryable_Decision_Collision"]["else"]["actions"]["Terminal_Retry_State_Decision_Collision"]["else"]["actions"]["Active_Processing_Decision_Collision"]["else"]["actions"]

if (Test-ObjectContainsLiteral $collisionActiveReplayBranch "Update_ERP_Intake_Event_Replay_Collision") {
    throw "NESTING REGRESSION: Collision replay REST update is nested inside Active_Processing_Decision_Collision."
}

if (
    $null -eq $collisionExistingEventActions["Persist_ERP_Intake_Event_Replay_Collision"] -or
    -not (
        Test-ObjectContainsLiteral `
            $collisionExistingEventActions["Persist_ERP_Intake_Event_Replay_Collision"] `
            "Update_ERP_Intake_Event_Replay_Collision"
    )
) {
    throw "REGRESSION: Collision replay persistence was not flattened into the sibling replay-persistence gate."
}

if (
    (Test-ObjectContainsLiteral $replayDecisionAction "CLAIM_COLLISION_NEEDS_RECONCILIATION") -or
    (Test-ObjectContainsLiteral $replayDecisionAction "NO_WRITE_COLLISION_DEFER_TO_RECONCILIATION")
) {
    throw "REGRESSION: Simplified collision deferral path returned; collision must use the normal existing-event state machine."
}

$catchAction =
    $root["CATCH_Intake_Error"]

if (
    (Test-ObjectContainsLiteral $catchAction "Event Claim Collision Handled") -or
    (Test-ObjectContainsLiteral $catchAction "EXPECTED_EVENT_CLAIM_COLLISION_HANDLED") -or
    (Test-ObjectContainsLiteral $catchAction "Use Refetched Event State Machine")
) {
    throw "REGRESSION: Root CATCH contains a collision-routing/suppression dependency. Collision routing must remain local to Replay_Event_Decision."
}

if (
    $root["CATCH_Intake_Error"]["type"] -ne "Scope" -or
    -not (Test-ObjectContainsLiteral $catchAction "Terminate_Failed")
) {
    throw "REGRESSION: Root CATCH no longer preserves normal terminal handling for real unhandled errors."
}

$intakeErrorPersistenceAction =
    $root["CATCH_Intake_Error"]["actions"]["Persist_Intake_Error_When_Available"]

$intakeErrorPersistenceExpression =
    $intakeErrorPersistenceAction["expression"]

if (
    -not (Test-ObjectContainsLiteral $intakeErrorPersistenceExpression "Replay Detected") -or
    -not (Test-ObjectContainsLiteral $intakeErrorPersistenceExpression "False")
) {
    throw "REPLAY REGRESSION: Root CATCH Intake Log error persistence is not explicitly blocked for exact replay."
}

if (
    -not (Test-ObjectContainsLiteral $intakeErrorPersistenceExpression "ERP Intake Log ID")
) {
    throw "REGRESSION: Root CATCH Intake Log error persistence lost its persistent-row availability guard."
}

foreach ($contract in @(
    $erpProjectsSchemaContract,
    $erpRequisitionsSchemaContract,
    $erpIntakeLogSchemaContract,
    $erpSourceDocumentsSchemaContract
)) {
    foreach ($field in $contract) {
        if (
            [string]::IsNullOrWhiteSpace([string]$field.InternalName) -or
            [string]::IsNullOrWhiteSpace([string]$field.CompatibleType) -or
            [string]::IsNullOrWhiteSpace([string]$field.CreateSupplied) -or
            [string]::IsNullOrWhiteSpace([string]$field.Unique)
        ) {
            throw "SCHEMA REGRESSION: Schema contract contains an incomplete field specification."
        }
    }
}

$intakeTitleContract =
    $erpIntakeLogSchemaContract |
    Where-Object { $_.InternalName -eq "Title" } |
    Select-Object -First 1

if ($null -eq $intakeTitleContract -or $intakeTitleContract.Unique -ne "YES") {
    throw "SCHEMA REGRESSION: ERP Intake Log Title uniqueness contract is missing."
}

$sourceRecordContract =
    $erpSourceDocumentsSchemaContract |
    Where-Object { $_.InternalName -eq "Title" } |
    Select-Object -First 1

if ($null -eq $sourceRecordContract -or $sourceRecordContract.Unique -ne "YES") {
    throw "SCHEMA REGRESSION: ERP Source Documents Title (Source Record Key) uniqueness contract is missing."
}

$projectLookupContract =
    $erpRequisitionsSchemaContract |
    Where-Object { $_.InternalName -eq "Project" } |
    Select-Object -First 1

if (
    $null -eq $projectLookupContract -or
    $projectLookupContract.CompatibleType -ne "Lookup" -or
    $projectLookupContract.LookupTarget -ne "ERP Projects"
) {
    throw "SCHEMA REGRESSION: ERP Requisitions Project lookup contract is missing or invalid."
}

# Unknown/unmapped records must remain eligible for maintenance.
if (
    (Test-ObjectContainsLiteral $commonValidationExpression "Document Family") -or
    (Test-ObjectContainsLiteral $commonValidationExpression "File_Type")
) {
    throw "REGRESSION: Maintenance common validation is still blocking unknown/uncommon records."
}

# Required identity.
if (!($flowJson -match "Source_Record_Key")) {
    throw "REGRESSION: Source Record Key missing."
}

if (!($flowJson -match "Source_Event_Key")) {
    throw "REGRESSION: Source Event Key missing."
}

if (!($flowJson -match "Source_Item_ID")) {
    throw "REGRESSION: Stable SharePoint item ID action missing."
}

$expectedSourceItemIdExpression =
    "@string(coalesce(triggerOutputs()?['body/ID'],triggerOutputs()?['body/ItemId'],''))"

if ($try["Source_Item_ID"].inputs -ne $expectedSourceItemIdExpression) {
    throw "REGRESSION: Source Item ID is not normalized to string."
}

if (
    $try["Source_Link"].inputs -ne $sourceLinkExpression -or
    (Test-ObjectContainsLiteral $sourceLinkExpression "DispForm.aspx") -or
    -not (Test-ObjectContainsLiteral $sourceLinkExpression "SOURCE_FILE_GUID_NOT_RESOLVED") -or
    $try["Source_Link"].runAfter.Keys -notcontains "Source_File_GUID" -or
    $try["Resolve_Source_File_Identity"].actions["Read_Source_File_Identity"].inputs.parameters["parameters/method"] -ne "GET" -or
    -not (Test-ObjectContainsLiteral $try["Source_Link_GUID_Candidate"].inputs "outputs('Source_Unique_ID')") -or
    -not (Test-ObjectContainsLiteral $try["Source_Link_GUID_Candidate"].inputs "Source_Link_GUID_From_Raw_Link") -or
    (Test-ObjectContainsLiteral $catchAction "triggerOutputs()?['body/{Link}']")
) {
    throw "REGRESSION: Source-document links must open the verified file, never its display form."
}

if (!($flowJson -match "SI_PROJECTS\|600000_PROJECTS\|")) {
    throw "REGRESSION: Stable record-key scope missing."
}

if ($flowJson -match "concat\('SI_PROJECTS\|',outputs\('Source_Unique_ID'\)\)") {
    throw "REGRESSION: Old UniqueId/path-based record key returned."
}

# Context + classification regression.
if (!($flowJson -match "Project_Folder_Candidate")) {
    throw "REGRESSION: Project folder context missing."
}

if (!($flowJson -match "600000 projects/")) {
    throw "REGRESSION: Library-qualified project path handling missing."
}

if (!($flowJson -match "Project_Number_From_Folder")) {
    throw "REGRESSION: Project-folder project number missing."
}

if (!($flowJson -match "Transaction_PR_Context_Present")) {
    throw "REGRESSION: Embedded PR-folder handling missing."
}

if (!($flowJson -match "Requisition_Number_Candidate")) {
    throw "REGRESSION: Conservative requisition-number candidate missing."
}

if (!($flowJson -match "Global_Document_Classifier")) {
    throw "REGRESSION: v1.0.7A global classifier missing."
}

if ($flowJson -match "Document_Classification_Router") {
    throw "ACTION COUNT REGRESSION: Legacy duplicated functional-area classifier returned."
}

if ($flowJson -match "General_Fallback_Classifier") {
    throw "ACTION COUNT REGRESSION: Legacy duplicated fallback classifier returned."
}

if ($flowJson -match '"not"\s*:') {
    throw "REGRESSION: Risky NOT condition-object structure exists."
}

if ($flowJson -match '"-sat"' -or $flowJson -match '"_sat"') {
    throw "REGRESSION: Unsafe SAT prefix matcher exists."
}

if ($flowJson -match '"-fat"' -or $flowJson -match '"_fat"') {
    throw "REGRESSION: Unsafe FAT prefix matcher exists."
}

if (!($flowJson -match "Source_File_Name_Tokens")) {
    throw "REGRESSION: Bounded filename-token system missing."
}

$requiredClassificationFamilies = @(
    "TBE",
    "TRANSMITTAL",
    "DATASHEET",
    "MANUAL_IOM",
    "TEST_FAT_SAT",
    "DRAWING",
    "CERTIFICATE_COMPLIANCE",
    "COMPARISON_EVALUATION",
    "PROCUREMENT_STATUS_PROGRESS"
)

foreach ($family in $requiredClassificationFamilies) {
    if (!($flowJson -match [regex]::Escape($family))) {
        throw "REGRESSION: Required classification family '$family' missing."
    }
}

# v1.0.7A maintenance writer must be idempotent at project/requisition level.
$requiredMaintenanceActions = @(
    "Identity_Validation_Gate",
    "Find_ERP_Intake_Event",
    "Send_Create_ERP_Intake_Event_Request",
    "Attempt_Create_ERP_Intake_Event_Claim",
    "Find_ERP_Intake_Event_After_Claim",
    "Validate_Claim_Row_Identity",
    "Validate_Claim_Collision_Evidence",
    "Existing_Event_Retryable_Decision_Collision",
    "Persist_ERP_Intake_Event_Retry_Collision",
    "Update_ERP_Intake_Event_Retry_Collision",
    "Persist_ERP_Intake_Event_Retry_Exhausted_Collision",
    "Update_ERP_Intake_Event_Retry_Exhausted_Collision",
    "Persist_ERP_Intake_Event_Replay_Collision",
    "Update_ERP_Intake_Event_Replay_Collision",
    "Persist_ERP_Intake_Event_Retry",
    "Persist_ERP_Intake_Event_Retry_Exhausted",
    "Persist_ERP_Intake_Event_Replay",
    "Update_ERP_Intake_Event_Replay",
    "Update_ERP_Intake_Event_Success",
    "Find_ERP_Project",
    "Project_Maintenance_Upsert",
    "Create_ERP_Project_Index",
    "Find_ERP_Project_After_Create",
    "Validate_ERP_Project_After_Create",
    "Update_ERP_Project_After_Create_Claim",
    "Update_ERP_Project_Index",
    "Find_ERP_Source_Document",
    "Source_Document_Maintenance_Upsert",
    "Create_ERP_Source_Document_Index",
    "Find_ERP_Source_Document_After_Create",
    "Validate_ERP_Source_Document_After_Create",
    "Source_Document_Event_Order_Gate",
    "Source_Document_Same_Event_Decision",
    "Source_Document_Same_Event_No_Write",
    "Source_Document_Same_Event_Error_Clear_Gate",
    "Update_ERP_Source_Document_Same_Event_Clear",
    "Source_Document_Same_Event_Clear_Record",
    "Source_Document_Superseded_No_Write",
    "Update_ERP_Source_Document_Monotonic_Newer",
    "Find_ERP_Requisition",
    "Requisition_Maintenance_Upsert",
    "Create_ERP_Requisition_Index",
    "Find_ERP_Requisition_After_Create",
    "Validate_ERP_Requisition_After_Create",
    "Update_ERP_Requisition_After_Create_Claim",
    "Update_ERP_Requisition_Index"
)

foreach ($actionName in $requiredMaintenanceActions) {
    if (!($flowJson -match [regex]::Escape($actionName))) {
        throw "REGRESSION: Required maintenance action '$actionName' missing."
    }
}

# Cross-flow maintenance identity must be backed by live SharePoint uniqueness.
$projectNumberContract =
    $erpProjectsSchemaContract |
    Where-Object { $_.InternalName -eq "ProjectNumber" } |
    Select-Object -First 1

$requisitionTitleContract =
    $erpRequisitionsSchemaContract |
    Where-Object { $_.InternalName -eq "Title" } |
    Select-Object -First 1

$sourceRecordKeyContract =
    $erpSourceDocumentsSchemaContract |
    Where-Object { $_.InternalName -eq "Title" } |
    Select-Object -First 1

if ($projectNumberContract.Unique -ne "YES") {
    throw "IDEMPOTENCY REGRESSION: ERP Projects ProjectNumber is not declared unique."
}

if ($requisitionTitleContract.Unique -ne "YES") {
    throw "IDEMPOTENCY REGRESSION: ERP Requisitions Title is not declared unique under the current requisition identity contract."
}

if ($sourceRecordKeyContract.Unique -ne "YES") {
    throw "IDEMPOTENCY REGRESSION: ERP Source Documents Title (Source Record Key) is not declared unique."
}

$projectPatchParameters =
    $maintenanceActions["Project_Maintenance_Upsert"]["else"]["actions"]["Update_ERP_Project_Index"]["inputs"]["parameters"]

if (-not $projectPatchParameters.Contains("item/ProjectNumber")) {
    throw "REGRESSION: Update_ERP_Project_Index is missing required item/ProjectNumber."
}

if (-not $projectPatchParameters.Contains("item/Title")) {
    throw "REGRESSION: Update_ERP_Project_Index is missing item/Title preservation."
}

$requisitionPatchParameters =
    $prMaintenanceActions["Requisition_Maintenance_Upsert"]["else"]["actions"]["Update_ERP_Requisition_Index"]["inputs"]["parameters"]

if (-not $requisitionPatchParameters.Contains("item/Title")) {
    throw "REGRESSION: Update_ERP_Requisition_Index is missing required item/Title."
}


# v1.0.7A: ERP Source Documents retain ONE shared event-order gate; same-event ERROR recovery is narrowly permitted.
$sourceDocumentResolver =
    $maintenanceActions["Source_Document_Maintenance_Upsert"]

$sourceDocumentOrderGate =
    $maintenanceActions["Source_Document_Event_Order_Gate"]

# Neither resolution path is allowed to update ERP Source Documents.
if (
    (Test-ObjectContainsLiteral $sourceDocumentResolver "Update_ERP_Source_Document_After_Create_Claim") -or
    (Test-ObjectContainsLiteral $sourceDocumentResolver "Update_ERP_Source_Document_Index") -or
    (Test-ObjectContainsLiteral $sourceDocumentResolver "Update_ERP_Source_Document_Monotonic_Newer")
) {
    throw "MONOTONICITY REGRESSION: A Source Document resolution path bypasses the shared event-order gate."
}

# BOTH paths must snapshot the persisted ordering state.
$requiredSourceDocumentSnapshots =
    @(
        "Snapshot_Source_Document_Modified_After_Create_Claim",
        "Snapshot_Source_Document_Event_Key_After_Create_Claim",
        "Snapshot_Source_Document_Attention_After_Create_Claim",
        "Snapshot_Source_Document_Review_After_Create_Claim",
        "Snapshot_Source_Document_Modified_Existing",
        "Snapshot_Source_Document_Event_Key_Existing",
        "Snapshot_Source_Document_Attention_Existing",
        "Snapshot_Source_Document_Review_Existing"
    )

foreach ($snapshotAction in $requiredSourceDocumentSnapshots) {
    if (-not (Test-ObjectContainsLiteral $sourceDocumentResolver $snapshotAction)) {
        throw "MONOTONICITY REGRESSION: Source Document resolver is missing snapshot action '$snapshotAction'."
    }
}

# Shared gate must compare persisted vs incoming SourceModified using ticks().
if (
    -not (Test-ObjectContainsLiteral $sourceDocumentOrderGate "Persisted Source Document Modified") -or
    -not (Test-ObjectContainsLiteral $sourceDocumentOrderGate "Source_Modified") -or
    -not (Test-ObjectContainsLiteral $sourceDocumentOrderGate "ticks")
) {
    throw "MONOTONICITY REGRESSION: Shared Source Document gate is not comparing canonical SourceModified ordering."
}

$newerSourceDocumentUpdate =
    $sourceDocumentOrderGate["actions"]["Update_ERP_Source_Document_Monotonic_Newer"]

if (
    -not (Test-ObjectContainsLiteral $newerSourceDocumentUpdate "SourceEventKey") -or
    -not (Test-ObjectContainsLiteral $newerSourceDocumentUpdate "SourceModified") -or
    -not (Test-ObjectContainsLiteral $newerSourceDocumentUpdate "AttentionStatus") -or
    -not (Test-ObjectContainsLiteral $newerSourceDocumentUpdate "UPDATED") -or
    -not (Test-ObjectContainsLiteral $newerSourceDocumentUpdate "ReviewState") -or
    -not (Test-ObjectContainsLiteral $newerSourceDocumentUpdate "UNRESOLVED")
) {
    throw "MONOTONICITY REGRESSION: Newer Source Document event does not perform the required UPDATED / UNRESOLVED registry update."
}

$sameEventDecision =
    $sourceDocumentOrderGate["else"]["actions"]["Source_Document_Same_Event_Decision"]

$sameEventNoWrite =
    $sameEventDecision["actions"]["Source_Document_Same_Event_No_Write"]

if (
    -not (Test-ObjectContainsLiteral $sameEventNoWrite "SAME_EVENT_NO_WRITE") -or
    -not (Test-ObjectContainsLiteral $sameEventNoWrite "Persisted Source Document Attention Status") -or
    -not (Test-ObjectContainsLiteral $sameEventNoWrite "Persisted Source Document Review State")
) {
    throw "v1.0.7A REGRESSION: SAME-event branch does not preserve persisted attention/review state."
}

if (
    (Test-ObjectContainsLiteral $sameEventDecision "Source_Document_Same_Event_Error_Recovery_Decision") -or
    (Test-ObjectContainsLiteral $sameEventDecision "Update_ERP_Source_Document_Same_Event_Clear")
) {
    throw "v1.0.7A NESTING REGRESSION: stale-ERROR recovery was nested back inside the SAME-event order branch."
}

$sameEventClearGate =
    $maintenanceActions["Source_Document_Same_Event_Error_Clear_Gate"]

if ($null -eq $sameEventClearGate) {
    throw "v1.0.7A REGRESSION: maintenance-level SAME-event stale-ERROR clear gate is missing."
}

if (
    -not (Test-ObjectContainsLiteral $sameEventClearGate "Source Document Event Relation") -or
    -not (Test-ObjectContainsLiteral $sameEventClearGate "SAME") -or
    -not (Test-ObjectContainsLiteral $sameEventClearGate "Persisted Source Document Attention Status") -or
    -not (Test-ObjectContainsLiteral $sameEventClearGate "ERROR")
) {
    throw "v1.0.7A REGRESSION: SAME-event clear gate is not restricted to relation SAME + persisted ERROR."
}

$sameEventClearUpdate =
    $sameEventClearGate["actions"]["Update_ERP_Source_Document_Same_Event_Clear"]

if (
    -not (Test-ObjectContainsLiteral $sameEventClearUpdate "AttentionStatus") -or
    -not (Test-ObjectContainsLiteral $sameEventClearUpdate "UPDATED") -or
    -not (Test-ObjectContainsLiteral $sameEventClearUpdate "Persisted Source Document Review State") -or
    -not (Test-ObjectContainsLiteral $sameEventClearUpdate "REVIEWED")
) {
    throw "v1.0.7A REGRESSION: successful SAME-event retry does not clear ERROR while preserving REVIEWED."
}

if (
    (Test-ObjectContainsLiteral $sameEventClearUpdate "SourceEventKey") -or
    (Test-ObjectContainsLiteral $sameEventClearUpdate "SourceModified") -or
    (Test-ObjectContainsLiteral $sameEventClearUpdate "SourceVersion") -or
    (Test-ObjectContainsLiteral $sameEventClearUpdate "DocumentFamily") -or
    (Test-ObjectContainsLiteral $sameEventClearUpdate "ClassificationReason") -or
    (Test-ObjectContainsLiteral $sameEventClearUpdate "SourceDocumentURL") -or
    (Test-ObjectContainsLiteral $sameEventClearUpdate "SourceProjectURL") -or
    (Test-ObjectContainsLiteral $sameEventClearUpdate "SourcePath")
) {
    throw "v1.0.7A REGRESSION: SAME-event clear gate can overwrite source identity/order/classification/location state."
}

if (
    $null -eq $maintenanceActions["PR_Maintenance_Router"]["runAfter"]["Source_Document_Same_Event_Error_Clear_Gate"]
) {
    throw "v1.0.7A REGRESSION: PR maintenance does not wait for the maintenance-level SAME-event clear gate."
}

$supersededBranch =
    $sourceDocumentOrderGate["else"]["actions"]["Source_Document_Same_Event_Decision"]["else"]["actions"]

if (Test-ObjectContainsLiteral $supersededBranch "Update_ERP_Source_Document") {
    throw "MONOTONICITY REGRESSION: SUPERSEDED_NO_WRITE branch contains a Source Document update."
}

if (
    -not (Test-ObjectContainsLiteral $supersededBranch "SUPERSEDED_NO_WRITE") -or
    -not (Test-ObjectContainsLiteral $supersededBranch "registryWritePerformed")
) {
    throw "MONOTONICITY REGRESSION: Stale Source Document event is not explicitly marked SUPERSEDED_NO_WRITE."
}

$stage09LiveDisposition =
    $process["Stage_09_Set_Final_Live_Status"]

if (-not (Test-ObjectContainsLiteral $stage09LiveDisposition "SUPERSEDED_NO_WRITE")) {
    throw "MONOTONICITY REGRESSION: Final live disposition overwrites SUPERSEDED_NO_WRITE."
}

$prMaintenanceRouter =
    $maintenanceActions["PR_Maintenance_Router"]

if (-not (Test-ObjectContainsLiteral $prMaintenanceRouter "SUPERSEDED_NO_WRITE")) {
    throw "MONOTONICITY REGRESSION: Superseded source events can still reach ERP Requisition maintenance."
}

$sourceDocumentErrorPersistence =
    $root["CATCH_Intake_Error"]["actions"]["Persist_Source_Document_Error_When_Available"]

if (-not (Test-ObjectContainsLiteral $sourceDocumentErrorPersistence "Source Document Event Relation")) {
    throw "v1.0.7A REGRESSION: Source Document error persistence has no event-relation guard."
}

if (
    -not (Test-ObjectContainsLiteral $sourceDocumentErrorPersistence "NEWER") -or
    -not (Test-ObjectContainsLiteral $sourceDocumentErrorPersistence "SAME")
) {
    throw "v1.0.7A REGRESSION: Source Document error persistence is not explicitly allow-listed to NEWER / SAME."
}

if (
    (Test-ObjectContainsLiteral $sourceDocumentErrorPersistence "not(equals(variables('Source Document Event Relation'),'SUPERSEDED'))") -or
    (Test-ObjectContainsLiteral $sourceDocumentErrorPersistence "NOT_EVALUATED")
) {
    throw "v1.0.7A REGRESSION: Source Document error persistence still accepts an unknown/not-evaluated event relation."
}

if (
    (Test-ObjectContainsLiteral $sourceDocumentErrorPersistence "SourceEventKey") -or
    (Test-ObjectContainsLiteral $sourceDocumentErrorPersistence "SourceModified") -or
    (Test-ObjectContainsLiteral $sourceDocumentErrorPersistence "SourceVersion") -or
    (Test-ObjectContainsLiteral $sourceDocumentErrorPersistence "SourceDocumentURL") -or
    (Test-ObjectContainsLiteral $sourceDocumentErrorPersistence "SourceProjectURL") -or
    (Test-ObjectContainsLiteral $sourceDocumentErrorPersistence "SourcePath")
) {
    throw "MONOTONICITY REGRESSION: Source Document error persistence can overwrite source-event identity or source-location state."
}

if (
    -not (Test-ObjectContainsLiteral $sourceDocumentErrorPersistence "Persisted Source Document Review State") -or
    -not (Test-ObjectContainsLiteral $sourceDocumentErrorPersistence "REVIEWED")
) {
    throw "MONOTONICITY REGRESSION: Same-event error persistence can reset an existing REVIEWED state."
}

if (!($flowJson -match [regex]::Escape($erpSourceDocumentsListId))) {
    throw "REGRESSION: ERP Source Documents registry target missing."
}

$projectCreateParameters =
    $maintenanceActions["Project_Maintenance_Upsert"]["actions"]["Create_ERP_Project_Index"]["inputs"]["parameters"]

$projectUpdateParameters =
    $maintenanceActions["Project_Maintenance_Upsert"]["else"]["actions"]["Update_ERP_Project_Index"]["inputs"]["parameters"]

if (-not $projectCreateParameters.Contains("item/$erpProjectsSourceProjectUrlField")) {
    throw "REGRESSION: ERP Project create does not use the verified Source Project URL internal field."
}

if (-not $projectUpdateParameters.Contains("item/$erpProjectsSourceProjectUrlField")) {
    throw "REGRESSION: ERP Project update does not use the verified Source Project URL internal field."
}

if (!($flowJson -match [regex]::Escape($erpProjectsListId))) {
    throw "REGRESSION: ERP Projects list target missing."
}

if (!($flowJson -match [regex]::Escape($erpRequisitionsListId))) {
    throw "REGRESSION: ERP Requisitions list target missing."
}


if (!($flowJson -match "SourceProjectURL")) {
    throw "REGRESSION: ERP Projects Source Project URL persistence missing."
}

if (!($flowJson -match "SourceDocumentURL")) {
    throw "REGRESSION: Source Document URL persistence missing."
}

if (!($flowJson -match "LastSourceSync")) {
    throw "REGRESSION: Last Source Sync persistence missing."
}

# Material Demand handling is completely out of scope for v1.0.7A.
if (
    $flowJson -match "Find_Existing_Demand_Lines" -or
    $flowJson -match "Refresh_Existing_Demand_Line_Links" -or
    $flowJson -match "Update_Existing_Demand_Line_Source" -or
    $flowJson -match "Create_ERP_Material_Demand_Line"
) {
    throw "SAFETY FAILURE: v1.0.7A contains Material Demand processing without a real PR/material processor."
}

# Persistent intake/replay must now be real and explicit.
if (!($flowJson -match "Find_ERP_Intake_Event")) {
    throw "REGRESSION: Persistent intake-log event lookup missing."
}

if (!($flowJson -match "Send_Create_ERP_Intake_Event_Request")) {
    throw "REGRESSION: Persistent intake-log event claim request missing."
}

# v1.0.7A: collision classification must inspect the actual HTTP request action,
# not the enclosing claim Scope. Structural object inspection is used here.
$requestStatusReference =
    "actions('Send_Create_ERP_Intake_Event_Request')?['status']"

$claimScopeStatusReference =
    "actions('Attempt_Create_ERP_Intake_Event_Claim')?['status']"

$claimCleanDecisionExpression =
    $replayActions["Replay_Event_Decision"]["actions"]["Resolve_ERP_Intake_Event_Claim"]["actions"]["Validate_Claim_Row_Identity"]["actions"]["Claim_Attempt_Clean_Decision"]["expression"]

if ($null -eq $claimCleanDecisionExpression) {
    throw "REGRESSION AUDIT ERROR: Claim_Attempt_Clean_Decision expression is missing."
}

if (
    -not (
        Test-ObjectContainsLiteral `
            $claimCleanDecisionExpression `
            $requestStatusReference
    )
) {
    throw "REGRESSION: Clean-claim decision does not inspect Send_Create_ERP_Intake_Event_Request status."
}

if (
    Test-ObjectContainsLiteral `
        $claimCleanDecisionExpression `
        $claimScopeStatusReference
) {
    throw "REGRESSION: Clean-claim decision still depends on enclosing claim Scope status."
}

$claimCollisionValidationExpression =
    $replayActions["Replay_Event_Decision"]["actions"]["Resolve_ERP_Intake_Event_Claim"]["actions"]["Validate_Claim_Row_Identity"]["actions"]["Claim_Attempt_Clean_Decision"]["else"]["actions"]["Validate_Claim_Collision_Evidence"]["expression"]

if ($null -eq $claimCollisionValidationExpression) {
    throw "REGRESSION AUDIT ERROR: Validate_Claim_Collision_Evidence expression is missing."
}

if (
    -not (
        Test-ObjectContainsLiteral `
            $claimCollisionValidationExpression `
            $requestStatusReference
    )
) {
    throw "REGRESSION: Collision evidence does not inspect Send_Create_ERP_Intake_Event_Request status."
}

if (
    Test-ObjectContainsLiteral `
        $claimCollisionValidationExpression `
        $claimScopeStatusReference
) {
    throw "REGRESSION: Collision evidence still depends on enclosing claim Scope status."
}

# The enclosing Resolve scope may legitimately carry the claim Scope status in
# DIAGNOSTIC Compose actions. That is not collision classification logic.
# Therefore classification assertions are intentionally scoped to the two
# decision expressions above rather than the entire Resolve scope JSON.

if (
    $flowJson -notmatch "Resolve_ERP_Intake_Event_Claim" -or
    $flowJson -notmatch "Validate_Claim_Row_Identity" -or
    $flowJson -notmatch "Validate_Claim_Collision_Evidence"
) {
    throw "REGRESSION: Persistent intake-log event claim validation/state-resolution path missing."
}

if (!($flowJson -match "Update_ERP_Intake_Event_Replay")) {
    throw "REGRESSION: Exact-event replay persistence missing."
}

if (!($flowJson -match "Update_ERP_Intake_Event_Success")) {
    throw "REGRESSION: Persistent intake success update missing."
}

if (!($flowJson -match "Update_ERP_Intake_Event_Error")) {
    throw "REGRESSION: Persistent intake error update missing."
}


$errorPatchScope =
    $root["CATCH_Intake_Error"]["actions"]["Persist_Intake_Error_When_Available"]["actions"]["Update_ERP_Intake_Event_Error"]

$errorPatchBody =
    $errorPatchScope["actions"]["Build_Update_ERP_Intake_Event_Error_Body"]["inputs"]

if (-not (Test-ObjectContainsLiteral $errorPatchBody "Title")) {
    throw "REGRESSION: Intake error update is missing Title."
}

if (-not (Test-ObjectContainsLiteral $errorPatchBody "SourceRecordKey")) {
    throw "REGRESSION: Intake error update is missing SourceRecordKey."
}

if (Test-ObjectContainsLiteral $errorPatchBody "SourceEventKey") {
    throw "SCHEMA REGRESSION: ERP Intake Log incorrectly writes nonexistent internal field SourceEventKey."
}

if (-not (Test-ObjectContainsLiteral $errorPatchBody "Source_Event_Key")) {
    throw "REGRESSION: Intake error Title no longer preserves SourceEventKey identity."
}

if (Test-ObjectContainsLiteral $errorPatchBody "LastError") {
    throw "SCHEMA REGRESSION: Intake error update reintroduced LastError."
}

if (Test-ObjectContainsLiteral $errorPatchBody "RetryCount") {
    throw "REGRESSION: Catch path overwrites RetryCount; RetryCount must mean retries after the initial attempt."
}

if (
    -not (Test-ObjectContainsLiteral $errorPatchBody "RETRY_EXHAUSTED") -or
    -not (Test-ObjectContainsLiteral $errorPatchBody "RETRY_REQUIRED")
) {
    throw "REGRESSION: Catch path does not enforce bounded retry terminal state."
}

if (!($flowJson -match "Update_ERP_Source_Document_Error")) {
    throw "REGRESSION: Source document ERROR attention persistence missing."
}

if (!($flowJson -match '"persistentReplayProtection"\s*:\s*true')) {
    throw "REGRESSION: Persistent replay protection is not marked available."
}

if (!($flowJson -match '"persistentAuditStoreAvailable"\s*:\s*true')) {
    throw "REGRESSION: Persistent audit store is not marked available."
}

if (!($flowJson -match [regex]::Escape($erpIntakeLogListId))) {
    throw "REGRESSION: ERP Intake Log target missing."
}

$intakeFindFilter =
    $replayActions["Find_ERP_Intake_Event"]["inputs"]["parameters"]['$filter']

if ($intakeFindFilter -notmatch "^Title eq ") {
    throw "SCHEMA REGRESSION: Find_ERP_Intake_Event is not filtering ERP Intake Log by internal field Title."
}

$intakeFindAfterClaimFilter =
    $replayActions["Replay_Event_Decision"]["actions"]["Find_ERP_Intake_Event_After_Claim"]["inputs"]["parameters"]['$filter']

if ($intakeFindAfterClaimFilter -notmatch "^Title eq ") {
    throw "SCHEMA REGRESSION: post-claim ERP Intake Log lookup is not using internal field Title."
}


# Newly-created lists must use schema-independent HttpRequest writes.
if ($flowJson -match '"item/SourceEventKey"') {
    throw "IMPORT SAFETY FAILURE: Schema-bound item/SourceEventKey parameter remains in the package."
}

if ($flowJson -notmatch '"operationId"\s*:\s*"HttpRequest"') {
    throw "IMPORT SAFETY FAILURE: SharePoint HttpRequest write path for new lists is missing."
}

$intakeCreateOperation =
    $replayActions["Replay_Event_Decision"]["actions"]["Attempt_Create_ERP_Intake_Event_Claim"]["actions"]["Send_Create_ERP_Intake_Event_Request"]["inputs"]["host"]["operationId"]

if ($intakeCreateOperation -ne "HttpRequest") {
    throw "IMPORT SAFETY FAILURE: ERP Intake Log event claim is not using HttpRequest."
}

$intakeCreateBody =
    $replayActions["Replay_Event_Decision"]["actions"]["Attempt_Create_ERP_Intake_Event_Claim"]["actions"]["Build_Create_ERP_Intake_Event_Body"]["inputs"]

$intakeCreateFormValues =
    @($intakeCreateBody["formValues"])

if (
    $null -ne (
        $intakeCreateFormValues |
        Where-Object { $_["FieldName"] -eq "SourceEventKey" } |
        Select-Object -First 1
    )
) {
    throw "SCHEMA REGRESSION: ERP Intake Log create still writes nonexistent internal field SourceEventKey."
}

if (
    $null -eq (
        $intakeCreateFormValues |
        Where-Object { $_["FieldName"] -eq "Title" } |
        Select-Object -First 1
    )
) {
    throw "SCHEMA REGRESSION: ERP Intake Log create is missing internal event-key field Title."
}

$intakeCreateDateFields = @(
    $intakeCreateFormValues |
    Where-Object { $_["FieldName"] -in @("FirstSeen", "LastSeen", "LastSourceSync") }
)

if (
    $intakeCreateDateFields.Count -ne 3 -or
    @($intakeCreateDateFields | Where-Object {
        $_["FieldValue"] -notmatch "^@formatDateTime\(convertTimeZone\(" -or
        $_["FieldValue"] -notmatch "Central Standard Time" -or
        $_["FieldValue"] -notmatch "M/d/yyyy h:mm tt" -or
        $_["FieldValue"] -match "M/d/yyyy h:mm:ss tt"
    }).Count -gt 0
) {
    throw "SCHEMA REGRESSION: ERP Intake Log create date fields must use site-local date/time values."
}

if (
    Test-ObjectContainsLiteral `
        $intakeCreateBody `
        '@{'
) {
    throw "IMPORT SAFETY FAILURE: Inline template interpolation remains inside the Intake Log REST body."
}

if (
    -not (
        Test-ObjectContainsLiteral `
            $intakeCreateBody `
            '@string(outputs('
    )
) {
    throw "IMPORT SAFETY FAILURE: Intake Log REST body does not use full Power Automate expressions."
}

$intakeCreateRequestBodyExpression =
    $replayActions["Replay_Event_Decision"]["actions"]["Attempt_Create_ERP_Intake_Event_Claim"]["actions"]["Send_Create_ERP_Intake_Event_Request"]["inputs"]["parameters"]["parameters/body"]

$sourceDocumentCreateRequestBodyExpression =
    $maintenanceActions["Source_Document_Maintenance_Upsert"]["actions"]["Create_ERP_Source_Document_Index"]["actions"]["Send_Create_ERP_Source_Document_Index_Request"]["inputs"]["parameters"]["parameters/body"]

$intakeUpdateRequestBodyExpression =
    $normalReplayPersistence["actions"]["Update_ERP_Intake_Event_Replay"]["actions"]["Send_Update_ERP_Intake_Event_Replay_Request"]["inputs"]["parameters"]["parameters/body"]

if (
    $intakeCreateRequestBodyExpression -ne "@string(coalesce(json(string(outputs('Build_Create_ERP_Intake_Event_Body')))?['inputs'],outputs('Build_Create_ERP_Intake_Event_Body')))" -or
    $sourceDocumentCreateRequestBodyExpression -ne "@string(coalesce(json(string(outputs('Build_Create_ERP_Source_Document_Index_Body')))?['inputs'],outputs('Build_Create_ERP_Source_Document_Index_Body')))" -or
    $intakeUpdateRequestBodyExpression -ne "@string(coalesce(json(string(outputs('Build_Update_ERP_Intake_Event_Replay_Body')))?['inputs'],outputs('Build_Update_ERP_Intake_Event_Replay_Body')))"
) {
    throw "IMPORT SAFETY FAILURE: SharePoint REST body must unwrap a Compose envelope when present and otherwise serialize its output directly."
}

if ($flowJson -match '"FieldName"\s*:\s*"LastError"') {
    throw "SCHEMA REGRESSION: v1.0.7A reintroduced the nonexistent ERP Intake Log field LastError."
}

$claimInspectRunAfter =
    $replayActions["Replay_Event_Decision"]["actions"]["Attempt_Create_ERP_Intake_Event_Claim"]["actions"]["Inspect_Create_ERP_Intake_Event_Field_Errors"]["runAfter"]["Send_Create_ERP_Intake_Event_Request"]

if (
    $claimInspectRunAfter -notcontains "Succeeded" -or
    $claimInspectRunAfter -notcontains "Failed" -or
    $claimInspectRunAfter -notcontains "TimedOut"
) {
    throw "REGRESSION: Event-claim attempt does not inspect SharePoint response after success/failure/timeout."
}

$postClaimFindRunAfter =
    $replayActions["Replay_Event_Decision"]["actions"]["Find_ERP_Intake_Event_After_Claim"]["runAfter"]["Attempt_Create_ERP_Intake_Event_Claim"]

if (
    $postClaimFindRunAfter -notcontains "Succeeded" -or
    $postClaimFindRunAfter -notcontains "Failed" -or
    $postClaimFindRunAfter -notcontains "TimedOut"
) {
    throw "REGRESSION: Post-claim refetch does not locally handle claim-scope failure/timeout."
}

# Shared maintenance-layer create claims must recover expected races locally.
$projectPostCreateRunAfter =
    $maintenanceActions["Project_Maintenance_Upsert"]["actions"]["Find_ERP_Project_After_Create"]["runAfter"]["Create_ERP_Project_Index"]

if (
    $projectPostCreateRunAfter -notcontains "Succeeded" -or
    $projectPostCreateRunAfter -notcontains "Failed" -or
    $projectPostCreateRunAfter -notcontains "TimedOut"
) {
    throw "IDEMPOTENCY REGRESSION: ERP Project post-create refetch does not handle success/failure/timeout."
}

$sourceDocumentPostCreateRunAfter =
    $maintenanceActions["Source_Document_Maintenance_Upsert"]["actions"]["Find_ERP_Source_Document_After_Create"]["runAfter"]["Create_ERP_Source_Document_Index"]

if (
    $sourceDocumentPostCreateRunAfter -notcontains "Succeeded" -or
    $sourceDocumentPostCreateRunAfter -notcontains "Failed" -or
    $sourceDocumentPostCreateRunAfter -notcontains "TimedOut"
) {
    throw "IDEMPOTENCY REGRESSION: ERP Source Document post-create refetch does not handle success/failure/timeout."
}

$requisitionPostCreateRunAfter =
    $prMaintenanceActions["Requisition_Maintenance_Upsert"]["actions"]["Find_ERP_Requisition_After_Create"]["runAfter"]["Create_ERP_Requisition_Index"]

if (
    $requisitionPostCreateRunAfter -notcontains "Succeeded" -or
    $requisitionPostCreateRunAfter -notcontains "Failed" -or
    $requisitionPostCreateRunAfter -notcontains "TimedOut"
) {
    throw "IDEMPOTENCY REGRESSION: ERP Requisition post-create refetch does not handle success/failure/timeout."
}

$projectCreateValidation =
    $maintenanceActions["Project_Maintenance_Upsert"]["actions"]["Validate_ERP_Project_After_Create"]

if (
    -not (Test-ObjectContainsLiteral $projectCreateValidation "ProjectNumber") -or
    -not (Test-ObjectContainsLiteral $projectCreateValidation "Project Number Candidate") -or
    -not (Test-ObjectContainsLiteral $projectCreateValidation "Fail_ERP_Project_Create_Claim")
) {
    throw "IDEMPOTENCY REGRESSION: ERP Project create/collision refetch is not identity-validated."
}

$sourceDocumentCreateValidation =
    $maintenanceActions["Source_Document_Maintenance_Upsert"]["actions"]["Validate_ERP_Source_Document_After_Create"]

if (
    -not (Test-ObjectContainsLiteral $sourceDocumentCreateValidation "Title") -or
    -not (Test-ObjectContainsLiteral $sourceDocumentCreateValidation "Source_Record_Key") -or
    -not (Test-ObjectContainsLiteral $sourceDocumentCreateValidation "Fail_ERP_Source_Document_Create_Claim")
) {
    throw "IDEMPOTENCY REGRESSION: ERP Source Document create/collision refetch is not identity-validated."
}

$requisitionCreateValidation =
    $prMaintenanceActions["Requisition_Maintenance_Upsert"]["actions"]["Validate_ERP_Requisition_After_Create"]

if (
    -not (Test-ObjectContainsLiteral $requisitionCreateValidation "Title") -or
    -not (Test-ObjectContainsLiteral $requisitionCreateValidation "Requisition_Number_Candidate") -or
    -not (Test-ObjectContainsLiteral $requisitionCreateValidation "Fail_ERP_Requisition_Create_Claim")
) {
    throw "IDEMPOTENCY REGRESSION: ERP Requisition create/collision refetch is not identity-validated."
}

$sourceDocumentCreateScope =
    $maintenanceActions["Source_Document_Maintenance_Upsert"]["actions"]["Create_ERP_Source_Document_Index"]

$sourceDocumentCreateOperation =
    $sourceDocumentCreateScope["actions"]["Send_Create_ERP_Source_Document_Index_Request"]["inputs"]["host"]["operationId"]

if ($sourceDocumentCreateOperation -ne "HttpRequest") {
    throw "IMPORT SAFETY FAILURE: ERP Source Documents create is not using HttpRequest."
}

$sourceDocumentCreateBody =
    $sourceDocumentCreateScope["actions"]["Build_Create_ERP_Source_Document_Index_Body"]["inputs"]

if (
    Test-ObjectContainsLiteral `
        $sourceDocumentCreateBody `
        '@{'
) {
    throw "IMPORT SAFETY FAILURE: Inline template interpolation remains inside the Source Documents REST body."
}

if (
    -not (
        Test-ObjectContainsLiteral `
            $sourceDocumentCreateBody `
            '@string(outputs('
    )
) {
    throw "IMPORT SAFETY FAILURE: Source Documents REST body does not use full Power Automate expressions."
}


# Every schema-independent REST write scope must validate SharePoint field-level
# HasException results before the write scope can succeed.
$requiredRestValidationActions =
    @(
        "Resolve_ERP_Intake_Event_Claim",
        "Validate_Claim_Row_Identity",
        "Validate_Claim_Collision_Evidence",
        "Validate_Update_ERP_Intake_Event_Retry_Response",
        "Validate_Update_ERP_Intake_Event_Retry_Exhausted_Response",
        "Validate_Update_ERP_Intake_Event_Replay_Response",
        "Validate_Update_ERP_Intake_Event_Retry_Collision_Response",
        "Validate_Update_ERP_Intake_Event_Retry_Exhausted_Collision_Response",
        "Validate_Update_ERP_Intake_Event_Replay_Collision_Response",
        "Validate_Create_ERP_Source_Document_Index_Response",
        "Validate_Update_ERP_Source_Document_Monotonic_Newer_Response",
        "Validate_Update_ERP_Source_Document_Same_Event_Clear_Response",
        "Validate_Update_ERP_Intake_Event_Success_Response",
        "Validate_Update_ERP_Intake_Event_Error_Response",
        "Validate_Update_ERP_Source_Document_Error_Response"
    )

foreach ($validationActionName in $requiredRestValidationActions) {

    if ($flowJson -notmatch [regex]::Escape($validationActionName)) {
        throw "REGRESSION: REST field-validation action missing: $validationActionName"
    }
}

if ($flowJson -notmatch "SHAREPOINT_FIELD_VALIDATION_FAILED") {
    throw "REGRESSION: REST field-level validation failure path is missing."
}


$requiredRestFieldInspectActions =
    @(
        "Inspect_Create_ERP_Intake_Event_Field_Errors",
        "Inspect_Update_ERP_Intake_Event_Retry_Field_Errors",
        "Inspect_Update_ERP_Intake_Event_Retry_Exhausted_Field_Errors",
        "Inspect_Update_ERP_Intake_Event_Replay_Field_Errors",
        "Inspect_Update_ERP_Intake_Event_Retry_Collision_Field_Errors",
        "Inspect_Update_ERP_Intake_Event_Retry_Exhausted_Collision_Field_Errors",
        "Inspect_Update_ERP_Intake_Event_Replay_Collision_Field_Errors",
        "Inspect_Create_ERP_Source_Document_Index_Field_Errors",
        "Inspect_Update_ERP_Source_Document_Monotonic_Newer_Field_Errors",
        "Inspect_Update_ERP_Source_Document_Same_Event_Clear_Field_Errors",
        "Inspect_Update_ERP_Intake_Event_Success_Field_Errors",
        "Inspect_Update_ERP_Intake_Event_Error_Field_Errors",
        "Inspect_Update_ERP_Source_Document_Error_Field_Errors"
    )

foreach ($fieldInspectActionName in $requiredRestFieldInspectActions) {

    if ($flowJson -notmatch [regex]::Escape($fieldInspectActionName)) {
        throw "REGRESSION: REST field-error inspection action missing: $fieldInspectActionName"
    }
}

if (
    $flowJson -notmatch "HasException" -or
    $flowJson -notmatch "ErrorMessage"
) {
    throw "REGRESSION: REST write validation does not inspect HasException and ErrorMessage."
}

if ($flowJson -match '\\"hasexception\\":') {
    throw "REGRESSION: Invalid backslash-escaped PowerShell quote pattern returned."
}

# Live_Audit_Finalization_Record executes after both branches of PROCESS_Eligible_Source.
# It must not reference Source_Project_URL, which exists only in the eligible branch.
$liveAuditAction =
    $try["Live_Audit_Finalization_Record"]

if (Test-ObjectContainsLiteral $liveAuditAction "Source_Project_URL") {
    throw "REGRESSION: Live audit references branch-local Source_Project_URL."
}


if (!($flowJson -match "Live_Audit_Finalization_Record")) {
    throw "REGRESSION: Audit/Reconciliation stage missing."
}

Write-Host "JSON syntax: PASS" -ForegroundColor Green

Write-Host "Generated template action count: $generatedActionCount" -ForegroundColor Cyan

if ($generatedActionCount -gt $v107ActionSafetyTarget) {
    throw "ACTION COUNT REGRESSION: v1.0.7A exceeded the $v107ActionSafetyTarget-action safety target."
}

Write-Host "Power Automate action-count headroom: PASS ($generatedActionCount / $powerAutomateActionLimit)" -ForegroundColor Green
Write-Host "Power Automate control nesting depth: PASS ($generatedMaxControlNestingDepth / $powerAutomateNestingLimit)" -ForegroundColor Green
Write-Host "Deepest control path: $generatedMaxControlNestingPath" -ForegroundColor Cyan
Write-Host "Power Automate max action-name length: PASS ($generatedMaxActionNameLength / $powerAutomateActionNameLimit)" -ForegroundColor Green
Write-Host "Power Automate max expression length: PASS ($generatedMaxExpressionLength / $powerAutomateExpressionLimit)" -ForegroundColor Green
Write-Host "Power Automate runAfter reference/cycle audit: PASS" -ForegroundColor Green
Write-Host "Power Automate SetVariable self-reference audit: PASS" -ForegroundColor Green
Write-Host "Office Script dependency: REMOVED" -ForegroundColor Green
Write-Host "Excel connector dependency: REMOVED" -ForegroundColor Green
Write-Host "Houston Operations production writes: NONE" -ForegroundColor Green
Write-Host "Houston Operations ERP maintenance writes: ENABLED" -ForegroundColor Green
Write-Host "Live trigger concurrency = 1: PASS" -ForegroundColor Green
Write-Host "Unknown/Needs Mapping maintenance ingestion: PASS" -ForegroundColor Green
Write-Host "ERP Source Documents registry: ENABLED" -ForegroundColor Green
Write-Host "Live NEW/UPDATED review reset: PASS" -ForegroundColor Green
Write-Host "Verified Source Project URL internal field used: PASS" -ForegroundColor Green
Write-Host "Project find-existing/create-or-update: PASS" -ForegroundColor Green
Write-Host "Requisition conservative find-existing/create-or-update: PASS" -ForegroundColor Green
Write-Host "Material Demand handling: DEFERRED TO REAL PR/MATERIAL PROCESSOR" -ForegroundColor Yellow
Write-Host "Material Demand actions in Flow 1: NONE" -ForegroundColor Green
Write-Host "New-list writes use Compose + SharePoint HttpRequest: PASS" -ForegroundColor Green
Write-Host "REST HasException + ErrorMessage validation: PASS" -ForegroundColor Green
Write-Host "Replay/noise finalization branch safety: PASS" -ForegroundColor Green
Write-Host "Source Project URL persistence: PASS" -ForegroundColor Green
Write-Host "Source Document URL persistence: PASS" -ForegroundColor Green
Write-Host "Last Source Sync persistence: PASS" -ForegroundColor Green
Write-Host "Stable SharePoint item identity: PASS" -ForegroundColor Green
Write-Host "Stable source/event keys: PASS" -ForegroundColor Green
Write-Host "Project folder -> filename priority: PASS" -ForegroundColor Green
Write-Host "Functional Area context: PASS" -ForegroundColor Green
Write-Host "Ordered bulk classifier (four actions): PASS" -ForegroundColor Green
Write-Host "SAT/SATCOM protection: PASS" -ForegroundColor Green
Write-Host "Production processor protection: PASS" -ForegroundColor Green
Write-Host "Generic maintenance processor independence: PASS" -ForegroundColor Green
Write-Host "Routing processor issue: FIXED - maintenance routing is independent of family production processors" -ForegroundColor Green
Write-Host "Canonical live order: Maintenance -> Attention -> Processor Status = PASS" -ForegroundColor Green
Write-Host "Exact replay preserves original SUCCESS/ERROR outcome = PASS" -ForegroundColor Green
Write-Host "Real stale PROCESSING threshold + active-run protection: PASS" -ForegroundColor Green
Write-Host "Replay dependency order: PASS" -ForegroundColor Green
Write-Host "PROCESS_Eligible_Source wrapper: PASS" -ForegroundColor Green
Write-Host "ERROR / RETRY_REQUIRED bounded retry + exhaustion path: PASS" -ForegroundColor Green
Write-Host "Source document ERROR attention persistence: PASS" -ForegroundColor Green
Write-Host "Persistent intake log / exact-event replay: ENABLED" -ForegroundColor Green
Write-Host "Pre-claim identity validation: PASS" -ForegroundColor Green
Write-Host "Event-claim collision isolation + full-state refetch handling: PASS" -ForegroundColor Green
Write-Host "RetryCount semantics (retries after initial attempt): PASS" -ForegroundColor Green
Write-Host "Complete schema contract attestation + LastError removal: PASS" -ForegroundColor Green
Write-Host "Schema + uniqueness attestation: PASS" -ForegroundColor Green
Write-Host "Inventory/backfill: FLOW 2 / OUT OF SCOPE" -ForegroundColor Green
Write-Host "Attention/review persistence: IMPLEMENTED; formatting artifacts supplied" -ForegroundColor Green
Write-Host "Family extraction / production processing in Flow 1: NONE" -ForegroundColor Green

# ============================================================
# WRITE FLOW DEFINITION
# ============================================================

[System.IO.File]::WriteAllText(
    $definitionFile.FullName,
    $flowJson,
    $utf8NoBom
)

# ============================================================
# CLEAN PACKAGE MAP FILES
# ============================================================

$mapFiles =
    Get-ChildItem `
        -Path $tempRoot `
        -File `
        -Recurse |
    Where-Object {
        $_.Name -eq "connectionsMap.json" -or
        $_.Name -eq "apisMap.json"
    }

foreach ($mapFile in $mapFiles) {

    $map =
        Get-Content `
            $mapFile.FullName `
            -Raw |
        ConvertFrom-Json

    Remove-ExcelTopLevelEntries $map

    [System.IO.File]::WriteAllText(
        $mapFile.FullName,
        ($map | ConvertTo-Json -Depth 50),
        $utf8NoBom
    )
}

# ============================================================
# UPDATE MANIFEST
# ============================================================

$manifestFile =
    Get-ChildItem `
        -Path $outerDir `
        -Filter "manifest.json" `
        -Recurse |
    Select-Object -First 1

if (!$manifestFile) {
    throw "manifest.json was not found."
}

$manifest =
    Get-Content `
        $manifestFile.FullName `
        -Raw |
    ConvertFrom-Json

if ($manifest.details) {
    $manifest.details.displayName =
        $newName

    $manifest.details.description =
        $description
}

$excelResourceKeys =
    New-Object System.Collections.Generic.List[string]

foreach (
    $property in @(
        $manifest.resources.PSObject.Properties
    )
) {

    $resource =
        $property.Value

    $resourceJson =
        $resource |
        ConvertTo-Json -Depth 40 -Compress

    if (
        $property.Name -match "excelonlinebusiness" -or
        $resourceJson -match "excelonlinebusiness"
    ) {
        if (!($excelResourceKeys -contains $property.Name)) {
            $excelResourceKeys.Add(
                $property.Name
            )
        }
    }
}

foreach (
    $property in @(
        $manifest.resources.PSObject.Properties
    )
) {

    $resource =
        $property.Value

    if (
        $resource.type -eq "Microsoft.Flow/flows"
    ) {

        if ($resource.details) {
            $resource.details.displayName =
                $newName
        }

        $resource.suggestedCreationType =
            "Update"

        if ($resource.dependsOn) {

            $resource.dependsOn = @(
                $resource.dependsOn |
                Where-Object {
                    $excelResourceKeys `
                        -notcontains [string]$_
                }
            )
        }
    }
}

foreach ($key in $excelResourceKeys) {

    if (
        $manifest.resources.PSObject.Properties.Name `
            -contains $key
    ) {

        $manifest.resources.PSObject.Properties.Remove(
            $key
        )
    }
}

$manifestJson =
    $manifest |
    ConvertTo-Json -Depth 100

$null =
    $manifestJson |
    ConvertFrom-Json

[System.IO.File]::WriteAllText(
    $manifestFile.FullName,
    $manifestJson,
    $utf8NoBom
)

# ============================================================
# BUILD LOCAL AUDIT FILE
# ============================================================

$desktop = $OutputDirectory
if ([string]::IsNullOrWhiteSpace($desktop)) {
    $desktop = [Environment]::GetFolderPath("Desktop")
}
if (-not (Test-Path -LiteralPath $desktop -PathType Container)) {
    throw "Output directory does not exist: $desktop"
}
$desktop = (Resolve-Path -LiteralPath $desktop).Path

$auditPath =
    Join-Path `
        $desktop `
        "ERP_Intake_v1.0.8_Build_Audit.txt"

$auditText = @"
ERP Intake - SI Projects v1.0.8
Build Regression Audit
Release ID: $releaseId

Generated build metrics:
- Action count: $generatedActionCount / $powerAutomateActionLimit
- Max control nesting depth: $generatedMaxControlNestingDepth / $powerAutomateNestingLimit
- Deepest control path: $generatedMaxControlNestingPath
- Max action-name length: $generatedMaxActionNameLength / $powerAutomateActionNameLimit
- Max expression length: $generatedMaxExpressionLength / $powerAutomateExpressionLimit
- runAfter reference/cycle audit: PASS
- SetVariable self-reference audit: PASS

v1.0.8 Increment (retains v1.0.7A persistence protections):
- Source links use a validated file GUID; when absent, a read-only lookup resolves it by library item ID.
- No properties-page URL is published as a document link. Missing file identity fails explicitly.
- Ordered classification uses four actions, retaining the first matching family and its reason.
- Use the verified SharePoint file UniqueId as a fallback for GUID-based navigation when a long sharing link does not expose a parseable GUID.
- Fix Power Automate import blocker in Set_Live_Write_Disposition.
- SetVariable no longer reads its own Write Disposition target while updating it.
- SUPERSEDED_NO_WRITE preservation now keys from Source Document Event Relation = SUPERSEDED.
- Builder hard-fails if ANY generated SetVariable action self-references its own target variable.

1. Preserve proven live SharePoint created/modified intake.
2. Preserve stable SharePoint Item-ID based source identity.
3. Preserve project-folder-first project detection.
4. Preserve multi-domain classifier and SAT/SATCOM protections.
5. ENABLE Houston Operations ERP maintenance/index writes.
6. Serialize the live SharePoint trigger to ONE active run.
7. Allow UNKNOWN / uncommon file types into maintenance Needs Mapping.
8. ERP Source Documents:
   - Persistent generic document registry for every eligible source file.
   - Find existing by stable SourceRecordKey (stored in the Title column).
   - Create only when not found.
   - Update SourceEventKey, classification, URLs, version, modified, review state, and Last Source Sync.
   - Title (display name Source Record Key) MUST be unique in the SharePoint list.
   - Live-created documents enter NEW / UNRESOLVED.
   - Changed SourceEventKey enters UPDATED / UNRESOLVED.
   - Exact-event replay preserves the existing review state.
9. ERP Projects:
   - Find existing by ProjectNumber.
   - Create only when not found.
   - Update existing without overwriting Project Name.
   - Persist Source Project URL.
   - Persist Last Source Sync.
10. ERP Requisitions:
   - Only process PURCHASE_REQUISITION when an unambiguous PR number is derived.
   - Find existing by requisition Title.
   - Create skeleton index row only when not found.
   - Update Project relationship.
   - Persist Source Document URL.
   - Persist Last Source Sync.
11. Material Demand:
   - OUT OF SCOPE for v1.0.7A.
   - No find/update/create actions.
   - Deferred to a real PR/material-demand processor.
12. Houston Operations production writes remain DISABLED.
13. Persistent ERP Intake Log / exact-event replay enforcement is ENABLED.
14. v1.0.7A is LIVE-only; inventory/backfill is delegated to Flow 2.
15. NEW / UPDATED / ERROR / REVIEWED document-state persistence is implemented in Flow 1; SharePoint visual formatting is supplied separately.
16. Project inventory / recurrence / historical backfill is intentionally delegated to Flow 2.
17. Pre-claim identity validation is implemented BEFORE the persistent Intake Log event claim.
18. PROCESSING is retried only after a real $processingStaleMinutes-minute staleness threshold.
19. Active non-stale PROCESSING stops as ALREADY_IN_PROGRESS and is not stolen.
20. RetryCount means retries AFTER the initial attempt; maximum retries = $maxIntakeRetries.
21. Retry exhaustion enters RETRY_EXHAUSTED / NEEDS_ATTENTION.
22. Intake event creation uses post-create refetch and collision-row validation.
23. Rev D LastError dependency is REMOVED because the live Intake Log rejected that internal field.
24. Builder requires explicit live schema + uniqueness attestation before package generation.
25. Catch persistence is best-effort: Source Document ERROR persistence can still run if Intake Log error persistence fails.
26. Exact replay protection extends through CATCH: replay telemetry failure cannot overwrite the original Intake Log outcome.
27. Retry and retry-exhausted REST persistence are sibling gates outside Retry_Limit_Decision to preserve control-depth headroom.

Safety:
- Source systems remain READ ONLY.
- Houston Operations production site receives NO writes.
- Maintenance creates are guarded by Find Existing.
- No DeleteItem actions.
- No Material Demand read/write actions in v1.0.7A.
- Ambiguous requisition identifiers are skipped rather than guessed.
- Nonexistent processors remain unavailable.
- Production-write flag remains FALSE.
- Unknown/unmapped document families are persisted to maintenance/review only.
- Stable identity is validated before a keyed Intake Log claim.
- Active PROCESSING events are not automatically retried.
- Retry loops are bounded and terminate in NEEDS ATTENTION.
- Intake event claim collisions are re-fetched and evaluated instead of blind-created.
- Intake Log LastError is not used by v1.0.7A.

Known prerequisite / runtime validation:
- A generic SharePoint list named "ERP Source Documents" MUST exist in Houston Operations ERP.
- Its Title column (display name Source Record Key) MUST enforce unique values.
- Live internal names/types must match the v1.0.7A schema contract displayed by the builder.
- Builder requires the VERIFIED ERP Source Documents list GUID.
- Builder requires the VERIFIED ERP Intake Log list GUID.
- ERP Intake Log display name SourceEventKey maps to internal field Title; Title MUST enforce unique values.
- ERP Source Documents Title (display name Source Record Key) MUST enforce unique values.
- Builder requires the VERIFIED ERP Projects -> Source Project URL internal field name.
- Operator must separately verify Projects, Requisitions, Intake Log, and Source Documents InternalName/type/required compatibility.
- Operator must type UNIQUE VERIFIED after confirming all required unique constraints.
- LastError is intentionally NOT a required Intake Log field in v1.0.7A.
- v1.0.7A no longer silently guesses deployment values.
- Existing verified internal names retained from prior working POC:
  ProjectNumber, SourceSystem, SourceDocumentURL, LastSourceSync,
  Sourcesystem, Project, Requisition.
- v1.0.7A should be live-tested first against the known Kaskida PR before
  broad source activity is allowed to prove the Project URL field mapping.

Deferred outside Flow 1:
- Flow 2 recurrence/manual reconciliation
- Flow 2 historical backfill
- Flow 3 family-specific extraction processors
- Flow 3 Houston Operations production writer
"@
[System.IO.File]::WriteAllText(
    $auditPath,
    $auditText,
    $utf8NoBom
)

# ============================================================
# REBUILD INNER FLOW ZIP
# ============================================================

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

# ============================================================
# BUILD FINAL PACKAGE
# ============================================================

$outputZip =
    Join-Path `
        $desktop `
        "ERP_Intake_SI_Projects_v1.0.8.zip"

$stagedOutputZip =
    Join-Path `
        $desktop `
        ("ERP_Intake_SI_Projects_v1.0.8." + [guid]::NewGuid() + ".tmp.zip")

$backupOutputZip =
    Join-Path `
        $desktop `
        ("ERP_Intake_SI_Projects_v1.0.8." + [guid]::NewGuid() + ".bak.zip")

Write-Host ""
Write-Host "Building ERP Intake v1.0.8..."

Compress-Archive `
    -Path (Join-Path $outerDir "*") `
    -DestinationPath $stagedOutputZip `
    -Force

if (Test-Path -LiteralPath $outputZip -PathType Leaf) {
    [System.IO.File]::Replace(
        $stagedOutputZip,
        $outputZip,
        $backupOutputZip
    )
}
else {
    [System.IO.File]::Move(
        $stagedOutputZip,
        $outputZip
    )
}

$stagedOutputZip = $null

if (Test-Path -LiteralPath $backupOutputZip -PathType Leaf) {
    Remove-Item `
        -LiteralPath $backupOutputZip `
        -Force
}

$backupOutputZip = $null

Remove-Item `
    $tempRoot `
    -Recurse `
    -Force

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host " ERP INTAKE v1.0.8 BUILD COMPLETE" -ForegroundColor Green
Write-Host (" RELEASE ID: " + $releaseId) -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
Write-Host ""

Write-Host "Import package:"
Write-Host $outputZip
Write-Host ""

Write-Host "Build audit:"
Write-Host $auditPath
Write-Host ""

Write-Host "Production target:"
Write-Host "  Houston Operations"
Write-Host ""

Write-Host "Maintenance layer:"
Write-Host "  Houston Operations ERP"
Write-Host ""

Write-Host "Project identification:"
Write-Host "  Project folder FIRST"
Write-Host "  Filename fallback SECOND"
Write-Host ""

Write-Host "Stable identity:"
Write-Host "  SharePoint library Item ID"
Write-Host ""

Write-Host "Manager navigation:"
Write-Host "  Source Document URL persistence = ENABLED"
Write-Host "  Source Project URL persistence = ENABLED"
Write-Host ""

Write-Host "Attention state:"
Write-Host "  Persistent NEW / UPDATED / ERROR / REVIEWED state = ENABLED"
Write-Host ""

Write-Host "Verified deployment mapping:"
Write-Host "  ERP Source Documents GUID = $erpSourceDocumentsListId"
Write-Host "  ERP Intake Log GUID = $erpIntakeLogListId"
Write-Host "  ERP Intake Log event key internal field = Title (display name SourceEventKey)"
Write-Host "  ERP Projects Source Project URL internal field = $erpProjectsSourceProjectUrlField"
Write-Host ""

Write-Host "Maintenance writer:"
Write-Host "  ERP Projects upsert = ENABLED"
Write-Host "  ERP Source Documents registry = ENABLED"
Write-Host "  Unknown / Needs Mapping persistence = ENABLED"
Write-Host "  Live trigger concurrency = 1"
Write-Host "  PR requisition index upsert = ENABLED WHEN UNAMBIGUOUS"
Write-Host "  Material Demand handling = NONE IN FLOW 1"
Write-Host ""
Write-Host "Flow 3 family extraction / production:"
Write-Host "  NOT PART OF FLOW 1"
Write-Host ""

Write-Host "Production writes:"
Write-Host "  DISABLED"
Write-Host ""

Write-Host "Persistent intake/replay:"
Write-Host "  ERP Intake Log = ENABLED"
Write-Host "  Exact successful event-key replay (Intake Log internal field Title) = BLOCKED"
Write-Host "  ERROR / RETRY_REQUIRED event key = BOUNDED RETRY"
Write-Host "  PROCESSING stale threshold = $processingStaleMinutes minutes"
Write-Host "  Max retries after initial attempt = $maxIntakeRetries"
Write-Host "  Active non-stale PROCESSING = ALREADY_IN_PROGRESS / NO STEAL"
Write-Host "  Collision claim = REFETCH + SAFE STOP/EVALUATION"
Write-Host "  Ingestion Mode = LIVE"
Write-Host ""

Write-Host "Import using:"
Write-Host "  Power Automate > Import > Import Package (Legacy)"
Write-Host "  Setup = UPDATE"
Write-Host "  Target = existing ERP Intake - SI Projects (UPDATE to v1.0.8)"
Write-Host ""

if (-not $SchemaContractVerified) {
    Read-Host "Press Enter to close"
}

}
finally {

    if (
        $stagedOutputZip -and
        (Test-Path -LiteralPath $stagedOutputZip)
    ) {
        Remove-Item `
            -LiteralPath $stagedOutputZip `
            -Force
    }

    if (
        $backupOutputZip -and
        (Test-Path -LiteralPath $backupOutputZip)
    ) {
        Remove-Item `
            -LiteralPath $backupOutputZip `
            -Force
    }

    if (Test-Path -LiteralPath $tempRoot) {
        Remove-Item `
            -LiteralPath $tempRoot `
            -Recurse `
            -Force
    }
}
