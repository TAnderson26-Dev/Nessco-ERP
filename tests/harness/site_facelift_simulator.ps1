param([string]$Installer, [string]$WorkingDirectory, [string]$Scenario = 'success')
$ErrorActionPreference = 'Stop'
. $Installer -ClientId 'test-client' -LogoPath (Join-Path $WorkingDirectory 'logo.png') -BackupDirectory $WorkingDirectory
$state = @{
    Writes = [System.Collections.Generic.List[string]]::new()
    Views = @{}; Pages = @{}; Items = @(); Lock = $null; Nodes = @(); NextId = 100
    Web = [pscustomobject]@{
        Url = $Facelift.site; ServerRelativeUrl = $Facelift.sitePath
        RootFolder = [pscustomobject]@{ WelcomePage = 'SitePages/CollabHome.aspx' }
        HeaderLayout = 'Standard'; HeaderEmphasis = 'None'; SiteLogoUrl = 'old-logo'
        HorizontalQuickLaunch = $false
        QuickLaunchEnabled = $true
    }
}
function Write-Call($Name) {
    $state.Writes.Add($Name)
    if ($Scenario -eq 'fail-page' -and $Name -eq 'page-publish') { throw 'Injected publishing failure' }
}
function Get-Module { param($ListAvailable) [pscustomobject]@{ Version = [version]'3.1.0' } }
function Import-Module { param($Name, $RequiredVersion) }
function Connect-PnPOnline { param($Url, [switch]$Interactive, $ClientId) }
function Get-PnPWeb { param($Includes) $state.Web }
function Get-PnPProperty {
    param($ClientObject, [string[]]$Property)
    if ($Property.Count -eq 1) { return $ClientObject.($Property[0]) }
}
function Get-PnPField { param($List, $Identity) [pscustomobject]@{ Indexed = $true; EnforceUniqueValues = $true; Required = $true } }
function Get-PnPList { param($Includes) $state.Lists }
function Get-PnPListItem {
    param($List, $Query, $PageSize, $Fields)
    if ($List -eq 'ERP Portal Control') { if ($state.Lock) { $state.Lock }; return }
    $state.Items
}
function Get-PnPView {
    param($List, $Identity, $Includes)
    $views = @($state.Views[[string]$List])
    if ($Identity) { $views | Where-Object { $_.Id -eq $Identity -or $_.Title -eq $Identity } } else { $views }
}
function Get-PnPNavigationNode { param($Location, [switch]$Tree) $state.Nodes }
function Get-PnPSiteTemplate {
    param($Out, $Handlers)
    if ($Scenario -eq 'fail-backup') { throw 'Injected backup failure' }
    'backup-template' | Set-Content -LiteralPath $Out
}
function Invoke-PnPSiteTemplate { param($Path, $Handlers) Write-Call 'theme-restore' }
function Add-PnPListItem {
    param($List, $Values)
    if ($List -ne 'ERP Portal Control') { throw 'Unexpected business record write' }
    if ($state.Lock) { throw 'Duplicate lock' }
    Write-Call 'lock-acquire'
    $state.Lock = @{ Id = 99; RunOwner = $Values.RunOwner }
    $state.Lock
}
function Remove-PnPListItem {
    param($List, $Identity, [switch]$Force)
    if ($List -ne 'ERP Portal Control' -or $Identity -ne $state.Lock.Id) { throw 'Unexpected deletion' }
    Write-Call 'lock-release'
    $state.Lock = $null
}
function Resolve-PnPFolder { param($SiteRelativePath) Write-Call 'logo-folder' }
function Add-PnPFile { param($Path, $Folder, $NewFileName) Write-Call 'logo-upload' }
function Invoke-PnPSPRestMethod {
    param($Method, $Url, $Content)
    if ($Url -ne '/_api/thememanager/ApplyTheme') { throw 'Unexpected REST write' }
    Write-Call 'theme'
}
function Set-PnPWebHeader {
    param($HeaderLayout, $HeaderEmphasis, $SiteLogoUrl)
    Write-Call 'header'
    $state.Web.HeaderLayout = $HeaderLayout; $state.Web.HeaderEmphasis = $HeaderEmphasis
    $state.Web.SiteLogoUrl = $SiteLogoUrl
}
function Set-PnPWeb {
    param([switch]$HorizontalQuickLaunch, [switch]$QuickLaunchEnabled)
    Write-Call 'navigation-layout'
    $state.Web.HorizontalQuickLaunch = [bool]$HorizontalQuickLaunch
}
function Get-PnPPage { param($Identity) $state.Pages[$Identity] }
function Add-PnPPageSection {
    param($Page, $SectionTemplate, $Order, $ZoneEmphasis)
    Write-Call 'section'
    $Page.Sections.Add([pscustomobject]@{ Layout = $SectionTemplate; Emphasis = $ZoneEmphasis })
}
function Add-PnPPageTextPart {
    param($Page, $Section, $Column, $Order, $Text)
    Write-Call 'text'
    $Page.Controls.Add([pscustomobject]@{ Section = $Section; Column = $Column; Text = $Text })
}
function Add-PnPPageWebPart {
    param($Page, $DefaultWebPartType, $Section, $Column, $Order, $WebPartProperties)
    Write-Call 'list-part'
    $Page.Controls.Add([pscustomobject]@{ Section = $Section; Properties = $WebPartProperties })
}
function Set-PnPPage {
    param($Identity, $Title, $LayoutType, $HeaderType, [switch]$Publish)
    Write-Call 'page-publish'
}
function Set-PnPView {
    param($List, $Identity, $Values)
    Write-Call 'view-style'
    $view = Get-PnPView -List $List -Identity $Identity
    foreach ($key in $Values.Keys) { $view.$key = $Values[$key] }
    if ($Values.DefaultView) {
        foreach ($other in $state.Views[[string]$List]) { $other.DefaultView = ($other.Id -eq $Identity) }
    }
}
function Add-PnPNavigationNode {
    param($Location, $Title, $Url, $Parent, [switch]$First)
    Write-Call 'navigation-add'
    $state.NextId++
    $node = [pscustomobject]@{ Id = $state.NextId; Title = $Title; Url = $Url; Children = @() }
    if ($Parent) {
        $root = $state.Nodes | Where-Object Id -eq $Parent
        $root.Children += $node
    } else { $state.Nodes += $node }
    $node
}
function Remove-PnPNavigationNode {
    param($Identity, [switch]$Force)
    Write-Call 'navigation-remove'
    $state.Nodes = @($state.Nodes | Where-Object Id -ne $Identity)
}
function Set-PnPHomePage {
    param($RootFolderRelativeUrl)
    Write-Call 'homepage'
    $state.Web.RootFolder.WelcomePage = $RootFolderRelativeUrl
}
function Set-PnPListItem {
    param($List, $Identity, $Values)
    if ($List -ne 'Site Pages') { throw 'Unexpected record mutation' }
    Write-Call 'page-restore'
}
function New-View($Title) {
    [pscustomobject]@{
        Id = $Title; Title = $Title; CustomFormatter = ''; DefaultView = $false
    }
}
$state.Lists = @([pscustomobject]@{
    Id = 'pages'; Title = 'Site Pages'; Hidden = $false; BaseTemplate = 119
    RootFolder = [pscustomobject]@{ ServerRelativeUrl = "$($Facelift.sitePath)/SitePages" }
    EnableModeration = $false; ForceCheckout = $false
})
foreach ($spec in $Facelift.pages) {
    if (-not ($state.Lists | Where-Object Title -eq $spec.list)) {
        $state.Lists += [pscustomobject]@{
            Id = $spec.list; Title = $spec.list; Hidden = $false; BaseTemplate = 100
            RootFolder = [pscustomobject]@{ ServerRelativeUrl = "$($Facelift.sitePath)/Lists/$($spec.list)" }
        }
    }
    $state.Items += @{
        Id = $state.Items.Count + 1; FileLeafRef = $spec.name
        FileRef = "$($Facelift.sitePath)/SitePages/$($spec.name)"
        Description = $Facelift.portalMarker; CanvasContent1 = 'prior-canvas'; LayoutWebpartsContent = 'prior-layout'
        Title = $spec.title; PageLayoutType = 'Article'
        File = [pscustomobject]@{ Level = 'Published'; CheckOutType = 'None' }
    }
    $page = [pscustomobject]@{
        Sections = [System.Collections.Generic.List[object]]::new()
        Controls = [System.Collections.Generic.List[object]]::new()
    }
    $page | Add-Member ScriptMethod Save { Write-Call 'page-save' }
    $state.Pages[$spec.name] = $page
    $state.Views[$spec.list] = @(New-View $spec.view)
}
foreach ($spec in $Facelift.workspaceViews) {
    $state.Views[$spec.list] = @($state.Views[$spec.list] | Where-Object Title -ne $spec.title) + @(New-View $spec.title)
}
foreach ($name in @('Documents', 'ERP Staging', 'SiteAssets', 'HiddenDocs')) {
    $state.Lists += [pscustomobject]@{
        Id = $name; Title = $name; Hidden = ($name -eq 'HiddenDocs'); BaseTemplate = 101
        RootFolder = [pscustomobject]@{ ServerRelativeUrl = "$($Facelift.sitePath)/$name" }
    }
    $state.Views[$name] = @([pscustomobject]@{
        Id = 'original'; Title = 'All Documents'; DefaultView = $true
        ViewFields = @('DocIcon', 'LinkFilename', 'Modified'); ViewQuery = "<OrderBy><FieldRef Name='Modified'/></OrderBy>"
        RowLimit = 30; Paged = $true; Scope = 'DefaultValue'; CustomFormatter = ''; ViewType = 'HTML'
        Aggregations = ''; AggregationsStatus = 'Off'
        ServerRelativeUrl = "$($Facelift.sitePath)/$name/Forms/AllItems.aspx"
    })
}
switch ($Scenario) {
    'locked' { $state.Lock = @{ Id = 77; RunOwner = 'other-run' } }
    'conflict' { $state.Items[0].Description = 'Unrelated page' }
    'wrong-site' { $state.Web.Url = 'https://example.invalid/sites/wrong' }
    'approval' { $state.Lists[0].EnableModeration = $true }
    'draft' { $state.Items[0].File.Level = 'Draft' }
    'checkout' { $state.Items[0].File.CheckOutType = 'Online' }
    'custom-library' { $state.Views['Documents'][0].CustomFormatter = '{"additionalRowClass":"custom-owner-style"}' }
}
$errorText = $null
try {
    Invoke-Facelift -WhatIf:($Scenario -eq 'whatif') -Confirm:$false
    if ($Scenario -eq 'restore') {
        $backup = @(Get-ChildItem -LiteralPath $WorkingDirectory -Directory)[0].FullName
        $RestoreBackup = $backup
        Invoke-Facelift -Confirm:$false
    }
    if ($Scenario -eq 'repeat') {
        $state.FirstRunWrites = $state.Writes.Count
        Invoke-Facelift -Confirm:$false
    }
    if ($Scenario -eq 'restore-other-lock') {
        $backup = @(Get-ChildItem -LiteralPath $WorkingDirectory -Directory)[0].FullName
        $RestoreBackup = $backup
        $state.Lock = @{ Id = 789; RunOwner = 'different-run' }
        $state.FirstRunWrites = $state.Writes.Count
        Invoke-Facelift -Confirm:$false
    }
} catch { $errorText = $_.Exception.Message }
@{
    Error = $errorText; Writes = @($state.Writes); Homepage = $state.Web.RootFolder.WelcomePage
    Lock = $state.Lock; LibraryViews = $state.Views['Documents']; Nodes = $state.Nodes
    Page = $state.Pages['ERP-Overview.aspx']; Logo = $state.Web.SiteLogoUrl
    FirstRunWrites = $state.FirstRunWrites
} | ConvertTo-Json -Depth 30 | Set-Content -LiteralPath (Join-Path $WorkingDirectory 'result.json') -Encoding utf8
