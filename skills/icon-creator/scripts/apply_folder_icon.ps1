<#
.SYNOPSIS
    Applies an .ico icon to a folder (desktop.ini), or removes it.

.DESCRIPTION
    Does what the "Customize" tab of a folder's properties does, reversibly:
    - writes IconResource in the [.ShellClassInfo] section of desktop.ini, keeping the rest of the
      file (localized names of special folders, etc.) and recording the previous icon;
    - saves desktop.ini as Unicode, hidden and system;
    - marks the folder as a system folder (PathMakeSystemFolder) so that File Explorer reads desktop.ini;
    - leaves the "downloaded from the Internet" mark (Mark-of-the-Web) alone: since the June 2026
      security update Windows ignores a desktop.ini it does not trust, so when the icon or an existing
      desktop.ini carries the mark the script stops and says so; -Unblock removes the mark from those
      two files only, once the user has checked where they come from;
    - notifies File Explorer so that it redraws the folder.
    -Remove restores the previous icon (or the standard one) and undoes what the script added.

.PARAMETER Folder
    Folder to customize.
.PARAMETER Icon
    .ico file. Without -Copy, desktop.ini points to its full path: do not move it afterwards.
.PARAMETER Copy
    Copies the icon into the folder (hidden file folder-icon.ico) and refers to it with a relative
    path: the folder keeps its icon when it is moved or copied to another drive.
.PARAMETER Remove
    Removes the icon set by this script.
.PARAMETER Unblock
    Removes the "downloaded from the Internet" mark from the icon and desktop.ini when they carry it.
    Without it, a marked file stops the script. Use it only for files the user trusts.

.EXAMPLE
    .\apply_folder_icon.ps1 -Folder D:\Projects -Icon C:\Icons\Projects.ico
.EXAMPLE
    .\apply_folder_icon.ps1 -Folder D:\Projects -Remove
#>
param(
    [Parameter(Mandatory)] [string]$Folder,
    [string]$Icon,
    [switch]$Copy,
    [switch]$Remove,
    [switch]$Unblock
)
$ErrorActionPreference = 'Stop'

if (-not (Test-Path -LiteralPath $Folder -PathType Container)) { throw "Folder not found: $Folder" }
$Folder = (Resolve-Path -LiteralPath $Folder).ProviderPath
$ini = Join-Path $Folder 'desktop.ini'
$copied = Join-Path $Folder 'folder-icon.ico'
$keys = 'IconResource', 'IconFile', 'IconIndex'

if (-not ('IconCreator.Shell' -as [type])) {
    Add-Type -Namespace IconCreator -Name Shell -MemberDefinition @'
[DllImport("shlwapi.dll", CharSet = CharSet.Unicode)] public static extern bool PathMakeSystemFolder(string path);
[DllImport("shlwapi.dll", CharSet = CharSet.Unicode)] public static extern bool PathUnmakeSystemFolder(string path);
[DllImport("shell32.dll", CharSet = CharSet.Unicode)] public static extern void SHChangeNotify(int eventId, uint flags, string item1, IntPtr item2);
'@
}

function Get-IniLines {
    # the comma keeps PowerShell from unrolling the list (empty, it would become $null)
    $list = [System.Collections.Generic.List[string]]::new()
    if (Test-Path -LiteralPath $ini) { $list.AddRange([string[]]@(Get-Content -LiteralPath $ini -Force)) }
    return , $list
}

function Find-Section($lines) {
    # Returns (start, end) of [.ShellClassInfo]; start = -1 when missing
    $start = -1
    for ($k = 0; $k -lt $lines.Count; $k++) {
        if ($lines[$k] -match '^\s*\[\.ShellClassInfo\]\s*$') { $start = $k; break }
    }
    if ($start -lt 0) { return -1, -1 }
    $end = $lines.Count
    for ($k = $start + 1; $k -lt $lines.Count; $k++) { if ($lines[$k] -match '^\s*\[') { $end = $k; break } }
    return $start, $end
}

function Get-Values($lines, $start, $end) {
    $v = @{}
    for ($k = $start + 1; $k -lt $end; $k++) {
        if ($lines[$k] -match '^\s*([^=;]+?)\s*=(.*)$') { $v[$Matches[1]] = $Matches[2] }
    }
    return $v
}

function Remove-Keys($lines, $start, $end, $names) {
    for ($k = $end - 1; $k -gt $start; $k--) {
        if ($lines[$k] -match '^\s*([^=;]+?)\s*=' -and $names -contains $Matches[1]) { $lines.RemoveAt($k) }
    }
}

function Test-Marked([string]$path) {
    # the Zone.Identifier stream is the "downloaded from the Internet" mark
    return [bool](Get-Item -LiteralPath $path -Stream 'Zone.Identifier' -Force -ErrorAction SilentlyContinue)
}

function Confirm-Unmarked([string]$path, [string]$what) {
    if (-not (Test-Path -LiteralPath $path) -or -not (Test-Marked $path)) { return }
    if (-not $Unblock) {
        throw ("$what is marked as downloaded from the Internet ($path): Windows ignores a folder icon " +
               "set through such a file. Nothing changed. Check that it comes from a source you trust, " +
               "then run again with -Unblock to remove the mark from it.")
    }
    Unblock-File -LiteralPath $path
    Write-Output "Removed the downloaded-from-the-Internet mark from $path (-Unblock)."
}

function Save-IniLines($lines) {
    if (Test-Path -LiteralPath $ini) { (Get-Item -LiteralPath $ini -Force).Attributes = 'Normal' }
    [IO.File]::WriteAllLines($ini, [string[]]$lines, [Text.UnicodeEncoding]::new($false, $true))
    (Get-Item -LiteralPath $ini -Force).Attributes = 'Hidden, System, Archive'
}

function Update-Explorer {
    [IconCreator.Shell]::SHChangeNotify(0x00002000, 0x1005, $Folder, [IntPtr]::Zero)               # SHCNE_UPDATEITEM
    [IconCreator.Shell]::SHChangeNotify(0x00001000, 0x1005, (Split-Path $Folder), [IntPtr]::Zero)  # SHCNE_UPDATEDIR
}

$lines = Get-IniLines
$start, $end = Find-Section $lines

if ($Remove) {
    if ($start -lt 0) { Write-Output "No custom icon in $Folder."; return }
    $v = Get-Values $lines $start $end
    $current = $v['IconResource']
    Remove-Keys $lines $start $end ($keys + ($keys | ForEach-Object { "${_}Previous" }))
    $restored = foreach ($k in $keys) { if ($v.ContainsKey("${k}Previous") -and $v["${k}Previous"].Trim()) { "$k=$($v["${k}Previous"])" } }
    foreach ($r in $restored) { $lines.Insert($start + 1, $r) }
    if ($current -match '^folder-icon\.ico,' -and (Test-Path -LiteralPath $copied)) {
        (Get-Item -LiteralPath $copied -Force).Attributes = 'Normal'
        Remove-Item -LiteralPath $copied
    }
    $useful = @($lines | Where-Object { $_.Trim() -and $_ -notmatch '^\s*\[\.ShellClassInfo\]\s*$' })
    if ($useful.Count -eq 0) {
        (Get-Item -LiteralPath $ini -Force).Attributes = 'Normal'
        Remove-Item -LiteralPath $ini
        [void][IconCreator.Shell]::PathUnmakeSystemFolder($Folder)
        Write-Output "Icon removed; desktop.ini deleted (it only held the icon)."
    } else {
        Save-IniLines $lines
        Write-Output "Icon removed; desktop.ini kept:"
        Get-Content -LiteralPath $ini -Force
    }
    Update-Explorer
    return
}

if (-not $Icon) { throw "Give -Icon (or -Remove)." }
if (-not (Test-Path -LiteralPath $Icon -PathType Leaf)) { throw "Icon not found: $Icon" }
$Icon = (Resolve-Path -LiteralPath $Icon).ProviderPath
Confirm-Unmarked $Icon 'The icon'
Confirm-Unmarked $ini 'desktop.ini'

if ($Copy) {
    if ((Test-Path -LiteralPath $copied) -and -not ((Get-Item -LiteralPath $copied -Force).Attributes -band [IO.FileAttributes]::Hidden)) {
        throw "$copied already exists and was not set by this script: nothing changed."
    }
    if (Test-Path -LiteralPath $copied) { (Get-Item -LiteralPath $copied -Force).Attributes = 'Normal' }
    Copy-Item -LiteralPath $Icon -Destination $copied -Force
    (Get-Item -LiteralPath $copied -Force).Attributes = 'Hidden, System, Archive'
    $value = 'folder-icon.ico,0'
} else {
    $value = "$Icon,0"
}

if ($start -lt 0) {
    if ($lines.Count -and $lines[$lines.Count - 1].Trim()) { $lines.Add('') }
    $lines.Add('[.ShellClassInfo]')
    $start, $end = Find-Section $lines
}
$v = Get-Values $lines $start $end
$alreadyRecorded = $v.Keys | Where-Object { $_ -like '*Previous' }
if (-not $alreadyRecorded) {
    # first application by this script: record the original icon to be able to restore it.
    # No icon, or one from the icons folder (set by an older version of this script, which kept no
    # record then): record an empty original, so that a later icon change does not take this
    # script's own icon for the original.
    $current = if ($v.ContainsKey('IconResource')) { $v['IconResource'] } elseif ($v.ContainsKey('IconFile')) { $v['IconFile'] }
    $currentFile = if ($current) { ($current -replace ',\s*-?\d+\s*$', '').Trim().Trim('"') }
    $ours = $currentFile -and ($currentFile -eq 'folder-icon.ico' -or [IO.Path]::GetDirectoryName($currentFile) -eq (Split-Path $Icon))
    if (-not $current -or $ours) { $lines.Insert($start + 1, 'IconResourcePrevious=') }
    else { foreach ($k in $keys) { if ($v.ContainsKey($k)) { $lines.Insert($start + 1, "${k}Previous=$($v[$k])") } } }
    $start, $end = Find-Section $lines
}
Remove-Keys $lines $start $end $keys
$lines.Insert($start + 1, "IconResource=$value")
Save-IniLines $lines
[void][IconCreator.Shell]::PathMakeSystemFolder($Folder)
Update-Explorer

Write-Output "Icon applied to $Folder. desktop.ini:"
Get-Content -LiteralPath $ini -Force
Write-Output "Folder attributes: $((Get-Item -LiteralPath $Folder -Force).Attributes)"
