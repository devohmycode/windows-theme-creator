<#
.SYNOPSIS
    Scans, updates, restores and refreshes Windows desktop and Start Menu application shortcuts.

.DESCRIPTION
    Supports .lnk shortcuts via WScript.Shell and .url Internet shortcuts via [InternetShortcut]
    IconFile/IconIndex entries. Never launches a shortcut and never modifies executable binaries.
    Compatible with both Windows PowerShell 5.1 and PowerShell 7+.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory, Position = 0)]
    [ValidateSet('scan', 'apply', 'restore', 'refresh', 'inspect')]
    [string]$Action,
    [string]$BatchFile,
    [string]$RootsFile,
    [switch]$WhatIf,
    [switch]$RestartExplorer
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

if (-not ('IconApplier.Native' -as [type])) {
    Add-Type -Namespace IconApplier -Name Native -MemberDefinition @'
[DllImport("shell32.dll")]
public static extern void SHChangeNotify(int eventId, uint flags, IntPtr item1, IntPtr item2);
[DllImport("shell32.dll", EntryPoint = "SHChangeNotify", CharSet = CharSet.Unicode)]
public static extern void SHChangeNotifyPath(int eventId, uint flags, string item1, IntPtr item2);
'@
}

$Wsh = New-Object -ComObject WScript.Shell
$Utf8NoBom = [System.Text.UTF8Encoding]::new($false)

function Test-IsAdmin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]$id
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-DefaultRoots {
    return [ordered]@{
        Desktop       = [Environment]::GetFolderPath('Desktop')
        PublicDesktop = [Environment]::GetFolderPath('CommonDesktopDirectory')
        StartMenu     = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
        StartMenuAll  = Join-Path $env:ProgramData 'Microsoft\Windows\Start Menu\Programs'
    }
}

function Get-ScanRoots {
    if ($RootsFile) {
        $raw = Get-Content -LiteralPath $RootsFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $map = [ordered]@{}
        foreach ($prop in $raw.PSObject.Properties) {
            $map[$prop.Name] = [string]$prop.Value
        }
        return $map
    }
    return Get-DefaultRoots
}

function Get-UrlShortcutInfo([string]$Path) {
    $lines = [System.IO.File]::ReadAllLines($Path)
    $inSection = $false
    $url = ''
    $iconFile = ''
    $iconIndex = ''
    foreach ($line in $lines) {
        if ($line -match '^\s*\[(.+)\]\s*$') {
            $inSection = ($Matches[1] -eq 'InternetShortcut')
            continue
        }
        if (-not $inSection) { continue }
        if ($line -match '^\s*URL\s*=(.*)$') { $url = $Matches[1].Trim() }
        elseif ($line -match '^\s*IconFile\s*=(.*)$') { $iconFile = $Matches[1].Trim() }
        elseif ($line -match '^\s*IconIndex\s*=(.*)$') { $iconIndex = $Matches[1].Trim() }
    }
    $icon = if ($iconFile) {
        if ($iconIndex -ne '') { "$iconFile,$iconIndex" } else { "$iconFile,0" }
    } else {
        ''
    }
    return [pscustomobject]@{
        target = $url
        icon   = $icon
    }
}

function Set-UrlShortcutIcon([string]$Path, [string]$Value) {
    $lines = [System.Collections.Generic.List[string]]::new()
    foreach ($line in [System.IO.File]::ReadAllLines($Path)) {
        [void]$lines.Add($line)
    }
    $iconFile = ''
    $iconIndex = '0'
    if ($Value -and $Value -ne ',0') {
        $comma = $Value.LastIndexOf(',')
        if ($comma -gt 0) {
            $iconFile = $Value.Substring(0, $comma).Trim()
            $iconIndex = $Value.Substring($comma + 1).Trim()
            if (-not $iconIndex) { $iconIndex = '0' }
        } else {
            $iconFile = $Value.Trim()
        }
    }
    $out = [System.Collections.Generic.List[string]]::new()
    $inSection = $false
    $foundSection = $false
    $written = $false
    foreach ($line in $lines) {
        if ($line -match '^\s*\[(.+)\]\s*$') {
            if ($inSection -and -not $written -and $iconFile) {
                [void]$out.Add("IconFile=$iconFile")
                [void]$out.Add("IconIndex=$iconIndex")
                $written = $true
            }
            $inSection = ($Matches[1] -eq 'InternetShortcut')
            if ($inSection) { $foundSection = $true }
            [void]$out.Add($line)
            continue
        }
        if ($inSection -and $line -match '^\s*(IconFile|IconIndex)\s*=') {
            continue
        }
        [void]$out.Add($line)
    }
    if (-not $foundSection) {
        [void]$out.Add('[InternetShortcut]')
        $inSection = $true
    }
    if ($inSection -and -not $written -and $iconFile) {
        [void]$out.Add("IconFile=$iconFile")
        [void]$out.Add("IconIndex=$iconIndex")
    }
    $text = ($out -join "`r`n") + "`r`n"
    [System.IO.File]::WriteAllText($Path, $text, $Utf8NoBom)
}

function Get-ShortcutIcon([string]$Path, [string]$Format) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    if ($Format -eq 'url' -or $Path -match '\.url$') {
        return (Get-UrlShortcutInfo $Path).icon
    }
    return [string]($Wsh.CreateShortcut($Path).IconLocation)
}

function Set-ShortcutIcon([string]$Path, [string]$Value, [string]$Format) {
    if ($Format -eq 'url' -or $Path -match '\.url$') {
        Set-UrlShortcutIcon $Path $Value
        return
    }
    $link = $Wsh.CreateShortcut($Path)
    $link.IconLocation = $Value
    $link.Save()
}

function Test-Uninstaller([string]$Name, [string]$Target) {
    if ($Name -match '(?i)\b(uninstall|desinstall|d[ée]sinstall)') { return $true }
    if ($Target -and $Target -match '(?i)\\(unins\d*|uninstall[^\\]*)\.exe$') { return $true }
    return $false
}

function Invoke-Scan {
    $isAdmin = Test-IsAdmin
    $roots = Get-ScanRoots
    $items = [System.Collections.Generic.List[object]]::new()
    foreach ($place in $roots.Keys) {
        $dir = $roots[$place]
        if (-not $dir -or -not (Test-Path -LiteralPath $dir -PathType Container)) { continue }
        $scope = if ($place -in 'Desktop', 'PublicDesktop') { 'desktop' } else { 'start-menu' }
        $shared = ($place -in 'PublicDesktop', 'StartMenuAll')
        $recurse = ($place -like 'StartMenu*')
        $files = Get-ChildItem -LiteralPath $dir -File -Recurse:$recurse -ErrorAction SilentlyContinue |
            Where-Object { $_.Extension -in '.lnk', '.url' }
        foreach ($f in $files) {
            if ([bool]($f.Attributes -band [System.IO.FileAttributes]::ReparsePoint)) { continue }
            $format = $f.Extension.TrimStart('.').ToLowerInvariant()
            $target = ''
            $arguments = ''
            $icon = ''
            $readable = $true
            $readError = $null
            try {
                if ($format -eq 'lnk') {
                    $link = $Wsh.CreateShortcut($f.FullName)
                    $target = [string]$link.TargetPath
                    $arguments = [string]$link.Arguments
                    $icon = [string]$link.IconLocation
                } else {
                    $info = Get-UrlShortcutInfo $f.FullName
                    $target = [string]$info.target
                    $icon = [string]$info.icon
                }
            } catch {
                $readable = $false
                $readError = $_.Exception.Message
            }
            if ($readable -and (Test-Uninstaller $f.BaseName $target)) { continue }
            $exe = ''
            if ($format -eq 'lnk' -and $target -and -not $arguments -and $target -match '\.exe$') {
                $exe = [System.IO.Path]::GetFileNameWithoutExtension($target)
            }
            $packaged = ($format -eq 'lnk' -and -not $target -and $readable)
            [void]$items.Add([ordered]@{
                name          = $f.BaseName
                path          = $f.FullName
                place         = $place
                scope         = $scope
                format        = $format
                target        = $target
                arguments     = $arguments
                exe           = $exe
                icon          = $icon
                shared        = $shared
                requiresAdmin = ($shared -and -not $isAdmin)
                packaged      = $packaged
                readable      = $readable
                error         = $readError
            })
        }
    }
    return [ordered]@{
        isAdmin = $isAdmin
        roots   = $roots
        items   = @($items)
    }
}

function Invoke-Inspect {
    if (-not $BatchFile -or -not (Test-Path -LiteralPath $BatchFile -PathType Leaf)) {
        throw "Batch file not found: $BatchFile"
    }
    $requests = @(Get-Content -LiteralPath $BatchFile -Raw -Encoding UTF8 | ConvertFrom-Json)
    $results = [System.Collections.Generic.List[object]]::new()
    foreach ($req in $requests) {
        $path = [string]$req.path
        $format = if ($req.format) { [string]$req.format } elseif ($path -match '\.url$') { 'url' } else { 'lnk' }
        $exists = Test-Path -LiteralPath $path -PathType Leaf
        $current = $null
        $err = $null
        if ($exists) {
            try { $current = Get-ShortcutIcon $path $format }
            catch { $err = $_.Exception.Message }
        }
        [void]$results.Add([ordered]@{
            path    = $path
            exists  = $exists
            current = $current
            error   = $err
        })
    }
    return [ordered]@{ results = @($results) }
}

function Invoke-Apply {
    if (-not $BatchFile -or -not (Test-Path -LiteralPath $BatchFile -PathType Leaf)) {
        throw "Batch file not found: $BatchFile"
    }
    $requests = @(Get-Content -LiteralPath $BatchFile -Raw -Encoding UTF8 | ConvertFrom-Json)
    $results = [System.Collections.Generic.List[object]]::new()
    $updated = [System.Collections.Generic.List[string]]::new()
    foreach ($req in $requests) {
        $path = [string]$req.path
        $iconPath = [string]$req.iconPath
        $format = if ($req.format) { [string]$req.format } elseif ($path -match '\.url$') { 'url' } else { 'lnk' }
        $desired = "$iconPath,0"
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            [void]$results.Add([ordered]@{
                path     = $path
                iconPath = $iconPath
                data     = $desired
                status   = 'failed'
                error    = "Shortcut not found: $path"
            })
            continue
        }
        if (-not (Test-Path -LiteralPath $iconPath -PathType Leaf)) {
            [void]$results.Add([ordered]@{
                path     = $path
                iconPath = $iconPath
                data     = $desired
                status   = 'failed'
                error    = "Icon file not found: $iconPath"
            })
            continue
        }
        try {
            $current = Get-ShortcutIcon $path $format
            if ($current -eq $desired) {
                [void]$results.Add([ordered]@{
                    path     = $path
                    iconPath = $iconPath
                    data     = $desired
                    previous = $current
                    status   = 'unchanged'
                })
                continue
            }
            if ($WhatIf) {
                [void]$results.Add([ordered]@{
                    path     = $path
                    iconPath = $iconPath
                    data     = $desired
                    previous = $current
                    status   = 'planned'
                })
                continue
            }
            Set-ShortcutIcon $path $desired $format
            [void]$updated.Add($path)
            [void]$results.Add([ordered]@{
                path     = $path
                iconPath = $iconPath
                data     = $desired
                previous = $current
                status   = 'applied'
            })
        } catch {
            [void]$results.Add([ordered]@{
                path     = $path
                iconPath = $iconPath
                data     = $desired
                status   = 'failed'
                error    = $_.Exception.Message
            })
        }
    }
    if (-not $WhatIf -and $updated.Count -gt 0) {
        foreach ($p in $updated) {
            [IconApplier.Native]::SHChangeNotifyPath(0x00002000, 0x1005, $p, [IntPtr]::Zero)
        }
    }
    return [ordered]@{ results = @($results) }
}

function Invoke-Restore {
    if (-not $BatchFile -or -not (Test-Path -LiteralPath $BatchFile -PathType Leaf)) {
        throw "Batch file not found: $BatchFile"
    }
    $requests = @(Get-Content -LiteralPath $BatchFile -Raw -Encoding UTF8 | ConvertFrom-Json)
    $results = [System.Collections.Generic.List[object]]::new()
    $updated = [System.Collections.Generic.List[string]]::new()
    foreach ($req in $requests) {
        $path = [string]$req.path
        $expected = [string]$req.expected
        $previous = if ($null -ne $req.previous) { [string]$req.previous } else { '' }
        $adopted = [bool]$req.adopted
        $format = if ($req.format) { [string]$req.format } elseif ($path -match '\.url$') { 'url' } else { 'lnk' }
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            [void]$results.Add([ordered]@{ path = $path; status = 'gone' })
            continue
        }
        try {
            $current = Get-ShortcutIcon $path $format
            if ($expected -and $current -ne $expected) {
                [void]$results.Add([ordered]@{
                    path   = $path
                    status = 'left'
                    detail = 'changed since apply: left as is'
                })
                continue
            }
            $restoreValue = if ($adopted -or -not $previous) {
                if ($format -eq 'url') { '' } else { ',0' }
            } else {
                $previous
            }
            if ($WhatIf) {
                [void]$results.Add([ordered]@{
                    path   = $path
                    from   = $current
                    to     = $restoreValue
                    status = 'planned'
                })
                continue
            }
            Set-ShortcutIcon $path $restoreValue $format
            [void]$updated.Add($path)
            [void]$results.Add([ordered]@{
                path   = $path
                from   = $current
                to     = $restoreValue
                status = 'restored'
            })
        } catch {
            [void]$results.Add([ordered]@{
                path   = $path
                status = 'failed'
                error  = $_.Exception.Message
            })
        }
    }
    if (-not $WhatIf -and $updated.Count -gt 0) {
        foreach ($p in $updated) {
            [IconApplier.Native]::SHChangeNotifyPath(0x00002000, 0x1005, $p, [IntPtr]::Zero)
        }
    }
    return [ordered]@{ results = @($results) }
}

function Invoke-Refresh {
    $steps = [System.Collections.Generic.List[object]]::new()
    $ie4 = Join-Path $env:windir 'System32\ie4uinit.exe'
    if ($WhatIf) {
        [void]$steps.Add([ordered]@{ step = 'SHChangeNotify'; status = 'planned' })
        [void]$steps.Add([ordered]@{ step = 'ie4uinit -show'; status = 'planned' })
        return [ordered]@{ steps = @($steps) }
    }
    [IconApplier.Native]::SHChangeNotify(0x08000000, 0x1000, [IntPtr]::Zero, [IntPtr]::Zero)
    [void]$steps.Add([ordered]@{ step = 'SHChangeNotify'; status = 'done' })
    if (Test-Path -LiteralPath $ie4 -PathType Leaf) {
        $proc = Start-Process -FilePath $ie4 -ArgumentList '-show' -WindowStyle Hidden -Wait -PassThru
        $st = if ($proc.ExitCode -eq 0) { 'done' } else { 'failed' }
        [void]$steps.Add([ordered]@{ step = 'ie4uinit -show'; status = $st; detail = "exit code $($proc.ExitCode)" })
    } else {
        [void]$steps.Add([ordered]@{ step = 'ie4uinit -show'; status = 'skipped'; detail = 'ie4uinit.exe not found' })
    }
    if ($RestartExplorer) {
        Get-Process -Name explorer -ErrorAction SilentlyContinue | Stop-Process -Force
        $deadline = (Get-Date).AddSeconds(6)
        while (-not (Get-Process -Name explorer -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline) {
            Start-Sleep -Milliseconds 300
        }
        if (-not (Get-Process -Name explorer -ErrorAction SilentlyContinue)) {
            Start-Process explorer.exe
        }
        [void]$steps.Add([ordered]@{ step = 'restart File Explorer'; status = 'done' })
    }
    return [ordered]@{ steps = @($steps) }
}

$output = switch ($Action) {
    'scan'    { Invoke-Scan }
    'inspect' { Invoke-Inspect }
    'apply'   { Invoke-Apply }
    'restore' { Invoke-Restore }
    'refresh' { Invoke-Refresh }
}

ConvertTo-Json -InputObject $output -Depth 10 -Compress
