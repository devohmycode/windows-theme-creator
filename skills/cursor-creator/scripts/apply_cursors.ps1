<#
.SYNOPSIS
    Shows the current Windows pointer scheme, applies a cursor set of the series, or restores the
    scheme that was there before.

.DESCRIPTION
    status   The scheme name, its 17 role files and the pointer size. Changes nothing.
    plan     What apply would write, next to the current values. Changes nothing.
    apply    The first time (or after a restore), records the current values (17 roles, scheme
             name, Scheme Source) in _source\cursor_assignments.json. Then registers the set under
             the name cursors.py gave it (read from its install.inf, e.g. "Fluent Modern Light") in
             HKCU\Control Panel\Cursors\Schemes, points the 17 roles at <style>\cursors\<form>[-<variant>]\*,
             and reloads the cursors (SystemParametersInfo SPI_SETCURSORS). Mouse Properties then
             shows the scheme by that name.
    restore  Writes the recorded values back, removes the schemes it added, reloads the cursors.
    Everything is under HKCU (no administrator rights); the files stay in the icons folder, so do
    not move them while the scheme is applied.

.EXAMPLE
    .\apply_cursors.ps1 plan -Style fluent -Form modern -Variant sky
    .\apply_cursors.ps1 apply -Style obsidian -Form modern
    .\apply_cursors.ps1 restore
#>
param(
    [Parameter(Position = 0)] [ValidateSet('status', 'plan', 'apply', 'restore')] [string]$Action = 'status',
    [string]$Style,
    [ValidateSet('classic', 'rounded', 'modern')] [string]$Form = 'classic',
    [string]$Variant,    # a color variant built apart (folder <form>-<variant>); none: the main accent
    [string]$Root = (Get-Location).Path
)
$ErrorActionPreference = 'Stop'

# Registry value names, in the order of a scheme string.
$Roles = 'Arrow', 'Help', 'AppStarting', 'Wait', 'Crosshair', 'IBeam', 'NWPen', 'No', 'SizeNS', 'SizeWE',
         'SizeNWSE', 'SizeNESW', 'SizeAll', 'UpArrow', 'Hand', 'Pin', 'Person'
$Animated = 'AppStarting', 'Wait'
$Key = 'HKCU:\Control Panel\Cursors'
$SchemesKey = 'HKCU:\Control Panel\Cursors\Schemes'
$Root = (Resolve-Path -LiteralPath $Root).ProviderPath
if ($Action -in 'plan','apply') {
    if ($Style -notmatch '^[a-z0-9][a-z0-9-]*$' -or ($Variant -and $Variant -notmatch '^[a-z0-9][a-z0-9-]*$')) {
        throw 'Give a style and optional variant from cursors.py plan.'
    }
    if ($Root.Contains(',')) { throw 'Windows uses commas to separate scheme paths. Choose a root without commas.' }
    $series = Join-Path $Root '_source\series.json'
    $main = 'sky'
    if (Test-Path -LiteralPath $series) {
        $accent = (Get-Content -LiteralPath $series -Raw -Encoding UTF8 | ConvertFrom-Json).cursors.accent
        if ($accent) { $main = if ($accent.StartsWith('#')) { 'custom' } else { ($accent -split '=')[0].Trim() } }
    }
    if ($Variant -eq $main) { $Variant = '' }
}
$Record = Join-Path $Root '_source\cursor_assignments.json'

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class PointerScheme {
    [DllImport("user32.dll", SetLastError = true)]
    static extern bool SystemParametersInfo(uint action, uint param, IntPtr vparam, uint flags);
    // SPI_SETCURSORS reloads the system cursors from the registry; SPIF_UPDATEINIFILE | SPIF_SENDCHANGE.
    public static bool Reload() { return SystemParametersInfo(0x0057, 0, IntPtr.Zero, 0x03); }
}
'@

$SetFolder = if ($Variant) { "$Form-$Variant" } else { $Form }

function Get-RoleFile([string]$style, [string]$role) {
    $ext = if ($Animated -contains $role) { '.ani' } else { '.cur' }
    Join-Path $Root "$style\cursors\$SetFolder\$($role.ToLower())$ext"
}

function Get-SchemeName {
    # the name cursors.py gave the set ("Fluent Modern Light"), as written in its install.inf
    $inf = Join-Path $Root "$Style\cursors\$SetFolder\install.inf"
    $line = Get-Content -LiteralPath $inf -Encoding Ascii | Where-Object { $_ -match '^SCHEME_NAME\s*=\s*"(.+)"' } | Select-Object -First 1
    if (-not $line) { throw "No SCHEME_NAME in $inf (run cursors.py inf)." }
    [void]($line -match '"(.+)"')
    $name = $Matches[1]
    if ($name -notmatch '^[a-zA-Z0-9][a-zA-Z0-9 -]*$') { throw 'Invalid scheme name.' }
    $name
}

function Get-Current {
    $item = Get-Item $Key
    $values = [ordered]@{}   # not $roles: PowerShell names ignore case, it would hide $Roles
    foreach ($r in $Roles) { $values[$r] = [string]$item.GetValue($r, '', 'DoNotExpandEnvironmentNames') }
    [ordered]@{
        scheme       = [string]$item.GetValue('', '')
        present      = @($item.GetValueNames())
        schemeSource = $item.GetValue('Scheme Source', $null)
        roles        = $values
    }
}

function Get-StyleFiles {
    if (-not $Style) { throw "Give the style: -Style obsidian [-Form modern] [-Variant sky] (a set built by cursors.py)." }
    $files = foreach ($r in $Roles) { Get-RoleFile $Style $r }
    $missing = @($files | Where-Object { -not (Test-Path -LiteralPath $_) })
    if ($missing.Count) { throw "Missing (run cursors.py build first): $($missing -join ', ')" }
    if (Test-Path -LiteralPath $SchemesKey) {
        $existing = (Get-Item -LiteralPath $SchemesKey).GetValue($schemeName, $null, 'DoNotExpandEnvironmentNames')
        if ($null -ne $existing -and $existing -ne ($files -join ',')) {
            throw "A different scheme named '$schemeName' exists. Choose another name."
        }
    }
    , $files
}

function Save-Record($rec) {
    $json = $rec | ConvertTo-Json -Depth 6
    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($Record))
    $temp = "$Record.$([guid]::NewGuid()).tmp"
    [IO.File]::WriteAllText($temp, $json, [Text.UTF8Encoding]::new($false))
    if ([IO.File]::Exists($Record)) {
        [IO.File]::Replace($temp, $Record, [NullString]::Value)
    } else {
        [IO.File]::Move($temp, $Record)
    }
}

function Set-Role([string]$name, [string]$value) {
    New-ItemProperty -Path $Key -Name $name -Value $value -PropertyType ExpandString -Force | Out-Null
}

$schemeName = if ($Action -in 'plan','apply') { Get-SchemeName } else { '' }

switch ($Action) {
    'status' {
        $cur = Get-Current
        "Scheme: '$($cur.scheme)' (Scheme Source = $($cur.schemeSource))"
        "Pointer size (CursorBaseSize): $((Get-Item $Key).GetValue('CursorBaseSize', 32)) px"
        foreach ($r in $Roles) { '{0,-12} {1}' -f $r, $cur.roles[$r] }
        if (Test-Path -LiteralPath $Record) {
            $rec = Get-Content -LiteralPath $Record -Raw -Encoding UTF8 | ConvertFrom-Json
            if (-not $rec.restored) { "Applied by this skill; 'restore' brings back '$($rec.saved.scheme)'." }
        }
    }
    'plan' {
        $files = Get-StyleFiles
        $cur = Get-Current
        "Would register the scheme '$schemeName' and set (now -> then):"
        for ($i = 0; $i -lt $Roles.Count; $i++) {
            '{0,-12} {1}' -f $Roles[$i], $cur.roles[$Roles[$i]]
            '{0,-12} -> {1}' -f '', $files[$i]
        }
    }
    'apply' {
        $files = Get-StyleFiles
        $rec = $null
        if (Test-Path -LiteralPath $Record) { $rec = Get-Content -LiteralPath $Record -Raw -Encoding UTF8 | ConvertFrom-Json }
        if (-not $rec -or $rec.restored) {
            $rec = [pscustomobject]@{ saved = (Get-Current); savedAt = (Get-Date).ToString('s'); added = @(); applied = @(); restored = $null }
        }
        if (-not $rec.PSObject.Properties['managed']) {
            Add-Member -InputObject $rec -MemberType NoteProperty -Name managed -Value @()
        }
        $paths = $files -join ','
        $newScheme = -not (Test-Path -LiteralPath $SchemesKey) -or
            ($null -eq (Get-Item -LiteralPath $SchemesKey).GetValue($schemeName, $null))
        Save-Record $rec
        if ($newScheme) {
            if (-not (Test-Path $SchemesKey)) { New-Item -Path $SchemesKey | Out-Null }
            New-ItemProperty -Path $SchemesKey -Name $schemeName -Value $paths -PropertyType ExpandString | Out-Null
            $rec.managed = @($rec.managed) + [pscustomobject]@{ name = $schemeName; paths = $paths }
            Save-Record $rec
        }
        for ($i = 0; $i -lt $Roles.Count; $i++) { Set-Role $Roles[$i] $files[$i] }
        Set-ItemProperty -Path $Key -Name '(default)' -Value $schemeName
        New-ItemProperty -Path $Key -Name 'Scheme Source' -Value 1 -PropertyType DWord -Force | Out-Null
        $rec.applied = @($rec.applied) + [pscustomobject]@{ style = $Style; form = $Form; variant = $Variant; scheme = $schemeName; at = (Get-Date).ToString('s') }
        Save-Record $rec
        if (-not [PointerScheme]::Reload()) { throw "SystemParametersInfo(SPI_SETCURSORS) failed." }
        "Applied '$schemeName'. Restore the previous scheme ('$($rec.saved.scheme)') with: apply_cursors.ps1 restore"
    }
    'restore' {
        if (-not (Test-Path -LiteralPath $Record)) { "Nothing to restore: no cursor set was applied by this skill."; return }
        $rec = Get-Content -LiteralPath $Record -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($rec.restored) { "Already restored on $($rec.restored)."; return }
        foreach ($r in $Roles) {
            if ($null -ne $rec.saved.present -and $rec.saved.present -notcontains $r) {
                Remove-ItemProperty -Path $Key -Name $r -ErrorAction SilentlyContinue
            } else {
                Set-Role $r ([string]$rec.saved.roles.$r)
            }
        }
        if ($null -ne $rec.saved.present -and $rec.saved.present -notcontains '') {
            Remove-ItemProperty -Path $Key -Name '(default)' -ErrorAction SilentlyContinue
        } else {
            Set-ItemProperty -Path $Key -Name '(default)' -Value ([string]$rec.saved.scheme)
        }
        if ($null -ne $rec.saved.schemeSource) {
            New-ItemProperty -Path $Key -Name 'Scheme Source' -Value ([int]$rec.saved.schemeSource) -PropertyType DWord -Force | Out-Null
        } else {
            Remove-ItemProperty -Path $Key -Name 'Scheme Source' -ErrorAction SilentlyContinue
        }
        if (Test-Path -LiteralPath $SchemesKey) {
            foreach ($entry in $rec.managed) {
                $actual = (Get-Item -LiteralPath $SchemesKey).GetValue($entry.name, $null, 'DoNotExpandEnvironmentNames')
                if ($actual -and $actual -eq $entry.paths) {
                    Remove-ItemProperty -LiteralPath $SchemesKey -Name $entry.name
                }
            }
        }
        if (-not [PointerScheme]::Reload()) { throw "SystemParametersInfo(SPI_SETCURSORS) failed." }
        $rec.restored = (Get-Date).ToString('s')
        Save-Record $rec
        "Restored '$($rec.saved.scheme)'."
    }
}
