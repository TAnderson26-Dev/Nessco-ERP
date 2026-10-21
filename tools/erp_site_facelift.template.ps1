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
__CONTRACT__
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
