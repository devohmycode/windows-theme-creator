# Run in a fresh -NoProfile PowerShell process. Changes require -Write.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Apply','Restore')][string]$Action,
    [string]$Bundle,
    [ValidateSet('dark','light')][string]$Mode,
    [string]$ProfilePath = $PROFILE.CurrentUserCurrentHost,
    [switch]$Write
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Get-ContentDigest([byte[]]$Bytes) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { [BitConverter]::ToString($sha.ComputeHash($Bytes)).Replace('-', '').ToLowerInvariant() }
    finally { $sha.Dispose() }
}

function Read-ProfileBytes([string]$Path) {
    if ([IO.File]::Exists($Path)) {
        if ((Get-Item -LiteralPath $Path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw 'Linked profiles and backups require manual review.'
        }
        return ,([IO.File]::ReadAllBytes($Path))
    }
    return ,([byte[]]@())
}

function Get-ProfileTree([string]$Text) {
    $tokens = $null
    $errors = $null
    $tree = [Management.Automation.Language.Parser]::ParseInput($Text, [ref]$tokens, [ref]$errors)
    if ($errors.Count -gt 0) { throw 'Profile syntax requires manual review.' }
    return $tree
}

function Set-PromptText([string]$Text, [string]$Line) {
    $tree = Get-ProfileTree $Text
    if ($Text -match '(?im)^\s*# SIG # Begin signature block' -or $tree.BeginBlock -or $tree.ProcessBlock) {
        throw 'Signed or structured profiles require manual review.'
    }
    $calls = @($tree.FindAll({
        param($node)
        ($node -is [Management.Automation.Language.CommandAst] -and
            $node.GetCommandName() -match '(?i)(^|[\\/])(oh-my-posh(\.exe)?|Set-PoshPrompt|starship(\.exe)?)$') -or
        ($node -is [Management.Automation.Language.FunctionDefinitionAst] -and
            $node.Name -match '(?i)(^|:)prompt$')
    }, $true))
    if ($calls.Count -gt 1) { throw 'Multiple prompt initializers require manual review.' }
    if ($calls.Count -eq 1) {
        $pipeline = $calls[0].Parent
        $extent = $pipeline.Extent
        if ($pipeline -isnot [Management.Automation.Language.PipelineAst] -or
            $pipeline.Parent -ne $tree.EndBlock -or $extent.StartLineNumber -ne $extent.EndLineNumber -or
            $pipeline.PipelineElements.Count -ne 2 -or
            $extent.Text -notmatch '^oh-my-posh(?:\.exe)?\s+init\s+(?:pwsh|powershell)(?:\s+--config\s+.+)?\s*\|\s*(?:Invoke-Expression|iex)$') {
            throw 'The existing prompt is custom or conditional. Review it manually.'
        }
        $result = $Text.Substring(0,$extent.StartOffset) + $Line + $Text.Substring($extent.EndOffset)
    } else {
        if ($Text -match '(?im)^(?!\s*#).*(oh-my-posh|starship|Set-PoshPrompt)') {
            throw 'Unrecognized prompt setup requires manual review.'
        }
        $nl = if ($Text.Contains([char]10) -and !$Text.Contains([char]13)) { [string][char]10 } else { [Environment]::NewLine }
        if ($Text.Length -and !$Text.EndsWith([string][char]10)) { $Text += $nl }
        $result = $Text + $Line + $nl
    }
    $null = Get-ProfileTree $result
    return $result
}

function Get-OriginalProfile([string]$Directory, [string]$Hash) {
    if (![IO.Directory]::Exists($Directory)) { return }
    $files = [IO.Directory]::GetFiles($Directory, "$Hash.*.backup")
    if ($files.Length -gt 1) { throw 'Multiple matching backups require manual review.' }
    if ($files.Length -eq 1) {
        $data = Read-ProfileBytes $files[0]
        if ([IO.Path]::GetFileName($files[0]) -ne "$Hash.$(Get-ContentDigest $data).backup") {
            throw 'Backup integrity check failed.'
        }
        return ,$data
    }
}

function Save-NewFile([string]$Path, [byte[]]$Bytes) {
    if ([IO.File]::Exists($Path)) {
        if ((Get-ContentDigest (Read-ProfileBytes $Path)) -ne (Get-ContentDigest $Bytes)) {
            throw 'A theme or backup has changed. Refusing to overwrite it.'
        }
        return
    }
    $stream = [IO.File]::Open($Path, 'CreateNew', 'Write', 'None')
    try { $stream.Write($Bytes, 0, $Bytes.Length) } finally { $stream.Dispose() }
}

$target = [IO.Path]::GetFullPath($ProfilePath)
if ([IO.Path]::GetFileName($target) -ne 'Microsoft.PowerShell_profile.ps1') {
    throw 'Choose the current user console host profile.'
}
$root = [IO.Path]::GetDirectoryName($target)
$store = Join-Path $root 'terminal-creator'
if ((Test-Path -LiteralPath $store) -and
    ((Get-Item -LiteralPath $store -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'Linked theme directory requires manual review.'
}
$exists = [IO.File]::Exists($target)
$before = Read-ProfileBytes $target
$prior = Get-ContentDigest $before
$remove = $false
$encoding = [Text.UTF8Encoding]::new($false,$true)
if ($Action -eq 'Apply') {
    if (!$Bundle -or !$Mode) { throw 'Specify -Bundle and -Mode.' }
    $exe = (Get-Command oh-my-posh.exe -CommandType Application | Select-Object -First 1).Source
    $json = & python -B "$PSScriptRoot/terminal.py" export-posh $Bundle --mode $Mode
    if ($LASTEXITCODE -ne 0 -or !$json) { throw 'Theme verification failed.' }
    $bytes = $encoding.GetBytes(($json -join [char]10) + [char]10)
    $id = Get-ContentDigest $bytes
    $theme = Join-Path $store "$id.omp.json"
    $line = 'oh-my-posh init pwsh --config "$PSScriptRoot/terminal-creator/' + $id + '.omp.json" | Invoke-Expression'
    $offset = 0
    if ($before.Length -ge 3 -and $before[0] -eq 239 -and $before[1] -eq 187 -and $before[2] -eq 191) {
        $offset = 3
        $encoding = [Text.UTF8Encoding]::new($true,$true)
    } elseif ($before.Length -ge 2 -and $before[0] -eq 255 -and $before[1] -eq 254) {
        $offset = 2
        $encoding = [Text.UnicodeEncoding]::new($false,$true,$true)
    }
    $text = $encoding.GetString($before,$offset,$before.Length-$offset)
    if ($text.Contains([char]0)) { throw 'Unsupported profile encoding.' }
    $updated = Set-PromptText $text $line
    [byte[]]$after = $encoding.GetPreamble() + $encoding.GetBytes($updated)
    $next = Get-ContentDigest $after
    Write-Output "Apply $Mode to $target with $theme"
    if (!$Write) { Write-Output 'Preview only. No files written.'; return }
    $null = [IO.Directory]::CreateDirectory($store)
    Save-NewFile $theme $bytes
    $render = & $exe print primary --shell pwsh --config $theme --terminal-width 110 --status 7 --plain
    if ($LASTEXITCODE -ne 0 -or ($render -join ' ') -notmatch '! 7' -or ($render -join ' ') -match 'CONFIG ERROR|TEMPLATE ERROR') {
        throw 'Oh My Posh could not render this theme. Profile unchanged.'
    }
    if ($prior -eq $next) { Write-Output 'Theme already active.'; return }
    # Keep one original across successive theme changes.
    $original = Get-OriginalProfile $store $prior
    if (!$exists -or $null -eq $original) {
        [byte[]]$original = @([byte]$exists) + $before
    }
    $saved = Get-OriginalProfile $store $next
    if ($null -ne $saved -and (Get-ContentDigest $saved) -ne (Get-ContentDigest $original)) {
        throw 'A different original is already associated with this profile. Review the backups.'
    }
    $backup = Join-Path $store "$next.$(Get-ContentDigest $original).backup"
    Save-NewFile $backup $original
    Write-Output "Original profile backup: $backup"
} else {
    $original = Get-OriginalProfile $store $prior
    if (!$exists -or $null -eq $original) {
        throw 'No matching backup. Profile may have changed since activation.'
    }
    $backup = Join-Path $store "$prior.$(Get-ContentDigest $original).backup"
    if (!$original.Length -or $original[0] -gt 1) { throw 'Invalid backup.' }
    $remove = $original[0] -eq 0
    [byte[]]$after = [byte[]]::new($original.Length - 1)
    [Array]::Copy($original,1,$after,0,$after.Length)
    Write-Output "Restore $target from $backup"
    if (!$Write) { Write-Output 'Preview only. No files written.'; return }
}
$tmp = Join-Path $root ([IO.Path]::GetRandomFileName())
try {
    if (!$remove) { Save-NewFile $tmp $after }
    if ([IO.File]::Exists($target) -ne $exists -or (Get-ContentDigest (Read-ProfileBytes $target)) -ne $prior) {
        throw 'Concurrent profile edit. Aborting.'
    }
    if ($remove) { [IO.File]::Delete($target) }
    elseif ($exists) {
        $rollback = Join-Path $root ([IO.Path]::GetRandomFileName())
        [IO.File]::Replace($tmp, $target, $rollback)
        if ((Get-ContentDigest (Read-ProfileBytes $rollback)) -ne $prior) {
            throw "Concurrent edit during replacement. Preserve and inspect $rollback."
        }
        [IO.File]::Delete($rollback)
    }
    else { [IO.File]::Move($tmp,$target) }
} finally {
    if ([IO.File]::Exists($tmp)) { [IO.File]::Delete($tmp) }
}
Write-Output 'Done. Open a new PowerShell session.'
