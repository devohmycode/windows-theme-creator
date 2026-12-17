# Run only against the isolated mock script created by test_cursor_creator.py.
param($Sample, $Workspace)
$ErrorActionPreference = 'Stop'
if ((Get-Content -LiteralPath $Sample -Raw) -match 'HKCU:|user32|PointerScheme|Add-Type') { throw 'Expected a mock' }
$state = @{ '' = 'Initial'; Arrow = 'before.cur'; 'Scheme Source' = 2 }
$schemes = @{}
$folder = Join-Path $Workspace 'ink\cursors\modern'
[void][IO.Directory]::CreateDirectory($folder)
'SCHEME_NAME = "Ink Test"' | Set-Content -Encoding Ascii -LiteralPath (Join-Path $folder 'install.inf')
function Test-Path($LiteralPath) {
    if ($LiteralPath -like 'MockDrive:*' -or $LiteralPath -match '\.(cur|ani)$') { return $true }
    [IO.File]::Exists($LiteralPath)
}
function Get-Item([Alias('LiteralPath')]$Path) {
    $values = if ($Path -like '*Schemes') { $schemes } else { $state }
    $item = [pscustomobject]@{ values = $values }
    Add-Member -InputObject $item -MemberType ScriptMethod -Name GetValue -Value {
        param($name, $fallback)
        if ($this.values.ContainsKey($name)) { return $this.values[$name] }
        $fallback
    }
    Add-Member -InputObject $item -MemberType ScriptMethod -Name GetValueNames -Value { $this.values.Keys }
    $item
}
function New-ItemProperty($Path,$Name,$Value,$PropertyType,[switch]$Force) {
    if (-not [IO.File]::Exists((Join-Path $Workspace '_source\cursor_assignments.json'))) { throw 'Missing backup' }
    (Get-Item $Path).values[$Name] = $Value
}
function Set-ItemProperty($Path,$Name,$Value) { $state[''] = $Value }
function Remove-ItemProperty([Alias('LiteralPath')]$Path,$Name,$ErrorAction) {
    (Get-Item $Path).values.Remove($Name)
}
function Invoke-MockAction($Mode) {
    & $Sample $Mode -Root $Workspace -Style ink -Form modern -Variant sky
}
Invoke-MockAction plan
if ($schemes.Count -or $state.Arrow -ne 'before.cur') { throw 'Plan changed state' }
$schemes['Ink Test'] = 'another scheme'
try {
    Invoke-MockAction apply
    throw 'Conflict was ignored'
} catch {
    if ($_.Exception.Message -notlike '*different scheme*') { throw }
}
$schemes.Clear()
Invoke-MockAction apply
$paths = $schemes['Ink Test']
if ($state.Arrow -notlike '*\modern\arrow.cur' -or -not $paths) { throw 'Main accent lookup failed' }
Invoke-MockAction apply
Invoke-MockAction restore
if ($schemes.Count -or $state.Count -ne 3 -or $state.Arrow -ne 'before.cur' -or $state[''] -ne 'Initial') {
    throw 'Original values were not restored'
}
$schemes['Ink Test'] = $paths
Invoke-MockAction apply
Invoke-MockAction restore
if ($schemes['Ink Test'] -ne $paths) { throw 'Removed a pre-existing identical scheme' }
$schemes.Clear()
Invoke-MockAction apply
$schemes['Ink Test'] = 'edited externally'
Invoke-MockAction restore
if ($schemes['Ink Test'] -ne 'edited externally') { throw 'Removed an edited scheme' }
