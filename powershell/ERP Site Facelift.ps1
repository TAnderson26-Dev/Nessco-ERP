#Requires -Version 7.4
<#
.SYNOPSIS
Applies a native SharePoint facelift after ERP Portal Deploy succeeds.
.DESCRIPTION
Requires PnP.PowerShell 3.1.0, a tenant-approved interactive Entra application,
site-owner rights, and a local PNG logo. -WhatIf performs connected preflight
without tenant writes. Existing page bodies outside portal ownership are retained;
they inherit the site theme, header and navigation. No business records are moved.
#>
[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
param(
    [string]$ClientId,
    [string]$LogoPath,
    [string]$BackupDirectory = (Join-Path $PSScriptRoot 'ERP-Facelift-Backups'),
    [string]$RestoreBackup
)

$ErrorActionPreference = 'Stop'
$Facelift = @'
{
  "version": "1.0.0",
  "portalMarker": "NESSCO-ERP-PORTAL-1",
  "site": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
  "sitePath": "/sites/HoustonOperationsERP",
  "homepage": "SitePages/ERP-Overview.aspx",
  "logo": "/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png",
  "pages": [
    {
      "name": "ERP-Overview.aspx",
      "title": "ERP Command Center",
      "list": "ERP Portal Metrics",
      "view": "ERP Portal - Dashboard",
      "overview": true,
      "description": "Verified operational snapshots, not financial accounts. Bars describe record counts, not production completion. Run ERP Portal Refresh to update; snapshot times remain visible."
    },
    {
      "name": "ERP-Projects.aspx",
      "title": "Projects",
      "list": "ERP Projects",
      "view": "ERP Portal - Projects",
      "overview": false,
      "description": "Registered projects and integration coverage. Registration does not imply complete source ingestion."
    },
    {
      "name": "ERP-Procurement.aspx",
      "title": "Procurement",
      "list": "ERP PO Lines",
      "view": "ERP Portal - Procurement",
      "overview": false,
      "description": "Tracker procurement detail; commitments are currency-separated, not paid cost or P&L. PDF-to-PO Lines reconciliation remains pending."
    },
    {
      "name": "ERP-Receiving.aspx",
      "title": "Receiving & Logistics",
      "list": "ERP PO Lines",
      "view": "ERP Portal - Receiving",
      "overview": false,
      "description": "Outstanding tracker material lines. Receipt and shipment workspaces are prepared separately; a due date is not proof of physical receipt."
    },
    {
      "name": "ERP-Requisitions.aspx",
      "title": "Requisitions & Material Demand",
      "list": "ERP Requisitions",
      "view": "ERP Portal - Requisitions",
      "overview": false,
      "description": "Existing requisition headers. PR workbook line ingestion is not yet connected."
    },
    {
      "name": "ERP-Engineering.aspx",
      "title": "Engineering",
      "list": "ERP Engineering",
      "view": "ERP Portal - Workspace",
      "overview": false,
      "description": "Prepared destination. No engineering importer or approval authority is connected."
    },
    {
      "name": "ERP-Commercial.aspx",
      "title": "Commercial",
      "list": "ERP Commercial",
      "view": "ERP Portal - Workspace",
      "overview": false,
      "description": "Commercial register. Bids and invoices have separate destinations; no finance posting is enabled."
    },
    {
      "name": "ERP-Documents.aspx",
      "title": "Document Control",
      "list": "ERP Source Documents",
      "view": "ERP Portal - Documents",
      "overview": false,
      "description": "Source document index. OTHER and historical links require review. Upstream files remain read-only."
    },
    {
      "name": "ERP-Logistics.aspx",
      "title": "Logistics",
      "list": "ERP Shipments",
      "view": "ERP Portal - Workspace",
      "overview": false,
      "description": "Prepared shipping workspace. Connect verified carrier and receiving evidence before relying on status."
    },
    {
      "name": "ERP-Delivery.aspx",
      "title": "Project Delivery",
      "list": "ERP Project Tasks",
      "view": "ERP Portal - Workspace",
      "overview": false,
      "description": "Planned stages: Parts Received > Rack Assembly > Parts Integration > Commission & Test > FAT > SAT > Ship. No automatic percentages, dates or completion assumptions. Define exit criteria and evidence first."
    },
    {
      "name": "ERP-Calendar.aspx",
      "title": "Operations Calendar",
      "list": "ERP Calendar",
      "view": "ERP Portal - Workspace",
      "overview": false,
      "description": "Project meetings, training and receiving events. Store UTC times and source time-zone ID. Expected receiving dates are not confirmed receipts; private time off stays in an owners-only area."
    },
    {
      "name": "ERP-Service.aspx",
      "title": "Service & Support",
      "list": "ERP Service Tickets",
      "view": "ERP Portal - Workspace",
      "overview": false,
      "description": "Houston, Dubai and UK/Aberdeen routing destinations. Mailbox access, routing and SLAs are not connected."
    },
    {
      "name": "ERP-Readiness.aspx",
      "title": "Integration Readiness",
      "list": "ERP Portal Modules",
      "view": "ERP Portal - Readiness",
      "overview": false,
      "description": "Live, blocked and future modules are distinct. A prepared destination does not mean source ingestion exists."
    },
    {
      "name": "ERP-Health.aspx",
      "title": "Automation Health",
      "list": "ERP PDF Queue",
      "view": "ERP Portal - PDF Jobs",
      "overview": false,
      "description": "Inspect queued and failed PDF jobs. Successful cloud runs alone do not prove usable files or imported evidence."
    },
    {
      "name": "ERP-Exceptions.aspx",
      "title": "Data Quality",
      "list": "ERP Import Exceptions",
      "view": "ERP Portal - Exceptions",
      "overview": false,
      "description": "Open information and warning records are not all failed imports. Retain source evidence and review decisions."
    },
    {
      "name": "ERP-Housekeeping.aspx",
      "title": "Housekeeping Control",
      "list": "ERP Portal Maintenance",
      "view": "ERP Portal - Housekeeping",
      "overview": false,
      "description": "Maintenance can recycle only retired portal metric snapshots older than 90 days, after approval. Source documents, job folders, reports, baselines, list schemas and operational records are protected."
    },
    {
      "name": "ERP-Bids.aspx",
      "title": "Bids",
      "list": "ERP Bids",
      "view": "ERP Portal - Workspace",
      "overview": false,
      "description": "Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion."
    },
    {
      "name": "ERP-Invoices.aspx",
      "title": "Invoices",
      "list": "ERP Invoices",
      "view": "ERP Portal - Workspace",
      "overview": false,
      "description": "Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion."
    },
    {
      "name": "ERP-Work-Orders.aspx",
      "title": "Work Orders",
      "list": "ERP Work Orders",
      "view": "ERP Portal - Workspace",
      "overview": false,
      "description": "Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion."
    },
    {
      "name": "ERP-Receipts.aspx",
      "title": "Receipts",
      "list": "ERP Receipts",
      "view": "ERP Portal - Workspace",
      "overview": false,
      "description": "Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion."
    },
    {
      "name": "ERP-Document-Register.aspx",
      "title": "Document Register",
      "list": "ERP Document Register",
      "view": "ERP Portal - Workspace",
      "overview": false,
      "description": "Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion."
    },
    {
      "name": "ERP-Project-Risks.aspx",
      "title": "Project Risks",
      "list": "ERP Project Risks",
      "view": "ERP Portal - Workspace",
      "overview": false,
      "description": "Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion."
    },
    {
      "name": "ERP-Financial-Transactions.aspx",
      "title": "Financial Transactions",
      "list": "ERP Financial Transactions",
      "view": "ERP Portal - Workspace",
      "overview": false,
      "description": "Restricted holding area; only the deploying account initially has access. Approve privacy, access and data authority before use. Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion."
    },
    {
      "name": "ERP-Employee-Directory.aspx",
      "title": "Employee Directory",
      "list": "ERP Employee Directory",
      "view": "ERP Portal - Workspace",
      "overview": false,
      "description": "Restricted holding area; only the deploying account initially has access. Approve privacy, access and data authority before use. Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion."
    },
    {
      "name": "ERP-Employee-Expenses.aspx",
      "title": "Employee Expenses",
      "list": "ERP Employee Expenses",
      "view": "ERP Portal - Workspace",
      "overview": false,
      "description": "Restricted holding area; only the deploying account initially has access. Approve privacy, access and data authority before use. Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion."
    },
    {
      "name": "ERP-Time-Off.aspx",
      "title": "Time Off",
      "list": "ERP Time Off",
      "view": "ERP Portal - Workspace",
      "overview": false,
      "description": "Restricted holding area; only the deploying account initially has access. Approve privacy, access and data authority before use. Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion."
    }
  ],
  "workspaceViews": [
    {
      "list": "ERP Portal Maintenance",
      "title": "ERP Portal - Housekeeping"
    },
    {
      "list": "ERP Portal Audit",
      "title": "ERP Portal - Audit"
    },
    {
      "list": "ERP Bids",
      "title": "ERP Portal - Workspace"
    },
    {
      "list": "ERP Invoices",
      "title": "ERP Portal - Workspace"
    },
    {
      "list": "ERP Work Orders",
      "title": "ERP Portal - Workspace"
    },
    {
      "list": "ERP Shipments",
      "title": "ERP Portal - Workspace"
    },
    {
      "list": "ERP Receipts",
      "title": "ERP Portal - Workspace"
    },
    {
      "list": "ERP Engineering",
      "title": "ERP Portal - Workspace"
    },
    {
      "list": "ERP Commercial",
      "title": "ERP Portal - Workspace"
    },
    {
      "list": "ERP Document Register",
      "title": "ERP Portal - Workspace"
    },
    {
      "list": "ERP Project Tasks",
      "title": "ERP Portal - Workspace"
    },
    {
      "list": "ERP Project Risks",
      "title": "ERP Portal - Workspace"
    },
    {
      "list": "ERP Calendar",
      "title": "ERP Portal - Workspace"
    },
    {
      "list": "ERP Financial Transactions",
      "title": "ERP Portal - Workspace"
    },
    {
      "list": "ERP Employee Directory",
      "title": "ERP Portal - Workspace"
    },
    {
      "list": "ERP Employee Expenses",
      "title": "ERP Portal - Workspace"
    },
    {
      "list": "ERP Time Off",
      "title": "ERP Portal - Workspace"
    },
    {
      "list": "ERP Service Tickets",
      "title": "ERP Portal - Workspace"
    },
    {
      "list": "ERP Projects",
      "title": "ERP Portal - Projects"
    },
    {
      "list": "ERP PO Lines",
      "title": "ERP Portal - Procurement"
    },
    {
      "list": "ERP PO Lines",
      "title": "ERP Portal - Receiving"
    },
    {
      "list": "ERP Requisitions",
      "title": "ERP Portal - Requisitions"
    },
    {
      "list": "ERP Material Demand Lines",
      "title": "ERP Portal - Demand"
    },
    {
      "list": "ERP Source Documents",
      "title": "ERP Portal - Documents"
    },
    {
      "list": "ERP Import Exceptions",
      "title": "ERP Portal - Exceptions"
    },
    {
      "list": "ERP PDF Queue",
      "title": "ERP Portal - PDF Jobs"
    },
    {
      "list": "ERP PDF Reviews",
      "title": "ERP Portal - PDF Reviews"
    },
    {
      "list": "ERP Import Runs",
      "title": "ERP Portal - Imports"
    }
  ],
  "navigation": [
    {
      "title": "Command Center",
      "page": "ERP-Overview.aspx"
    },
    {
      "title": "Projects",
      "page": "ERP-Projects.aspx"
    },
    {
      "title": "Procurement",
      "page": "ERP-Procurement.aspx"
    },
    {
      "title": "Receiving & Logistics",
      "page": "ERP-Receiving.aspx"
    },
    {
      "title": "Document Control",
      "page": "ERP-Documents.aspx"
    },
    {
      "title": "Integration & Health",
      "page": "ERP-Readiness.aspx"
    }
  ],
  "rowFormat": {
    "$schema": "https://developer.microsoft.com/json-schemas/sp/v2/view-formatting.schema.json",
    "additionalRowClass": "=if(@rowIndex % 2 == 0, 'ms-bgColor-neutralLighterAlt', '')"
  },
  "theme": {
    "isInverted": false,
    "palette": {
      "themePrimary": "#10335e",
      "themeLighterAlt": "#e6f3f8",
      "themeLighter": "#cfe8f2",
      "themeLight": "#a6d3e6",
      "themeTertiary": "#4a8fb8",
      "themeSecondary": "#1f5a8a",
      "themeDarkAlt": "#0e2e55",
      "themeDark": "#0c2748",
      "themeDarker": "#091d35",
      "neutralLighterAlt": "#f8f9fb",
      "neutralLighter": "#eef2f7",
      "neutralLight": "#e1e6ed",
      "neutralQuaternaryAlt": "#d6dce5",
      "neutralQuaternary": "#cbd3df",
      "neutralTertiaryAlt": "#bcc6d4",
      "neutralTertiary": "#8593a6",
      "neutralSecondary": "#536174",
      "neutralPrimaryAlt": "#34455b",
      "neutralPrimary": "#22303f",
      "neutralDark": "#152334",
      "black": "#101b29",
      "white": "#ffffff",
      "primaryBackground": "#ffffff",
      "primaryText": "#22303f",
      "accent": "#f26d32"
    }
  },
  "icons": {
    "ERP-Overview.aspx": "Home",
    "ERP-Projects.aspx": "ProjectCollection",
    "ERP-Procurement.aspx": "ShoppingCart",
    "ERP-Receiving.aspx": "Inbox",
    "ERP-Requisitions.aspx": "CheckList",
    "ERP-Engineering.aspx": "Repair",
    "ERP-Commercial.aspx": "Money",
    "ERP-Documents.aspx": "DocumentSet",
    "ERP-Logistics.aspx": "DeliveryTruck",
    "ERP-Delivery.aspx": "Server",
    "ERP-Calendar.aspx": "Calendar",
    "ERP-Service.aspx": "Headset",
    "ERP-Readiness.aspx": "PlugConnected",
    "ERP-Health.aspx": "Health",
    "ERP-Exceptions.aspx": "ErrorBadge",
    "ERP-Housekeeping.aspx": "Broom",
    "ERP-Bids.aspx": "Tag",
    "ERP-Invoices.aspx": "TextDocument",
    "ERP-Work-Orders.aspx": "Settings",
    "ERP-Receipts.aspx": "Accept",
    "ERP-Document-Register.aspx": "Library",
    "ERP-Project-Risks.aspx": "Warning",
    "ERP-Financial-Transactions.aspx": "Lock",
    "ERP-Employee-Directory.aspx": "People",
    "ERP-Employee-Expenses.aspx": "PaymentCard",
    "ERP-Time-Off.aspx": "Vacation"
  },
  "notice": "Operational snapshots, not financial accounts. Run ERP Portal Refresh to publish current dashboard metrics. Prepared workspaces are not connected integrations.",
  "directory": "<h2>Explore your ERP</h2><ul><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">ERP Command Center</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Requisitions.aspx\">Requisitions &amp; Material Demand</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Engineering.aspx\">Engineering</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Commercial.aspx\">Commercial</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Logistics.aspx\">Logistics</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Delivery.aspx\">Project Delivery</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Calendar.aspx\">Operations Calendar</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Service.aspx\">Service &amp; Support</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Exceptions.aspx\">Data Quality</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Bids.aspx\">Bids</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Invoices.aspx\">Invoices</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Work-Orders.aspx\">Work Orders</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receipts.aspx\">Receipts</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Document-Register.aspx\">Document Register</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Project-Risks.aspx\">Project Risks</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Financial-Transactions.aspx\">Financial Transactions</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Employee-Directory.aspx\">Employee Directory</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Employee-Expenses.aspx\">Employee Expenses</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Time-Off.aspx\">Time Off</a></li></ul>"
}
'@ | ConvertFrom-Json -AsHashtable

function ConvertTo-SafeHtml([string]$Text) {
    return [System.Net.WebUtility]::HtmlEncode($Text)
}

function Get-FaceliftInventory([int]$OwnedLockId = 0) {
    $web = Get-PnPWeb -Includes Url,ServerRelativeUrl,RootFolder,HeaderLayout,HeaderEmphasis,SiteLogoUrl,HorizontalQuickLaunch,QuickLaunchEnabled
    if ($web.Url.TrimEnd('/') -ne $Facelift.site) { throw 'Connected to the wrong site.' }
    $null = Get-PnPProperty -ClientObject $web.RootFolder -Property WelcomePage
    $lists = @(Get-PnPList -Includes RootFolder,Hidden,BaseTemplate,EnableModeration,ForceCheckout)
    $key = Get-PnPField -List 'ERP Portal Control' -Identity Title
    $null = Get-PnPProperty -ClientObject $key -Property Indexed,EnforceUniqueValues,Required
    if (-not ($key.Indexed -and $key.EnforceUniqueValues -and $key.Required)) {
        throw 'Portal Control Title must remain indexed, unique and required.'
    }
    $control = Get-PnPListItem -List 'ERP Portal Control' -Query "<View><Query><Where><Eq><FieldRef Name='Title'/><Value Type='Text'>PortalRunLock</Value></Eq></Where></Query><RowLimit>2</RowLimit></View>"
    if (@($control | Where-Object Id -ne $OwnedLockId).Count) {
        throw 'PortalRunLock exists. Resolve its owner before the facelift; do not overlap portal runs.'
    }
    $pageList = @($lists | Where-Object { $_.RootFolder.ServerRelativeUrl -eq "$($Facelift.sitePath)/SitePages" })
    if ($pageList.Count -ne 1) { throw 'Expected one Site Pages library.' }
    if ($pageList[0].EnableModeration -or $pageList[0].ForceCheckout) {
        throw 'Site Pages approval or checkout is enabled. Agree a publishing procedure before running.'
    }
    $pages = @(Get-PnPListItem -List $pageList[0].Id -PageSize 200 -Fields FileLeafRef,FileRef,Title,Description,CanvasContent1,LayoutWebpartsContent,PageLayoutType,ClientSideApplicationId)
    $bindings = @{}
    foreach ($spec in $Facelift.pages) {
        $found = @($pages | Where-Object { $_['FileRef'] -eq "$($Facelift.sitePath)/SitePages/$($spec.name)" })
        if ($found.Count -ne 1) { throw "Missing deployed portal page: $($spec.name). Run Portal Deploy first." }
        if (-not ([string]$found[0]['Description']).StartsWith($Facelift.portalMarker)) {
            throw "Page is not portal-owned: $($spec.name). No page content changed."
        }
        $file = Get-PnPProperty -ClientObject $found[0] -Property File
        $null = Get-PnPProperty -ClientObject $file -Property Level,CheckOutType
        if ([string]$file.Level -ne 'Published' -or [string]$file.CheckOutType -ne 'None') {
            throw "Portal page has unpublished edits or checkout: $($spec.name). Publish/review those edits first."
        }
        $list = @($lists | Where-Object Title -eq $spec.list)
        if ($list.Count -ne 1) { throw "Missing workspace list: $($spec.list)" }
        $view = @(Get-PnPView -List $list[0].Id | Where-Object Title -eq $spec.view)
        if ($view.Count -ne 1) { throw "Missing workspace view: $($spec.view)" }
        $bindings[$spec.name] = @{ Item = $found[0]; List = $list[0]; View = $view[0] }
    }
    # System libraries and automation storage are not presentation targets.
    $libraries = @($lists | Where-Object {
        -not $_.Hidden -and $_.BaseTemplate -eq 101 -and
        $_.RootFolder.ServerRelativeUrl -notmatch '/(SiteAssets|SitePages|Style Library|Forms|ERP Staging)(/|$)'
    })
    $libraryViews = @{}
    $workspaceViews = @()
    foreach ($spec in $Facelift.workspaceViews) {
        $view = Get-PnPView -List $spec.list -Identity $spec.title -Includes CustomFormatter,DefaultView
        $workspaceViews += @{ List = $spec.list; View = $view }
    }
    foreach ($library in $libraries) {
        $views = @(Get-PnPView -List $library.Id -Includes ViewFields,ViewQuery,RowLimit,Paged,Scope,DefaultView,CustomFormatter,ViewType,Aggregations,AggregationsStatus)
        $default = @($views | Where-Object DefaultView)
        if ($default.Count -ne 1) { throw "Missing default view for $($library.Title)" }
        if ($default[0].ViewType -ne 'HTML') { throw "Nonstandard library view in $($library.Title); review before restyling." }
        $libraryViews[[string]$library.Id] = $default[0]
    }
    $navigation = @(Get-PnPNavigationNode -Location QuickLaunch)
    if (@($navigation | Where-Object Title -eq 'ERP Workspaces').Count) {
        throw 'ERP Workspaces navigation already exists. Review backup before reapplying.'
    }
    return @{ Web = $web; Lists = $lists; Pages = $pages; PageList = $pageList[0];
        Bindings = $bindings; Libraries = $libraries; LibraryViews = $libraryViews
        WorkspaceViews = $workspaceViews }
}

function Save-FaceliftBackup($Inventory, [string]$Directory) {
    $null = New-Item -ItemType Directory -Path $Directory -Force
    $web = $Inventory.Web
    $state = @{
        Site = $Facelift.site; Version = $Facelift.version; CreatedAt = [DateTime]::UtcNow.ToString('o')
        WelcomePage = $web.RootFolder.WelcomePage
        HeaderLayout = [string]$web.HeaderLayout; HeaderEmphasis = [string]$web.HeaderEmphasis
        SiteLogoUrl = $web.SiteLogoUrl; HorizontalQuickLaunch = $web.HorizontalQuickLaunch
        QuickLaunchEnabled = $web.QuickLaunchEnabled
        Pages = @($Inventory.Pages | ForEach-Object {
            @{ Id = $_.Id; FileRef = $_['FileRef']; Title = $_['Title']; Description = $_['Description'];
                CanvasContent1 = $_['CanvasContent1']; LayoutWebpartsContent = $_['LayoutWebpartsContent'];
                PageLayoutType = $_['PageLayoutType'] }
        })
        LibraryDefaults = @($Inventory.Libraries | ForEach-Object {
            $view = $Inventory.LibraryViews[[string]$_.Id]
            @{ ListId = [string]$_.Id; ViewId = [string]$view.Id; CustomFormatter = $view.CustomFormatter }
        })
        WorkspaceViews = @($Inventory.WorkspaceViews | ForEach-Object {
            @{ List = $_.List; ViewId = [string]$_.View.Id; CustomFormatter = $_.View.CustomFormatter }
        })
        Navigation = @(Get-PnPNavigationNode -Location QuickLaunch -Tree | ForEach-Object {
            @{ Id = $_.Id; Title = $_.Title; Url = $_.Url }
        })
    }
    $state | ConvertTo-Json -Depth 30 | Set-Content -LiteralPath (Join-Path $Directory 'before.json') -Encoding utf8
    # The provisioning template also captures the prior composed look/navigation
    # for an owner-reviewed restore; before.json retains exact page canvas values.
    Get-PnPSiteTemplate -Out (Join-Path $Directory 'presentation-before.pnp') -Handlers ComposedLook,Navigation
    if (-not (Test-Path -LiteralPath (Join-Path $Directory 'presentation-before.pnp') -PathType Leaf)) {
        throw 'Presentation template backup was not created; no branding changes applied.'
    }
    return $state
}

function Add-FaceliftListPart($Page, $List, $View, [int]$Section) {
    Add-PnPPageWebPart -Page $Page -DefaultWebPartType List -Section $Section -Column 1 -Order 2 -WebPartProperties @{
        isDocumentLibrary = ($List.BaseTemplate -eq 101)
        selectedListId = [string]$List.Id; selectedViewId = [string]$View.Id
        selectedListUrl = $List.RootFolder.ServerRelativeUrl; webpartHeightKey = 4
    } | Out-Null
}

function Set-FaceliftPage($Spec, $Binding, $Libraries) {
    $page = Get-PnPPage -Identity $Spec.name
    # Rebuilding is limited to explicitly owned portal pages; every prior canvas
    # was persisted before the first write.
    $page.Controls.Clear()
    $page.Sections.Clear()
    $page.Save()
    Add-PnPPageSection -Page $page -SectionTemplate OneColumn -Order 1 -ZoneEmphasis 3 | Out-Null
    $title = ConvertTo-SafeHtml $Spec.title
    Add-PnPPageTextPart -Page $page -Section 1 -Column 1 -Text (
        "<p>NESSCO | HOUSTON OPERATIONS</p><h1>$title</h1><p>Operational clarity | Connected evidence | Controlled growth</p>"
    ) | Out-Null
    Add-PnPPageSection -Page $page -SectionTemplate ThreeColumn -Order 2 -ZoneEmphasis 1 | Out-Null
    $shortcuts = if ($Spec.overview) { @($Facelift.navigation | Select-Object -Skip 1 -First 3) } else {
        @($Facelift.navigation | Select-Object -First 3)
    }
    for ($i = 0; $i -lt $shortcuts.Count; $i++) {
        $link = $shortcuts[$i]
        $label = ConvertTo-SafeHtml $link.title
        Add-PnPPageTextPart -Page $page -Section 2 -Column ($i + 1) -Text (
            "<h2><a href='$($Facelift.sitePath)/SitePages/$($link.page)'>$label</a></h2><p>Open workspace</p>"
        ) | Out-Null
    }
    Add-PnPPageSection -Page $page -SectionTemplate OneColumn -Order 3 | Out-Null
    $notice = ConvertTo-SafeHtml $Spec.description
    if ($Spec.overview) { $notice += ' ' + (ConvertTo-SafeHtml $Facelift.notice) }
    Add-PnPPageTextPart -Page $page -Section 3 -Column 1 -Order 1 -Text "<p>$notice</p>" | Out-Null
    Add-FaceliftListPart $page $Binding.List $Binding.View 3
    Add-PnPPageSection -Page $page -SectionTemplate OneColumn -Order 4 -ZoneEmphasis 1 | Out-Null
    $directory = $Facelift.directory
    if ($Spec.name -eq 'ERP-Documents.aspx' -or $Spec.overview) {
        $directory += '<h2>Document libraries</h2><ul>'
        foreach ($library in $Libraries) {
            $url = ConvertTo-SafeHtml $library.FaceliftViewUrl
            $label = ConvertTo-SafeHtml $library.Title
            $directory += "<li><a href='$url'>$label</a></li>"
        }
        $directory += '</ul>'
    }
    Add-PnPPageTextPart -Page $page -Section 4 -Column 1 -Text $directory | Out-Null
    Set-PnPPage -Identity $page -Title $Spec.title -LayoutType Home -HeaderType None -Publish | Out-Null
    $written = Get-PnPPage -Identity $Spec.name
    if ($written.Sections.Count -ne 4 -or $written.Controls.Count -lt 7) {
        throw "Page layout verification failed: $($Spec.name). Homepage has not been switched."
    }
}

function Restore-Facelift([string]$Directory) {
    $before = Get-Content -LiteralPath (Join-Path $Directory 'before.json') -Raw | ConvertFrom-Json -AsHashtable
    $journal = Get-Content -LiteralPath (Join-Path $Directory 'deployment.json') -Raw | ConvertFrom-Json -AsHashtable
    if ($before.Site -ne $Facelift.site -or $journal.Site -ne $Facelift.site) { throw 'Backup belongs to another site.' }
    if (-not $journal.BackupComplete -or $journal.Status -eq 'RESTORED') {
        throw 'Backup is incomplete or has already been restored. Review manually; no restore writes were made.'
    }
    $web = Get-PnPWeb -Includes Url
    if ($web.Url.TrimEnd('/') -ne $Facelift.site) { throw 'Connected to the wrong site.' }
    $locks = @(Get-PnPListItem -List 'ERP Portal Control' -Query "<View><Query><Where><Eq><FieldRef Name='Title'/><Value Type='Text'>PortalRunLock</Value></Eq></Where></Query></View>")
    if (@($locks | Where-Object { $_.Id -ne $journal.LockId -or $_['RunOwner'] -ne $journal.RunOwner }).Count) {
        throw 'A different run owns the portal lock. Do not restore over it.'
    }
    $restoreLock = if ($locks.Count) { $locks[0] } else {
        Add-PnPListItem -List 'ERP Portal Control' -Values @{
            Title = 'PortalRunLock'; RunOwner = $journal.RunOwner
            StartedAt = [DateTime]::UtcNow; PortalVersion = "facelift-restore-$($Facelift.version)"
        }
    }
    Set-PnPHomePage -RootFolderRelativeUrl $before.WelcomePage
    foreach ($spec in $Facelift.pages) {
        $url = "$($Facelift.sitePath)/SitePages/$($spec.name)"
        $saved = @($before.Pages | Where-Object FileRef -eq $url)
        if ($saved.Count -ne 1) { throw "Backup is missing $url" }
        Set-PnPListItem -List 'Site Pages' -Identity $saved[0].Id -Values @{
            Title = $saved[0].Title; Description = $saved[0].Description
            CanvasContent1 = $saved[0].CanvasContent1; LayoutWebpartsContent = $saved[0].LayoutWebpartsContent
            PageLayoutType = $saved[0].PageLayoutType
        } | Out-Null
        Set-PnPPage -Identity $spec.name -Publish | Out-Null
    }
    foreach ($saved in $before.WorkspaceViews) {
        Set-PnPView -List $saved.List -Identity $saved.ViewId -Values @{ CustomFormatter = $saved.CustomFormatter } | Out-Null
    }
    foreach ($saved in $before.LibraryDefaults) {
        Set-PnPView -List $saved.ListId -Identity $saved.ViewId -Values @{ CustomFormatter = $saved.CustomFormatter } | Out-Null
    }
    $nodes = @(Get-PnPNavigationNode -Location QuickLaunch -Tree)
    $parent = @($nodes | Where-Object { $_.Id -in $journal.NavigationCreated -and $_.Title -eq 'ERP Workspaces' })
    if ($parent.Count -eq 1) {
        $children = @(Get-PnPProperty -ClientObject $parent[0] -Property Children)
        if (@($children | Where-Object { $_.Id -notin $journal.NavigationCreated }).Count) {
            throw 'The ERP menu has new user links. Restore navigation manually to preserve them.'
        }
        Remove-PnPNavigationNode -Identity $parent[0].Id -Force
    }
    Invoke-PnPSiteTemplate -Path (Join-Path $Directory 'presentation-before.pnp') -Handlers ComposedLook
    Set-PnPWebHeader -HeaderLayout $before.HeaderLayout -HeaderEmphasis $before.HeaderEmphasis -SiteLogoUrl $before.SiteLogoUrl
    Set-PnPWeb -HorizontalQuickLaunch:([bool]$before.HorizontalQuickLaunch) -QuickLaunchEnabled:([bool]$before.QuickLaunchEnabled)
    Remove-PnPListItem -List 'ERP Portal Control' -Identity $restoreLock.Id -Force
    $journal.Status = 'RESTORED'
    $journal | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath (Join-Path $Directory 'deployment.json') -Encoding utf8
    Write-Host 'Prior homepage, portal page bodies, view settings and composed look restored. Uploaded logo is retained.'
}

function Invoke-Facelift {
    [CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
    param()
    if (-not $ClientId) { throw 'Supply the tenant-approved interactive Entra application ClientId (not a secret).' }
    if ($PSVersionTable.PSVersion -lt [version]'7.4.6') { throw 'PnP.PowerShell 3.x requires PowerShell 7.4.6 or later.' }
    if (-not (Get-Module -ListAvailable PnP.PowerShell | Where-Object Version -eq ([version]'3.1.0'))) {
        throw 'Install PnP.PowerShell 3.1.0 in PowerShell 7.4.6 or later first. See README.'
    }
    Import-Module PnP.PowerShell -RequiredVersion 3.1.0
    Connect-PnPOnline -Url $Facelift.site -Interactive -ClientId $ClientId
    if ($RestoreBackup) {
        if ($PSCmdlet.ShouldProcess($Facelift.site, "Restore presentation backup $RestoreBackup (all portal runs must be inactive)")) {
            Restore-Facelift $RestoreBackup
        }
        return
    }
    if (-not $LogoPath -or -not (Test-Path -LiteralPath $LogoPath -PathType Leaf)) {
        throw 'Supply -LogoPath pointing to the real Nessco PNG logo.'
    }
    $bytes = [IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $LogoPath).Path)
    if ($bytes.Length -lt 8 -or [Convert]::ToHexString($bytes[0..7]) -ne '89504E470D0A1A0A') {
        throw 'The logo must be a PNG file, not a renamed image.'
    }
    $inventory = Get-FaceliftInventory
    Write-Host "Plan: brand the site; rebuild $($Facelift.pages.Count) owned portal pages; style $($inventory.Libraries.Count) document libraries; switch the homepage."
    Write-Host 'Other existing pages inherit site branding/navigation; their content and publishing state are preserved.'
    if (-not $PSCmdlet.ShouldProcess($Facelift.site, 'Apply site-wide native ERP facelift and replace default homepage')) { return }
    $directory = Join-Path $BackupDirectory ([guid]::NewGuid().ToString())
    $null = New-Item -ItemType Directory -Path $directory
    $journal = @{ Status = 'STARTED'; Site = $Facelift.site; NavigationCreated = @(); BackupComplete = $false }
    function Save-Journal {
        $journal | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath (Join-Path $directory 'deployment.json') -Encoding utf8
    }
    Save-Journal
    $lock = $null
    try {
        $owner = "facelift-$([guid]::NewGuid())"
        $lock = Add-PnPListItem -List 'ERP Portal Control' -Values @{
            Title = 'PortalRunLock'; RunOwner = $owner
            StartedAt = [DateTime]::UtcNow; PortalVersion = "facelift-$($Facelift.version)"
        }
        $journal.LockId = $lock.Id
        $journal.RunOwner = $owner
        Save-Journal
        $inventory = Get-FaceliftInventory $lock.Id
        $null = Save-FaceliftBackup $inventory $directory
        $journal.BackupComplete = $true
        Save-Journal
        $null = Resolve-PnPFolder -SiteRelativePath 'SiteAssets/Nessco'
        $null = Add-PnPFile -Path $LogoPath -Folder 'SiteAssets/Nessco' -NewFileName 'nessco-logo.png'
        $themeBody = @{ name = 'Nessco Houston ERP'; themeJson = ($Facelift.theme | ConvertTo-Json -Depth 10 -Compress) }
        $null = Invoke-PnPSPRestMethod -Method Post -Url '/_api/thememanager/ApplyTheme' -Content ($themeBody | ConvertTo-Json -Depth 15)
        Set-PnPWebHeader -HeaderLayout Compact -HeaderEmphasis Strong -SiteLogoUrl $Facelift.logo
        Set-PnPWeb -HorizontalQuickLaunch:$true -QuickLaunchEnabled:$true
        foreach ($binding in $inventory.WorkspaceViews) {
            Set-PnPView -List $binding.List -Identity $binding.View.Id -Values @{
                CustomFormatter = ($Facelift.rowFormat | ConvertTo-Json -Compress)
            } | Out-Null
        }
        foreach ($library in $inventory.Libraries) {
            $source = $inventory.LibraryViews[[string]$library.Id]
            $format = if ($source.CustomFormatter) {
                Write-Warning "Preserving existing custom document presentation in $($library.Title). Shared site branding still applies."
                $source.CustomFormatter
            } else { $Facelift.rowFormat | ConvertTo-Json -Compress }
            Set-PnPView -List $library.Id -Identity $source.Id -Values @{ CustomFormatter = $format } | Out-Null
            $verified = Get-PnPView -List $library.Id -Identity $source.Id -Includes ViewFields,ViewQuery,Scope,DefaultView,ServerRelativeUrl,CustomFormatter
            if (-not $verified.DefaultView -or $verified.ViewQuery -ne $source.ViewQuery -or
                [string]$verified.Scope -ne [string]$source.Scope -or
                $verified.CustomFormatter -ne $format -or
                (@($verified.ViewFields) -join ',') -ne (@($source.ViewFields) -join ',')) {
                throw "Library presentation verification failed: $($library.Title)"
            }
            $library | Add-Member -MemberType NoteProperty -Name FaceliftViewUrl -Value $verified.ServerRelativeUrl -Force
        }
        foreach ($spec in $Facelift.pages) {
            Set-FaceliftPage $spec $inventory.Bindings[$spec.name] $inventory.Libraries
        }
        # A single grouped menu reduces clutter without deleting existing links.
        $parent = Add-PnPNavigationNode -Location QuickLaunch -Title 'ERP Workspaces' -Url "$($Facelift.sitePath)/SitePages/ERP-Overview.aspx" -First
        $journal.NavigationCreated += $parent.Id
        Save-Journal
        foreach ($link in $Facelift.navigation) {
            $child = Add-PnPNavigationNode -Location QuickLaunch -Parent $parent.Id -Title $link.title `
                -Url "$($Facelift.sitePath)/SitePages/$($link.page)"
            $journal.NavigationCreated += $child.Id
            Save-Journal
        }
        $menu = @(Get-PnPNavigationNode -Location QuickLaunch | Where-Object Id -eq $parent.Id)
        if ($menu.Count -ne 1) { throw 'ERP navigation group readback failed.' }
        $links = @(Get-PnPProperty -ClientObject $menu[0] -Property Children)
        if ($links.Count -ne $Facelift.navigation.Count) { throw 'ERP navigation link count does not match the plan.' }
        foreach ($link in $Facelift.navigation) {
            $suffix = "$($Facelift.sitePath)/SitePages/$($link.page)"
            if (@($links | Where-Object { $_.Title -eq $link.title -and $_.Url.EndsWith($suffix) }).Count -ne 1) {
                throw "ERP navigation readback failed for $($link.title)."
            }
        }
        # Activation is last; failures before this point retain the old entry page.
        Set-PnPHomePage -RootFolderRelativeUrl $Facelift.homepage
        $web = Get-PnPWeb -Includes RootFolder,HeaderLayout,HeaderEmphasis,HorizontalQuickLaunch
        $null = Get-PnPProperty -ClientObject $web.RootFolder -Property WelcomePage
        if ($web.RootFolder.WelcomePage -ne $Facelift.homepage -or
            [string]$web.HeaderEmphasis -ne 'Strong' -or -not $web.HorizontalQuickLaunch) {
            throw 'Homepage/header/navigation readback failed. Inspect the backup and tenant before continuing.'
        }
        $journal.Status = 'COMPLETE'
        Save-Journal
        Remove-PnPListItem -List 'ERP Portal Control' -Identity $lock.Id -Force
        Write-Host "Facelift completed. Backup: $directory"
        Write-Host "Open $($Facelift.site)/$($Facelift.homepage), then run ERP Portal Refresh."
    }
    catch {
        $journal.Status = 'FAILED'
        $journal.Error = $_.Exception.Message
        Save-Journal
        Write-Warning "Deployment stopped. Backup: $directory. Any acquired lock is retained for owner review. No automatic rollback."
        throw
    }
}

if ($MyInvocation.InvocationName -ne '.') { Invoke-Facelift }
