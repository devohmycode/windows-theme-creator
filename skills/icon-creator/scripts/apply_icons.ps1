<#
.SYNOPSIS
    Applies the series icons to folders, programs, Store apps, file types, drives and system objects,
    records every change and undoes it. Command line for people, -Json for a graphical interface.

.DESCRIPTION
    Each kind of target has its own Windows mechanism, all per user (no administrator rights,
    except for the shortcuts shared by all users):

      folder    desktop.ini of the folder (through apply_folder_icon.ps1)
      program   icon of the program's shortcuts (.lnk): Start menu, desktop, pinned taskbar
      filetype  DefaultIcon of the ProgId that File Explorer uses for the extension
                (HKCU\Software\Classes\<ProgId>\DefaultIcon; "unknown" = unregistered types)
      drive     HKCU\Software\Classes\Applications\Explorer.exe\Drives\<letter>\DefaultIcon
      system    HKCU\...\Explorer\CLSID\{...}\DefaultIcon, what "Desktop icon settings" writes
                (ThisPC, User, Network, ControlPanel, RecycleBinEmpty, RecycleBinFull)
      storeapp  Windows does not let a packaged (Store) app's own icon change: a new shortcut
                <Start menu>\Programs\<Name>.lnk that opens shell:AppsFolder\<AUMID>, with the icon
                (-Desktop: a copy on the desktop too); remove deletes it

    The icons folder (it holds _source/series.json and one folder per style) is, in order: -IconsDir,
    the ICON_CREATOR_ROOT environment variable, the current folder when it holds _source/series.json,
    <current folder>/Icons when it does, <Pictures>/Icons. targets, inventory and refresh work without one.

    Every change is recorded with the value it replaced in _source/assignments.json: remove puts
    back exactly what was there, and leaves alone what someone else changed in the meantime.

.PARAMETER Action
    apply     applies -Icon to -Kind/-Target (again: changes the icon, keeps the original value)
    remove    undoes the assignment of -Kind/-Target, or every assignment with -All
    status    state of every assignment: applied, partial, drifted, missing
    reapply   applies again the assignments that drifted (app update, new shortcut, new default app)
    targets   candidate targets of -Kind with their current icon and a suggested icon
    icons     icons of the series with their shape (of -Style, else of the main style)
    styles    the styles of the series: folder, number of icons, the main one
    inventory everything on this PC that can get an icon (programs, Store apps, installed programs
              without a shortcut, file types, drives, system objects, known folders), each with its
              current icon, a suggested series icon and a logo search term; written to -Out
    refresh   makes File Explorer draw the icons again (association change, ie4uinit -show);
              -RestartExplorer also restarts File Explorer (pinned taskbar icons)
    serve     answers requests read from standard input, one JSON object per line ({"action": "targets",
              "kind": "program", ...}, the parameters in camelCase; "items" for a batch), one JSON line
              each: a front end keeps one PowerShell running instead of starting one per request
.PARAMETER Target
    folder: path, %VARIABLE%\... or shell:Downloads. program: shortcut name ("Google Chrome"), exe
    name (chrome.exe), exe path or .lnk path. filetype: .pdf (or "unknown"). drive: C. system: ThisPC.
    storeapp: the app's name as Start shows it (Get-StartApps) or its AUMID (Microsoft.WindowsCalculator_8wekyb3d8bbwe!App).
.PARAMETER Icon
    Name of a series icon (Games) or path of an .ico file.
.PARAMETER IconsDir
    The icons folder; without it, see the order above.
.PARAMETER Style
    The style whose folder an icon name is looked up in (<icons folder>/<style>/<Name>.ico); default: the
    main style of series.json. The root of the icons folder is the fallback.
.PARAMETER Copy
    folder only: copies the icon into the folder (see apply_folder_icon.ps1).
.PARAMETER Unblock
    folder only: lets apply_folder_icon.ps1 remove the "downloaded from the Internet" mark from the
    icon and desktop.ini (without it, a marked file stops the folder's apply). Only for trusted files.
.PARAMETER Force
    filetype only: replaces the icon of a type that draws each file's own icon (.exe, .lnk...).
.PARAMETER Desktop
    storeapp only: also puts the shortcut on the desktop.
.PARAMETER Batch
    apply / remove: a JSON file holding an array of {kind, target, icon, copy, force, desktop} (remove:
    {kind, target}), done in one run; an item that fails gets status "failed" and an error, the others go on.
.PARAMETER Out
    inventory: the JSON file to write (default <icons folder>/_source/inventory.json).
.PARAMETER RestartExplorer
    refresh: also restarts File Explorer (the taskbar and the desktop disappear for a moment).
.PARAMETER WhatIf
    Shows what would change, changes nothing.
.PARAMETER Json
    Machine output (UTF-8 JSON array) for a graphical interface; errors as {"error": "..."}.

.EXAMPLE
    pwsh -File apply_icons.ps1 apply -Kind filetype -Target .pdf -Icon FilePdf
.EXAMPLE
    pwsh -File apply_icons.ps1 apply -Kind program -Target chrome.exe -Icon Chrome -WhatIf
.EXAMPLE
    pwsh -File apply_icons.ps1 targets -Kind drive -Json
.EXAMPLE
    pwsh -File apply_icons.ps1 inventory -Out inventory.json
.EXAMPLE
    pwsh -File apply_icons.ps1 apply -Kind storeapp -Target "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App" -Icon Calculator -WhatIf
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory, Position = 0)]
    [ValidateSet('apply', 'remove', 'status', 'reapply', 'targets', 'inventory', 'refresh', 'icons', 'styles', 'serve')]
    [string]$Action,
    [ValidateSet('folder', 'program', 'filetype', 'drive', 'system', 'storeapp')]
    [string]$Kind,
    [string]$Target,
    [string]$Icon,
    [string]$IconsDir,
    [string]$Style,
    [switch]$Copy,
    [switch]$Unblock,
    [switch]$All,
    [switch]$Force,
    [switch]$Desktop,
    [string]$Batch,
    [string]$Out,
    [switch]$RestartExplorer,
    [switch]$WhatIf,
    [switch]$Json
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)

if (-not ('IconApply.Native' -as [type])) {
    Add-Type -Namespace IconApply -Name Native -MemberDefinition @'
[DllImport("shlwapi.dll", CharSet = CharSet.Unicode)]
public static extern int AssocQueryStringW(int flags, int str, string assoc, string extra, System.Text.StringBuilder outBuf, ref uint outLen);
[DllImport("shell32.dll")]
public static extern void SHChangeNotify(int eventId, uint flags, IntPtr item1, IntPtr item2);
[DllImport("shell32.dll", EntryPoint = "SHChangeNotify", CharSet = CharSet.Unicode)]
public static extern void SHChangeNotifyPath(int eventId, uint flags, string item1, IntPtr item2);

// ProgId -> extensions that may use it (HKCR default and OpenWithProgids, user choice), from the registry alone.
// Written in C#: the same loop in PowerShell takes seconds over the ~3000 extensions.
public static System.Collections.Generic.Dictionary<string, System.Collections.Generic.HashSet<string>> ExtensionIndex()
{
    var cmp = StringComparer.OrdinalIgnoreCase;
    var index = new System.Collections.Generic.Dictionary<string, System.Collections.Generic.HashSet<string>>(cmp);
    Action<string, string> add = (progId, ext) =>
    {
        if (string.IsNullOrEmpty(progId)) return;
        System.Collections.Generic.HashSet<string> set;
        if (!index.TryGetValue(progId, out set)) index[progId] = set = new System.Collections.Generic.HashSet<string>(cmp);
        set.Add(ext);
    };
    var hkcr = Microsoft.Win32.Registry.ClassesRoot;
    foreach (var name in hkcr.GetSubKeyNames())
    {
        if (!name.StartsWith(".")) continue;
        using (var k = hkcr.OpenSubKey(name)) { if (k != null) add(k.GetValue("") as string, name); }
        using (var k = hkcr.OpenSubKey(name + "\\OpenWithProgids")) { if (k != null) foreach (var p in k.GetValueNames()) add(p, name); }
    }
    const string fileExts = "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts";
    var hkcu = Microsoft.Win32.Registry.CurrentUser;
    using (var fe = hkcu.OpenSubKey(fileExts))
    {
        if (fe != null) foreach (var name in fe.GetSubKeyNames())
        {
            foreach (var sub in new[] { "UserChoice", "UserChoiceLatest\\ProgId" })
                using (var k = hkcu.OpenSubKey(fileExts + "\\" + name + "\\" + sub)) { if (k != null) add(k.GetValue("ProgId") as string, name); }
            using (var k = hkcu.OpenSubKey(fileExts + "\\" + name + "\\OpenWithProgids")) { if (k != null) foreach (var p in k.GetValueNames()) add(p, name); }
        }
    }
    return index;
}
'@
}

$Kinds = 'folder', 'program', 'filetype', 'drive', 'system', 'storeapp'
$HKCU = [Microsoft.Win32.Registry]::CurrentUser
$Wsh = New-Object -ComObject WScript.Shell
$FolderScript = Join-Path $PSScriptRoot 'apply_folder_icon.ps1'
$ClsidKey = 'Software\Microsoft\Windows\CurrentVersion\Explorer\CLSID'
$DrivesKey = 'Software\Classes\Applications\Explorer.exe\Drives'

$SystemObjects = [ordered]@{
    ThisPC          = @{ clsid = '{20D04FE0-3AEA-1069-A2D8-08002B30309D}'; value = '' }
    User            = @{ clsid = '{59031A47-3F72-44A7-89C5-5595FE6B30EE}'; value = '' }
    Network         = @{ clsid = '{F02C1A0D-BE21-4350-88B0-7367FC96EF3C}'; value = '' }
    ControlPanel    = @{ clsid = '{5399E694-6CE5-4D6C-8FCE-1D8870FDCBA0}'; value = '' }
    RecycleBinEmpty = @{ clsid = '{645FF040-5081-101B-9F08-00AA002F954E}'; value = 'empty' }
    RecycleBinFull  = @{ clsid = '{645FF040-5081-101B-9F08-00AA002F954E}'; value = 'full' }
}
$KnownFolders = [ordered]@{
    Desktop = 'shell:Desktop'; Documents = 'shell:Personal'; Downloads = 'shell:Downloads'
    Music = 'shell:My Music'; Pictures = 'shell:My Pictures'; Videos = 'shell:My Video'
    Favorites = 'shell:Favorites'; Contacts = 'shell:Contacts'; Links = 'shell:Links'
    Searches = 'shell:Searches'; SavedGames = 'shell:SavedGames'; OneDrive = 'shell:OneDrive'
    User = 'shell:Profile'
}
# suggested icon per extension ("unknown" = types no program is registered for)
$FileTypeIcons = [ordered]@{
    FileText        = '.txt .log .md .ini .cfg .rtf'
    FileImage       = '.png .jpg .jpeg .gif .bmp .webp .tif .tiff .heic .avif'
    FileVideo       = '.mp4 .mkv .avi .mov .wmv .webm .m4v'
    FileAudio       = '.mp3 .flac .wav .ogg .m4a .aac .wma .opus'
    FileArchive     = '.zip .7z .rar .tar .gz .bz2 .xz .cab'
    FilePdf         = '.pdf'
    FileCode        = '.py .rs .cs .tsx .js .jsx .json .xml .html .css .ps1 .sh .c .cpp .h .java .go .toml .yaml .yml .sql'
    FileSpreadsheet = '.xlsx .xls .csv .ods'
    FileExecutable  = '.msi .bat .cmd'
    File            = 'unknown'
}
# more types the inventory lists when a program is registered for them
$MoreFileTypes = [ordered]@{
    FileDocument     = '.docx .doc .odt'
    FilePresentation = '.pptx .ppt .odp'
    FileEbook        = '.epub .mobi .djvu'
    FileFont         = '.ttf .otf .woff .woff2'
    FileDiskImage    = '.iso .img .vhd .vhdx'
    FileVector       = '.svg .ai .eps'
    FileDesign       = '.psd .xcf .kra'
    File3D           = '.blend .obj .fbx .stl .3mf .glb'
    FileEmail        = '.eml .msg'
    FileCalendar     = '.ics'
    FileContact      = '.vcf'
    FileTorrent      = '.torrent'
    FilePackage      = '.jar .apk .appx .msix .msixbundle .nupkg .whl'
    FileDatabase     = '.db .sqlite .mdb .accdb'
    FileSubtitle     = '.srt .ass .vtt'
    FileCertificate  = '.cer .crt .pfx'
    FileNotebook     = '.ipynb'
    FilePlaylist     = '.m3u .m3u8 .pls'
}
$VendorPattern = '^(Google|Microsoft|Windows|Adobe|NVIDIA|MSI|Logi|Mozilla)\s+'
# names Windows gives its own packages, and the English name an icon of the series would have
$PackageNames = @{
    ZuneMusic = 'MediaPlayer'; ZuneVideo = 'MoviesTv'; WindowsCalculator = 'Calculator'; WindowsAlarms = 'Clock'
    WindowsCamera = 'Camera'; WindowsStore = 'Store'; WindowsTerminal = 'Terminal'; WindowsNotepad = 'Notepad'
    ScreenSketch = 'SnippingTool'; MicrosoftStickyNotes = 'StickyNotes'; BingWeather = 'Weather'; BingNews = 'News'
    YourPhone = 'PhoneLink'; GamingApp = 'Xbox'; XboxGamingOverlay = 'GameBar'; WindowsFeedbackHub = 'FeedbackHub'
    MicrosoftOfficeHub = 'Microsoft365'; OutlookForWindows = 'Outlook'; Todos = 'ToDo'; WindowsSoundRecorder = 'SoundRecorder'
    MicrosoftSolitaireCollection = 'Solitaire'; PowerAutomateDesktop = 'PowerAutomate'; MicrosoftEdge = 'Edge'
    immersivecontrolpanel = 'Settings'; windowscommunicationsapps = 'Mail'; SecHealthUI = 'WindowsSecurity'
    WindowsMaps = 'Maps'; Getstarted = 'Tips'; GetHelp = 'GetHelp'; DevHome = 'DevHome'; Paint = 'Paint'
}
# entries of the Uninstall keys that are parts of other programs, not programs one opens
$NoiseProgram = '(?i)redistributable|runtime|\bsdk\b|\bdrivers?\b|update for|hotfix|security update|targeting pack|language pack|intellisense|bootstrapper|prerequisites?|\bkb\d{6,}\b|vcredist|\bmanifest\b'

# ---------------------------------------------------------------- icons folder, state

function Get-PicturesDir {
    $p = [Environment]::GetFolderPath('MyPictures')
    if ($p) { return $p }
    return Join-Path $env:USERPROFILE 'Pictures'
}

function Test-IconsRoot([string]$dir) { $dir -and (Test-Path -LiteralPath (Join-Path $dir '_source/series.json') -PathType Leaf) }

function Resolve-IconsDir {
    # the order of paths.py: -IconsDir, ICON_CREATOR_ROOT, the current folder, <current folder>/Icons, <Pictures>/Icons
    foreach ($given in @(@{ value = $IconsDir; from = '-IconsDir' }, @{ value = $env:ICON_CREATOR_ROOT; from = 'ICON_CREATOR_ROOT' })) {
        if (-not $given.value) { continue }
        $p = [Environment]::ExpandEnvironmentVariables($given.value)
        if (-not (Test-Path -LiteralPath $p -PathType Container)) { throw "Icons folder not found: $p (given by $($given.from))." }
        return (Resolve-Path -LiteralPath $p).ProviderPath
    }
    $here = $PWD.ProviderPath
    foreach ($c in @($here, (Join-Path $here 'Icons'))) { if (Test-IconsRoot $c) { return (Resolve-Path -LiteralPath $c).ProviderPath } }
    $global = Join-Path (Get-PicturesDir) 'Icons'
    if (Test-Path -LiteralPath $global -PathType Container) { return (Resolve-Path -LiteralPath $global).ProviderPath }
    return $null
}
$Root = Resolve-IconsDir
$RootHelp = "Icons folder not found: no _source/series.json in $($PWD.ProviderPath) or in its Icons folder, and no $(Join-Path (Get-PicturesDir) 'Icons'). " +
    'Give -IconsDir <folder>, set $env:ICON_CREATOR_ROOT to it, or run the script from it.'
function Assert-Root { if (-not $Root) { $e = [InvalidOperationException]::new($RootHelp); $e.Data['code'] = 'noroot'; throw $e } }
$StatePath = if ($Root) { Join-Path $Root '_source/assignments.json' }

function Read-State {
    if (-not $StatePath -or -not (Test-Path -LiteralPath $StatePath)) { return @{ version = 1; createdKeys = @(); assignments = @() } }
    $s = Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json -AsHashtable
    $s.createdKeys = @($s.createdKeys); $s.assignments = @($s.assignments)
    return $s
}
function Save-State {
    if ($WhatIf) { return }
    Assert-Root
    $dir = Split-Path $StatePath -Parent
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    # written beside it, then renamed over it: a reader (another PowerShell in serve mode) never sees half a file
    $tmp = "$StatePath.tmp"
    $State | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $tmp -Encoding utf8NoBOM
    Move-Item -LiteralPath $tmp -Destination $StatePath -Force
}
$State = Read-State

function Get-SeriesFile {
    if (-not $Root) { return @{ icons = @{} } }
    $p = Join-Path $Root '_source/series.json'
    if (Test-Path -LiteralPath $p) { return Get-Content -LiteralPath $p -Raw | ConvertFrom-Json -AsHashtable }
    return @{ icons = @{} }
}
function Initialize-Series {
    # read for each request in serve mode: the series and its folders change while the app runs
    $script:SeriesFile = Get-SeriesFile
    $script:Series = if ($SeriesFile.icons) { $SeriesFile.icons } else { @{} }
    $script:StyleName = if ($Style) { $Style } else { $SeriesFile.style }
    # the series' names without case, for the suggestions
    $script:SeriesByName = [Collections.Generic.Dictionary[string, string]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach ($k in $Series.Keys) { $SeriesByName[($k -replace '[^A-Za-z0-9]', '')] = $k }
}
Initialize-Series

function Get-IconDirs([string]$style = $StyleName) {
    # where an icon name is looked up: the folder of the style, then, for the main style only, the root (its icons
    # from before the style folders)
    $dirs = @()
    if (-not $Root) { return , $dirs }
    if ($style) { $d = Join-Path $Root $style; if (Test-Path -LiteralPath $d -PathType Container) { $dirs += $d } }
    if (-not $style -or $style -eq $SeriesFile.style) { $dirs += $Root }
    return , $dirs
}

function Find-IconFile([string]$name, [string]$style = $StyleName) {
    foreach ($d in (Get-IconDirs $style)) { $p = Join-Path $d "$name.ico"; if (Test-Path -LiteralPath $p -PathType Leaf) { return $p } }
    return $null
}

function Get-StyleOf([string]$iconPath) {
    # the style an applied icon belongs to: its folder's name, or the main style for an icon at the root
    $folder = Split-Path (Split-Path $iconPath -Parent) -Leaf
    if (@($SeriesFile.styles) -contains $folder) { return $folder }
    return $SeriesFile.style
}

function Get-Shape([string]$name) {
    if (-not $Series.ContainsKey($name)) { return $null }
    $s = $Series[$name].shape; if ($s) { $s } else { 'folder' }
}

function Resolve-Icon([string]$name) {
    if (-not $name) { throw 'Give -Icon: a series name such as Games, or the path of an .ico file.' }
    if ([IO.Path]::IsPathRooted($name)) {
        $p = if ($name -match '\.ico$') { $name } else { "$name.ico" }
        if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "Icon not found: $p" }
    } else {
        $p = Find-IconFile ($name -replace '\.ico$', '')
        if (-not $p) { throw "Icon not found: $name ($((Get-IconDirs) -join ', '))" }
    }
    return (Resolve-Path -LiteralPath $p).ProviderPath
}

function Find-SeriesIcon([string]$name, [string]$shape) {
    # series icon whose name matches (case and punctuation ignored), of the given shape
    $n = $name -replace '[^A-Za-z0-9]', ''
    if (-not $n -or -not $SeriesByName.ContainsKey($n)) { return $null }
    $k = $SeriesByName[$n]
    if ((Get-Shape $k) -eq $shape -and (Find-IconFile $k)) { return $k }
    return $null
}

# ---------------------------------------------------------------- Windows helpers

function Get-Assoc([int]$what, [string]$assoc) {
    # 3 = friendly type name, 15 = default icon, 20 = ProgId, as File Explorer resolves them; kept for the request
    if (-not $script:AssocCache) { $script:AssocCache = [Collections.Generic.Dictionary[string, string]]::new([StringComparer]::OrdinalIgnoreCase) }
    $key = "$what|$assoc"
    if ($AssocCache.ContainsKey($key)) { return $AssocCache[$key] }
    $sb = [Text.StringBuilder]::new(2048); [uint32]$n = 2048
    $value = if ([IconApply.Native]::AssocQueryStringW(0, $what, $assoc, $null, $sb, [ref]$n) -eq 0) { $sb.ToString() } else { $null }
    $AssocCache[$key] = $value
    return $value
}

function Get-RegValue([string]$key, [string]$name) {
    $k = $HKCU.OpenSubKey($key)
    if (-not $k) { return $null }
    try {
        if ($k.GetValueNames() -notcontains $name) { return $null }
        return @{ kind = [string]$k.GetValueKind($name); data = [string]$k.GetValue($name, $null, 'DoNotExpandEnvironmentNames') }
    } finally { $k.Close() }
}

function Set-RegValue([string]$key, [string]$name, $value) {
    # $value: @{kind; data}, or $null to delete the value
    if ($null -eq $value) {
        $k = $HKCU.OpenSubKey($key, $true)
        if ($k) { try { if ($k.GetValueNames() -contains $name) { $k.DeleteValue($name) } } finally { $k.Close() } }
        return
    }
    $k = $HKCU.CreateSubKey($key)
    try { $k.SetValue($name, $value.data, [Microsoft.Win32.RegistryValueKind]$value.kind) } finally { $k.Close() }
}

function Add-CreatedKeys([string]$key) {
    # remembers the keys this script creates, to delete them once they are empty again
    $path = ''
    foreach ($part in $key.Split('\')) {
        $path = if ($path) { "$path\$part" } else { $part }
        $k = $HKCU.OpenSubKey($path)
        if ($k) { $k.Close() } elseif ($State.createdKeys -notcontains $path) { $State.createdKeys += $path }
    }
}

function Remove-CreatedKeys {
    $keep = @()
    foreach ($key in @($State.createdKeys | Sort-Object Length -Descending)) {
        $k = $HKCU.OpenSubKey($key)
        if (-not $k) { continue }
        $empty = $k.SubKeyCount -eq 0 -and $k.ValueCount -eq 0; $k.Close()
        if ($empty) { $HKCU.DeleteSubKey($key) } else { $keep += $key }
    }
    $State.createdKeys = $keep
}

function Sync-RecycleDefault([string]$key, $before, $after) {
    # Windows copies "empty" or "full" into the default value as the bin fills or empties: follow it
    $def = Get-RegValue $key ''
    if ($def -and $before -and $def.data -eq $before.data) {
        Set-RegValue $key '' $(if ($after) { @{ kind = $def.kind; data = $after.data } } else { $null })
    }
}

function Get-FolderIcon([string]$folder) {
    $ini = Join-Path $folder 'desktop.ini'
    if (-not (Test-Path -LiteralPath $ini)) { return $null }
    $in = $false; $v = @{}
    foreach ($line in Get-Content -LiteralPath $ini -Force) {
        if ($line -match '^\s*\[(.+)\]\s*$') { $in = $Matches[1] -eq '.ShellClassInfo'; continue }
        if ($in -and $line -match '^\s*(IconResource|IconFile|IconIndex)\s*=(.*)$') { $v[$Matches[1]] = $Matches[2].Trim() }
    }
    if ($v.IconResource) { return $v.IconResource }
    if ($v.IconFile) { return "$($v.IconFile),$(if ($v.IconIndex) { $v.IconIndex } else { 0 })" }
    return $null
}

function Resolve-FolderTarget([string]$t) {
    if ($t -like 'shell:*') {
        if (-not $script:ShellApp) { $script:ShellApp = New-Object -ComObject Shell.Application }
        $ns = $ShellApp.Namespace($t)
        if (-not $ns) { throw "Unknown shell folder: $t" }
        $t = $ns.Self.Path
    }
    $t = [Environment]::ExpandEnvironmentVariables($t)
    if (-not (Test-Path -LiteralPath $t -PathType Container)) { throw "Folder not found: $t" }
    $p = (Resolve-Path -LiteralPath $t).ProviderPath
    if ($p.Length -gt 3) { $p = $p.TrimEnd('\') }
    return $p
}

function Get-ShortcutRoots {
    [ordered]@{
        StartMenu     = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
        StartMenuAll  = Join-Path $env:ProgramData 'Microsoft\Windows\Start Menu\Programs'
        Desktop       = [Environment]::GetFolderPath('Desktop')
        PublicDesktop = [Environment]::GetFolderPath('CommonDesktopDirectory')
        Taskbar       = Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar'
    }
}

function Get-Shortcuts {
    $roots = Get-ShortcutRoots
    foreach ($place in $roots.Keys) {
        $dir = $roots[$place]
        if (-not $dir -or -not (Test-Path -LiteralPath $dir)) { continue }
        foreach ($f in Get-ChildItem -LiteralPath $dir -Filter *.lnk -File -Recurse:($place -like 'StartMenu*') -ErrorAction SilentlyContinue) {
            $l = $Wsh.CreateShortcut($f.FullName)
            [pscustomobject]@{ name = $f.BaseName; place = $place; path = $f.FullName; target = $l.TargetPath; arguments = $l.Arguments; icon = $l.IconLocation }
        }
    }
}

function Find-Shortcuts([string]$t) {
    if ($t -match '\.lnk$') {
        if (-not (Test-Path -LiteralPath $t -PathType Leaf)) { throw "Shortcut not found: $t" }
        $p = (Resolve-Path -LiteralPath $t).ProviderPath; $l = $Wsh.CreateShortcut($p)
        return , @([pscustomobject]@{ name = [IO.Path]::GetFileNameWithoutExtension($p); place = 'File'; path = $p; target = $l.TargetPath; arguments = $l.Arguments; icon = $l.IconLocation })
    }
    $exp = [Environment]::ExpandEnvironmentVariables($t)
    $byPath = $exp -match '[\\/]'
    $byExe = -not $byPath -and $exp -match '\.exe$'
    $full = if ($byPath) { [IO.Path]::GetFullPath($exp) }
    $own = Get-StoreShortcutPaths
    return , @(Get-Shortcuts | Where-Object { -not $own.Contains($_.path) } | Where-Object {
            if ($byPath) { $_.target -and [IO.Path]::GetFullPath($_.target) -eq $full }
            elseif ($byExe) { $_.target -and [IO.Path]::GetFileName($_.target) -eq $exp }
            else { $_.name -eq $t }
        })
}

function Get-StoreShortcutPaths {
    # the shortcuts storeapp assignments created: they belong to those, not to -Kind program
    $set = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach ($a in $State.assignments) { if ($a.kind -eq 'storeapp') { foreach ($c in $a.changes) { [void]$set.Add($c.path) } } }
    return , $set
}

function Get-StartAppList {
    # what Start lists under All apps; a packaged app's AppID is its AUMID (<PackageFamilyName>!<AppId>)
    if ($script:StartApps) { return $script:StartApps }
    $list = try { @(Get-StartApps -ErrorAction Stop | ForEach-Object { [pscustomobject]@{ name = $_.Name; appId = $_.AppID } }) } catch {
        $sh = New-Object -ComObject Shell.Application
        @($sh.Namespace('shell:AppsFolder').Items() | ForEach-Object { [pscustomobject]@{ name = $_.Name; appId = $_.Path } })
    }
    $script:StartApps = $list
    return $list
}

function Resolve-StoreApp([string]$t) {
    $t = $t.Trim()
    if ($t -like 'shell:AppsFolder\*') { $t = $t.Substring('shell:AppsFolder\'.Length) }
    $apps = Get-StartAppList
    $hit = @($apps | Where-Object { $_.appId -eq $t })
    if (-not $hit) { $hit = @($apps | Where-Object { $_.name -eq $t }) }
    if ($hit.Count -gt 1) {
        $packaged = @($hit | Where-Object { $_.appId -like '*!*' })
        if ($packaged.Count -ne 1) { throw "Several Start apps are named '$t': give the AUMID ($($hit.appId -join ', '))." }
        $hit = $packaged
    }
    if ($hit) { return @{ appId = $hit[0].appId; name = $hit[0].name } }
    if ($t -like '*!*') { return @{ appId = $t; name = $null } }   # an AUMID Start does not list (any more)
    throw "No app named '$t' in Start (Get-StartApps): give its name as Start shows it, or its AUMID."
}

function Get-SafeFileName([string]$name) {
    $bad = [IO.Path]::GetInvalidFileNameChars()
    return (-join ($name.ToCharArray() | ForEach-Object { if ($bad -contains $_) { '_' } else { $_ } })).Trim().TrimEnd('.')
}

function Test-OwnShortcut($c) {
    # a storeapp shortcut is ours while it opens the app through explorer.exe as written
    if (-not (Test-Path -LiteralPath $c.path -PathType Leaf)) { return $false }
    $l = $Wsh.CreateShortcut($c.path)
    return $l.TargetPath -and [IO.Path]::GetFileName($l.TargetPath) -eq 'explorer.exe' -and $l.Arguments -eq "shell:AppsFolder\$($c.app)"
}

function Get-ElevatedCommand([string]$kind, [string]$t, [string]$iconPath) {
    $q = { param($s) '"' + $s + '"' }
    $line = "-NoProfile -File $(& $q $PSCommandPath) apply -Kind $kind -Target $(& $q $t) -Icon $(& $q $iconPath) -IconsDir $(& $q $Root)"
    return "Start-Process pwsh -Verb RunAs -Wait -ArgumentList '$($line -replace "'", "''")'"
}

function Get-ExtensionMap {
    # extension -> ProgId, for every extension Windows knows (built once per run)
    if ($script:ExtMap) { return $script:ExtMap }
    $names = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach ($n in [Microsoft.Win32.Registry]::ClassesRoot.GetSubKeyNames()) { if ($n.StartsWith('.')) { [void]$names.Add($n) } }
    $fe = $HKCU.OpenSubKey('Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts')
    if ($fe) { foreach ($n in $fe.GetSubKeyNames()) { if ($n.StartsWith('.')) { [void]$names.Add($n) } }; $fe.Close() }
    $map = [Collections.Generic.Dictionary[string, string]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach ($n in $names) { $map[$n] = Get-Assoc 20 $n }
    $script:ExtMap = $map
    return $map
}

function Get-ExtensionIndex {
    # ProgId -> extensions that may use it (HKCR default, user choice), from the registry alone, built once per run.
    # Reading values is fast; asking the shell for every extension (Get-ExtensionMap) takes seconds.
    # In serve mode it lasts until a request asks to refresh.
    if (-not $script:ExtIndex) { $script:ExtIndex = [IconApply.Native]::ExtensionIndex() }
    return $script:ExtIndex
}

function Get-SharedWith([string]$progId, [string]$ext) {
    if ($script:ExtMap) { $map = $script:ExtMap; return , @($map.Keys | Where-Object { $map[$_] -eq $progId -and $_ -ne $ext } | Sort-Object) }
    # every extension of the ProgId, confirmed with the shell once per request
    if (-not $script:SharedCache) { $script:SharedCache = @{} }
    if (-not $SharedCache.ContainsKey($progId)) {
        $index = Get-ExtensionIndex
        $SharedCache[$progId] = if ($index.ContainsKey($progId)) { @($index[$progId] | Where-Object { (Get-Assoc 20 $_) -eq $progId } | Sort-Object) } else { @() }
    }
    return , @($SharedCache[$progId] | Where-Object { $_ -ne $ext })
}

function Update-Shell($changes) {
    if (@($changes | Where-Object { $_.type -eq 'registry' })) { [IconApply.Native]::SHChangeNotify(0x08000000, 0, [IntPtr]::Zero, [IntPtr]::Zero) }  # SHCNE_ASSOCCHANGED
    foreach ($c in @($changes | Where-Object { $_.type -eq 'shortcut' })) { [IconApply.Native]::SHChangeNotifyPath(0x00002000, 0x1005, $c.path, [IntPtr]::Zero) }  # SHCNE_UPDATEITEM
    foreach ($c in @($changes | Where-Object { $_.type -eq 'newshortcut' })) {
        $evt = if (Test-Path -LiteralPath $c.path) { 0x00000002 } else { 0x00000004 }   # SHCNE_CREATE, SHCNE_DELETE
        [IconApply.Native]::SHChangeNotifyPath($evt, 0x1005, $c.path, [IntPtr]::Zero)
        [IconApply.Native]::SHChangeNotifyPath(0x00001000, 0x1005, (Split-Path $c.path -Parent), [IntPtr]::Zero)   # SHCNE_UPDATEDIR
    }
}

# ---------------------------------------------------------------- plans and changes

function Get-TargetId([string]$kind, [string]$t) {
    if (-not $t) { throw 'Give -Target.' }
    switch ($kind) {
        'folder' { try { return Resolve-FolderTarget $t } catch { return [IO.Path]::GetFullPath([Environment]::ExpandEnvironmentVariables($t)).TrimEnd('\') } }
        'program' { if ($t -match '\.lnk$' -and (Test-Path -LiteralPath $t)) { return (Resolve-Path -LiteralPath $t).ProviderPath }; return $t.Trim() }
        'filetype' { $e = $t.Trim().ToLowerInvariant(); if ($e -eq 'unknown' -or $e.StartsWith('.')) { return $e }; return ".$e" }
        'drive' { $l = $t.Trim().TrimEnd('\').TrimEnd(':').ToUpperInvariant(); if ($l -notmatch '^[A-Z]$') { throw "Give a drive letter (C, D:...): $t" }; return $l }
        'system' { foreach ($k in $SystemObjects.Keys) { if ($k -eq $t.Trim()) { return $k } }; throw "Unknown system object '$t': $($SystemObjects.Keys -join ', ')." }
        'storeapp' { return (Resolve-StoreApp $t).appId }
    }
}

function Get-Plan([string]$kind, [string]$t, [string]$iconPath, [bool]$copy, [bool]$desktop = $false) {
    # what applying the icon to the target means now: the locations to change and notes
    $id = Get-TargetId $kind $t
    $data = "$iconPath,0"
    $notes = [Collections.Generic.List[object]]::new()   # @{code; text; ...data}: the code lets a front end translate it
    $refuse = $null
    $block = $null
    $changes = switch ($kind) {
        'folder' {
            $p = Resolve-FolderTarget $id
            if (-not $Unblock -and (Get-Item -LiteralPath $iconPath -Stream 'Zone.Identifier' -Force -ErrorAction SilentlyContinue)) {
                $notes.Add(@{ code = 'marked'; text = 'The icon is marked as downloaded from the Internet: Windows ignores a folder icon set through it, so apply stops. Check its source, then add -Unblock to remove the mark.' })
            }
            @{ type = 'folder'; path = $p; data = $(if ($copy) { 'folder-icon.ico,0' } else { $data }); copy = $copy; iconPath = $iconPath }
        }
        'program' {
            $links = Find-Shortcuts $id
            if (-not $links) { throw "No shortcut matches '$id' (Start menu, desktop, pinned taskbar)." }
            foreach ($l in $links) { @{ type = 'shortcut'; path = $l.path; data = $data; place = $l.place } }
            if (@($links | Where-Object place -eq 'Taskbar')) { $notes.Add(@{ code = 'taskbar'; text = 'Pinned taskbar icons refresh when File Explorer restarts.' }) }
            $shared = @($links | Where-Object place -in 'StartMenuAll', 'PublicDesktop')
            if ($shared -and -not (Test-Admin)) {
                $cmd = Get-ElevatedCommand $kind $id $iconPath
                $notes.Add(@{ code = 'admin'; count = $shared.Count; command = $cmd
                        text = "$($shared.Count) shortcut(s) shared by all users need administrator rights; the user's own ones change without them. To change the shared ones too, run (it asks for elevation): $cmd" })
            }
            if (@($links | Where-Object { -not $_.target })) { $notes.Add(@{ code = 'packaged'; text = 'Some shortcuts open a packaged (Store) app: Windows may keep drawing the app''s own icon for them.' }) }
        }
        'filetype' {
            $progId = Get-Assoc 20 $id
            if ($id -eq 'unknown') { $progId = 'Unknown' }
            $hasProgId = $progId -and ($progId -ne 'Unknown' -or $id -eq 'unknown')
            $key = if ($hasProgId) { "Software\Classes\$progId\DefaultIcon" } else { "Software\Classes\$id\DefaultIcon" }
            $current = Get-Assoc 15 $id
            if ($hasProgId -and ($current -eq '%1' -or (Test-Path -LiteralPath "Registry::HKEY_CLASSES_ROOT\$progId\shellex\IconHandler"))) {
                $refuse = "Files of type $id draw their own icon ($progId): replacing it gives them all the same icon. Use -Force to do it anyway."
            }
            if ($id -eq 'unknown') { $notes.Add(@{ code = 'unknown'; text = 'Applies to every file type no program is registered for.' }) }
            elseif ($hasProgId) {
                $shared = Get-SharedWith $progId $id
                if ($shared) {
                    $notes.Add(@{ code = 'shared'; progId = $progId; count = $shared.Count; extensions = @($shared | Select-Object -First 12)
                            text = "Same ProgId ($progId) as $($shared.Count) other extension(s), which take the icon too: $(($shared | Select-Object -First 12) -join ' ')$(if ($shared.Count -gt 12) { ' ...' })" })
                }
                if ($progId -like 'AppX*') { $notes.Add(@{ code = 'store'; text = 'Type handled by a Store app: an update of the app may put its icon back (reapply restores yours).' }) }
            }
            $perceived = [Microsoft.Win32.Registry]::ClassesRoot.OpenSubKey($id)
            if ($perceived -and $perceived.GetValue('PerceivedType') -in 'image', 'video') { $notes.Add(@{ code = 'thumbnails'; text = 'File Explorer shows thumbnails instead of the icon in the large views.' }) }
            if ($perceived) { $perceived.Close() }
            @{ type = 'registry'; key = $key; name = ''; data = $data; progId = $progId }
        }
        'drive' {
            if (-not (Test-Path -LiteralPath "$($id):\")) { $notes.Add(@{ code = 'offline'; drive = $id; text = "Drive $($id): is not connected: the icon shows when it is." }) }
            @{ type = 'registry'; key = "$DrivesKey\$id\DefaultIcon"; name = ''; data = $data }
        }
        'system' {
            $o = $SystemObjects[$id]
            @{ type = 'registry'; key = "$ClsidKey\$($o.clsid)\DefaultIcon"; name = $o.value; data = $data; sync = [bool]$o.value }
        }
        'storeapp' {
            $app = Resolve-StoreApp $id
            $name = $app.name
            $old = Find-Assignment 'storeapp' $id
            if (-not $name -and $old -and $old.changes) { $name = [IO.Path]::GetFileNameWithoutExtension($old.changes[0].path) }
            if (-not $name) { throw "App not in Start: $id (Get-StartApps lists the installed ones)." }
            if (-not $app.name) { $notes.Add(@{ code = 'notinstalled'; text = "Start does not list $id any more: the shortcut opens nothing until the app is installed again." }) }
            $roots = Get-ShortcutRoots
            $file = "$(Get-SafeFileName $name).lnk"
            foreach ($place in @('StartMenu') + @(if ($desktop) { 'Desktop' })) {
                $c = @{ type = 'newshortcut'; path = (Join-Path $roots[$place] $file); data = $data; place = $place; app = $id; name = $name }
                if ((Test-Path -LiteralPath $c.path) -and -not (Test-OwnShortcut $c)) { $block = "$($c.path) already exists and does not open this app: nothing changed (rename or delete it first)." }
                $c
            }
            $notes.Add(@{ code = 'storeapp'; text = "Windows does not let a packaged app's own icon change: this makes a shortcut '$name' with the icon under All apps in Start, beside the app's own entry, which stays." })
            $notes.Add(@{ code = 'pin'; text = 'To see the icon on Start or the taskbar, pin the new shortcut (right-click it under All apps). The app''s window keeps the app''s own icon on the taskbar.' })
            if (-not $desktop) { $notes.Add(@{ code = 'desktop'; text = 'Add -Desktop for a copy of the shortcut on the desktop.' }) }
            if ($id -notlike '*!*') { $notes.Add(@{ code = 'notpackaged'; text = 'Not a packaged app: -Kind program changes the icon of its own shortcuts instead.' }) }
        }
    }
    return @{ target = $id; changes = @($changes); notes = @($notes | ForEach-Object { $_.text }); noteItems = @($notes); refuse = $refuse; block = $block }
}

function Get-LocId($c) {
    if ($c.type -ne 'registry') { return $c.path }
    if ($c.name) { "HKCU\$($c.key) [$($c.name)]" } else { "HKCU\$($c.key)" }
}

function Get-Shown($c) {
    # the value File Explorer reads now: HKCU, or else the machine-wide one under HKCR
    $cur = Get-Current $c
    if ($null -ne $cur -or $c.type -ne 'registry' -or $c.key -notlike 'Software\Classes\*') { return $cur }
    $k = [Microsoft.Win32.Registry]::ClassesRoot.OpenSubKey($c.key.Substring('Software\Classes\'.Length))
    if ($k) { try { return $k.GetValue($c.name, $null, 'DoNotExpandEnvironmentNames') } finally { $k.Close() } }
}

function Test-Admin { ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator) }

function Get-Current($c) {
    switch ($c.type) {
        'registry' { $v = Get-RegValue $c.key $c.name; if ($v) { $v.data } else { $null } }
        'shortcut' { if (Test-Path -LiteralPath $c.path) { $Wsh.CreateShortcut($c.path).IconLocation } else { $null } }
        'newshortcut' { if (Test-OwnShortcut $c) { $Wsh.CreateShortcut($c.path).IconLocation } else { $null } }
        'folder' { Get-FolderIcon $c.path }
    }
}

function Test-InPlace($c) {
    if ((Get-Current $c) -ne $c.data) { return $false }
    if ($c.type -eq 'folder' -and $c.copy) {
        $f = Join-Path $c.path 'folder-icon.ico'
        return (Test-Path -LiteralPath $f) -and (Get-FileHash -LiteralPath $f).Hash -eq (Get-FileHash -LiteralPath $c.iconPath).Hash
    }
    return $true
}

function Test-Gone($c) { $c.type -ne 'registry' -and -not (Test-Path -LiteralPath $c.path) }

function Set-ShortcutIcon([string]$path, [string]$value) {
    try { $l = $Wsh.CreateShortcut($path); $l.IconLocation = $value; $l.Save() }
    catch {
        $shared = $path.StartsWith($env:ProgramData, 'OrdinalIgnoreCase') -or $path.StartsWith($env:PUBLIC, 'OrdinalIgnoreCase')
        if ($shared) { throw 'access denied: shortcut shared by all users, it needs administrator rights (see the admin note)' }
        throw
    }
}

function Write-Change($c) {
    switch ($c.type) {
        'registry' {
            $before = Get-RegValue $c.key $c.name
            Add-CreatedKeys $c.key
            $after = @{ kind = 'String'; data = $c.data }
            Set-RegValue $c.key $c.name $after
            if ($c.sync) { Sync-RecycleDefault $c.key $before $after }
        }
        'shortcut' { Set-ShortcutIcon $c.path $c.data }
        'newshortcut' {
            $dir = Split-Path $c.path -Parent
            if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
            # explorer.exe with the AppsFolder path: a shortcut to the app's item itself would show the package's icon
            $l = $Wsh.CreateShortcut($c.path)
            $l.TargetPath = Join-Path $env:windir 'explorer.exe'
            $l.Arguments = "shell:AppsFolder\$($c.app)"
            $l.IconLocation = $c.data
            $l.Description = $c.name
            $l.Save()
        }
        'folder' {
            $a = @{ Folder = $c.path; Icon = $c.iconPath }; if ($c.copy) { $a.Copy = $true }; if ($Unblock) { $a.Unblock = $true }
            $null = & $FolderScript @a
        }
    }
}

function Find-OtherUser($c, [string]$kind, [string]$target) {
    # another assignment that changed the same location (two extensions of one ProgId, for instance)
    $loc = Get-LocId $c
    foreach ($a in $State.assignments) {
        if ($a.kind -eq $kind -and $a.target -eq $target) { continue }
        foreach ($x in $a.changes) { if ((Get-LocId $x) -eq $loc) { return @{ assignment = $a; change = $x } } }
    }
    return $null
}

function Restore-Change($c, [string]$kind, [string]$target) {
    # puts back what the change replaced, if the location still shows our icon and no other assignment wants it
    $r = @{ location = Get-LocId $c; status = '' }
    if (Test-Gone $c) { $r.status = 'gone'; return $r }
    if (-not (Test-InPlace $c)) { $r.status = 'left'; $r.detail = 'changed since: left as is'; return $r }
    $other = Find-OtherUser $c $kind $target
    if ($other -and $other.change.data -eq $c.data) {
        $r.status = 'kept'; $r.detail = "still used by $($other.assignment.kind) '$($other.assignment.target)'"; return $r
    }
    if ($WhatIf) { $r.status = 'planned'; return $r }
    try {
        switch ($c.type) {
            'registry' {
                if ($c.adopted) { $r.status = 'left'; $r.detail = 'original value unknown: left as is'; return $r }
                $before = Get-RegValue $c.key $c.name
                Set-RegValue $c.key $c.name $c.previous
                if ($c.sync) { Sync-RecycleDefault $c.key $before $c.previous }
            }
            'shortcut' { Set-ShortcutIcon $c.path $(if ($c.adopted -or -not $c.previous) { ',0' } else { $c.previous }) }
            'newshortcut' { Remove-Item -LiteralPath $c.path -Force }
            'folder' { $null = & $FolderScript -Folder $c.path -Remove }
        }
        $r.status = 'restored'
    } catch { $r.status = 'failed'; $r.error = $_.Exception.Message }
    return $r
}

function Find-Assignment([string]$kind, [string]$id) {
    foreach ($a in $State.assignments) { if ($a.kind -eq $kind -and $a.target -eq $id) { return $a } }
    return $null
}

function Set-Assignment($a) {
    $State.assignments = @($State.assignments | Where-Object { -not ($_.kind -eq $a.kind -and $_.target -eq $a.target) })
    if ($a.changes.Count) { $State.assignments += $a }
}

function Get-Overall($results, [string]$ok) {
    $s = @($results | ForEach-Object status)
    if ($s -contains 'failed') { if (@($s | Where-Object { $_ -ne 'failed' }).Count) { 'partial' } else { 'failed' } }
    elseif ($s -contains 'planned') { 'planned' }
    elseif (@($s | Where-Object { $_ -ne 'unchanged' }).Count -eq 0) { 'unchanged' }
    else { $ok }
}

# ---------------------------------------------------------------- actions

function Invoke-Apply([string]$kind, [string]$t, [string]$iconPath, [bool]$copy, [bool]$force = $false, [bool]$desktop = $false, [bool]$desktopSeries = $false) {
    Assert-Root
    if ($desktop -and $kind -ne 'storeapp') { throw '-Desktop is for -Kind storeapp only.' }
    $plan = Get-Plan $kind $t $iconPath $copy $desktop
    if ($plan.block) { $e = [InvalidOperationException]::new($plan.block); $e.Data['code'] = 'exists'; throw $e }
    if ($plan.refuse -and -not $force) { $e = [InvalidOperationException]::new($plan.refuse); $e.Data['code'] = 'refused'; throw $e }
    $old = Find-Assignment $kind $plan.target
    if ($desktopSeries -and ($kind -notin 'program','folder' -or $plan.changes.Count -ne 1 -or
        $plan.changes[0].path -ne $t -or @($old.changes | Where-Object { $_ -and $_.path -ne $t }).Count)) {
        throw 'Desktop batches require an exact folder or shortcut path.'
    }
    $oldByLoc = @{}
    if ($old) { foreach ($c in $old.changes) { $oldByLoc[(Get-LocId $c)] = $c } }
    $newLocs = @($plan.changes | ForEach-Object { Get-LocId $_ })
    $results = [Collections.Generic.List[object]]::new()
    $kept = [Collections.Generic.List[object]]::new()

    foreach ($loc in @($oldByLoc.Keys)) {
        # locations the target no longer covers (other ProgId, shortcut gone...): undo them
        if ($newLocs -contains $loc) { continue }
        $r = Restore-Change $oldByLoc[$loc] $kind $plan.target; $results.Add($r)
        if ($r.status -in 'failed', 'planned') { $kept.Add($oldByLoc[$loc]) }
    }
    foreach ($c in $plan.changes) {
        $loc = Get-LocId $c; $oc = $oldByLoc[$loc]
        $cur = Get-Current $c
        if (Test-InPlace $c) {
            if ($oc) { $c.previous = $oc.previous; $c.adopted = $oc.adopted }
            elseif ($other = Find-OtherUser $c $kind $plan.target) { $c.previous = $other.change.previous; $c.adopted = $other.change.adopted }
            else { $c.previous = $null; $c.adopted = $true }
            $results.Add(@{ location = $loc; status = 'unchanged' }); $kept.Add($c); continue
        }
        if ($oc -and $cur -eq $oc.data) { $c.previous = $oc.previous; $c.adopted = $oc.adopted }  # icon changed again: keep the original
        else {
            $c.adopted = $false
            $c.previous = switch ($c.type) { 'registry' { Get-RegValue $c.key $c.name } 'shortcut' { $cur } default { $null } }
        }
        $shown = Get-Shown $c
        if ($WhatIf) { $results.Add(@{ location = $loc; status = 'planned'; from = $shown; to = $c.data }); continue }
        try { Write-Change $c; $results.Add(@{ location = $loc; status = 'applied'; from = $shown }); $kept.Add($c) }
        catch { $results.Add(@{ location = $loc; status = 'failed'; error = $_.Exception.Message }); if ($oc) { $kept.Add($oc) } }
    }
    if (-not $WhatIf) {
        $assignment = @{ kind = $kind; target = $plan.target; icon = [IO.Path]::GetFileNameWithoutExtension($iconPath); iconPath = $iconPath
            copy = $copy; force = $force; desktop = $desktop; appliedAt = (Get-Date).ToString('s'); changes = @($kept) }
        if ($desktopSeries -or ($old.desktopSeries -and $Action -eq 'reapply')) { $assignment.desktopSeries = $true }
        if (!$desktopSeries -or $results.status -contains 'applied') { Set-Assignment $assignment }
        Remove-CreatedKeys; Save-State; Update-Shell $plan.changes
    }
    return @{ action = 'apply'; kind = $kind; target = $plan.target; icon = [IO.Path]::GetFileNameWithoutExtension($iconPath)
        status = (Get-Overall $results 'applied'); changes = @($results); notes = $plan.notes; noteItems = $plan.noteItems }
}

function Invoke-Remove($a) {
    $results = [Collections.Generic.List[object]]::new(); $left = [Collections.Generic.List[object]]::new()
    foreach ($c in $a.changes) {
        $r = Restore-Change $c $a.kind $a.target; $results.Add($r)
        if ($r.status -in 'failed', 'planned') { $left.Add($c) }
    }
    if (-not $WhatIf) {
        $done = @($a.changes)
        $a.changes = @($left); Set-Assignment $a
        Remove-CreatedKeys; Save-State; Update-Shell $done
    }
    return @{ action = 'remove'; kind = $a.kind; target = $a.target; icon = $a.icon; status = (Get-Overall $results 'removed'); changes = @($results); notes = @() }
}

function Get-AssignmentStatus($a) {
    $r = [ordered]@{ kind = $a.kind; target = $a.target; icon = $a.icon; status = ''; detail = ''; shown = 0; total = 0
        iconPath = $a.iconPath; style = (Get-StyleOf $a.iconPath) }
    if (-not (Test-Path -LiteralPath $a.iconPath)) {
        $moved = Find-IconFile $a.icon (Get-StyleOf $a.iconPath)
        if ($moved) { $r.status = 'moved'; $r.detail = "icon moved: $moved" } else { $r.status = 'missing'; $r.detail = "icon not found: $($a.iconPath)" }
        return $r
    }
    try { $plan = Get-Plan $a.kind $a.target $a.iconPath ([bool]$a.copy) ([bool]$a.desktop) }
    catch { $r.status = 'missing'; $r.detail = $_.Exception.Message; return $r }
    $ok = @($plan.changes | Where-Object { Test-InPlace $_ }).Count
    $n = $plan.changes.Count
    $r.status = if ($ok -eq $n) { 'applied' } elseif ($ok) { 'partial' } else { 'drifted' }
    $r.detail = "$ok/$n location(s) show the icon"; $r.shown = $ok; $r.total = $n
    return $r
}

function Get-Targets([string]$kind) {
    switch ($kind) {
        'folder' {
            foreach ($name in $KnownFolders.Keys) {
                try { $p = Resolve-FolderTarget $KnownFolders[$name] } catch { continue }
                [pscustomobject]@{ target = $p; name = $name; icon = Get-FolderIcon $p; suggested = Find-SeriesIcon $name 'folder' }
            }
            foreach ($d in Get-ChildItem -LiteralPath ([Environment]::GetFolderPath('Desktop')) -Directory -ErrorAction SilentlyContinue) {
                [pscustomobject]@{ target = $d.FullName; name = $d.Name; icon = Get-FolderIcon $d.FullName; suggested = $null }
            }
        }
        'program' {
            $own = Get-StoreShortcutPaths
            foreach ($s in Get-Shortcuts | Where-Object { -not $own.Contains($_.path) }) {
                # the exe name only counts without arguments: powershell.exe or explorer.exe also launch other things
                $exe = if ($s.target -and -not $s.arguments) { [IO.Path]::GetFileNameWithoutExtension($s.target) } else { '' }
                $sug = $null
                foreach ($cand in @($s.name, ($s.name -replace $VendorPattern, ''), $exe, ($s.name -split '\s+')[0])) {
                    $sug = Find-SeriesIcon $cand 'tile'; if ($sug) { break }
                }
                $s | Add-Member suggested $sug -PassThru
            }
        }
        'filetype' {
            $suggest = @{}
            foreach ($k in $FileTypeIcons.Keys) { foreach ($e in $FileTypeIcons[$k].Split(' ')) { $suggest[$e] = $k } }
            # every extension (-All) needs the shell's answer for each; the suggested ones only their own
            $map = if ($All) { Get-ExtensionMap } else { $null }
            $exts = if ($All) { @($map.Keys | Sort-Object) } else { @($suggest.Keys) }
            foreach ($e in $exts) {
                $progId = if ($e -eq 'unknown') { 'Unknown' } elseif ($map) { $map[$e] } else { Get-Assoc 20 $e }
                $shared = if ($progId -and $progId -ne 'Unknown') { (Get-SharedWith $progId $e).Count } else { 0 }
                [pscustomobject]@{ target = $e; progId = $progId; name = Get-Assoc 3 $(if ($e -eq 'unknown') { '.zzunknownzz' } else { $e })
                    icon = Get-Assoc 15 $(if ($e -eq 'unknown') { '.zzunknownzz' } else { $e }); shared = $shared; suggested = $suggest[$e] }
            }
        }
        'drive' {
            $sys = $env:SystemDrive.TrimEnd(':').ToUpperInvariant()
            foreach ($d in [IO.DriveInfo]::GetDrives()) {
                $l = $d.Name.Substring(0, 1).ToUpperInvariant()
                $label = if ($d.IsReady) { $d.VolumeLabel } else { '' }
                $sug = if ($l -eq $sys) { 'DriveWindows' } elseif ($d.DriveType -eq 'Removable') { 'DriveUSB' }
                elseif ($label -match 'ssd') { 'DriveSSD' } elseif ($label -match 'stock|storage|data|donn') { 'DriveStorage' }
                elseif ($d.DriveType -eq 'Fixed') { 'DriveSSD' } else { $null }
                $v = Get-RegValue "$DrivesKey\$l\DefaultIcon" ''
                [pscustomobject]@{ target = $l; label = $label; type = [string]$d.DriveType; icon = $(if ($v) { $v.data }); suggested = $sug }
            }
        }
        'system' {
            foreach ($name in $SystemObjects.Keys) {
                $o = $SystemObjects[$name]
                $v = Get-RegValue "$ClsidKey\$($o.clsid)\DefaultIcon" $o.value
                $icon = if ($v) { $v.data } else {
                    $k = [Microsoft.Win32.Registry]::ClassesRoot.OpenSubKey("CLSID\$($o.clsid)\DefaultIcon")
                    if ($k) { $k.GetValue($o.value); $k.Close() }
                }
                [pscustomobject]@{ target = $name; clsid = $o.clsid; icon = $icon; suggested = Find-SeriesIcon $name (Get-Shape $name) }
            }
        }
        'storeapp' {
            foreach ($a in Get-StartAppList | Where-Object { $_.appId -like '*!*' }) {
                $assigned = Find-Assignment 'storeapp' $a.appId
                $sug = $null
                foreach ($cand in @($a.name, (Get-PackageIconName $a.appId))) { $sug = Find-SeriesIcon $cand 'tile'; if ($sug) { break } }
                [pscustomobject]@{ target = $a.appId; name = $a.name; icon = $(if ($assigned) { $assigned.iconPath } else { "shell:AppsFolder\$($a.appId)" }); suggested = $sug }
            }
        }
    }
}

# ---------------------------------------------------------------- inventory

function Remove-Diacritics([string]$s) {
    -join ($s.Normalize([Text.NormalizationForm]::FormD).ToCharArray() | Where-Object { [Globalization.CharUnicodeInfo]::GetUnicodeCategory($_) -ne 'NonSpacingMark' })
}

function ConvertTo-IconName([string]$s) {
    # "Google Chrome" -> Chrome, "Python 3.12 (64-bit)" -> Python, "Caméra" -> Camera
    if (-not $s) { return $null }
    $s = $s -replace '\([^)]*\)|\[[^\]]*\]', ' ' -replace $VendorPattern, ''
    $s = $s -replace '(?i)\b(v?\d+(\.\d+)+|go\d+(\.\d+)*|x64|x86|amd64|arm64|64-bit|32-bit)\b', ' '
    $words = @((Remove-Diacritics $s) -split '[^A-Za-z0-9]+' | Where-Object { $_ })
    if (-not $words) { return $null }
    return -join ($words | ForEach-Object { $_.Substring(0, 1).ToUpperInvariant() + $_.Substring(1) })
}

function Split-Pascal([string]$s) { $s -creplace '(?<=[a-z0-9])(?=[A-Z])', ' ' }

function Get-LogoQuery([string]$s) {
    # a search term for logo sources: lower case, without versions, editions or accents
    if (-not $s) { return $null }
    $s = $s -replace '\([^)]*\)|\[[^\]]*\]', ' ' -replace '(?i)\b(v?\d+(\.\d+)+|go\d+(\.\d+)*|x64|x86|amd64|arm64|64-bit|32-bit)\b', ' '
    $s = ((Remove-Diacritics $s).ToLowerInvariant() -replace '[^a-z0-9+#]+', ' ').Trim()
    if ($s) { return $s }
    return $null
}

function Get-PackageIconName([string]$appId) {
    # Microsoft.WindowsCalculator_8wekyb3d8bbwe!App -> Calculator: the package name stays English when Start shows a translated one
    $family = ($appId -split '!')[0] -replace '_[a-z0-9]{13}$', ''
    $parts = @($family -split '\.' | Where-Object { $_ -and $_ -notmatch '^(Stable|Beta|Dev|Canary|Preview|Client)$' })
    if (-not $parts) { return $null }
    $last = $parts[-1]
    if ($last -match '^[0-9A-Fa-f]{6,}$') { return $null }   # some publishers name packages by a hex id
    if ($PackageNames.ContainsKey($last)) { return $PackageNames[$last] }
    if ($last -cmatch '^(Microsoft|Windows)([A-Z].{2,})$') { $last = $Matches[2] }
    return ConvertTo-IconName $last
}

function Test-MicrosoftPackage([string]$appId) { $appId -match '^(Microsoft|MicrosoftWindows|MicrosoftCorporationII|Windows|Clipchamp)\.' }

function Test-Uninstaller($l) { $l.name -match '(?i)\b(uninstall|d[ée]sinstall)' -or $l.target -match '(?i)\\(unins\d*|uninstall[^\\]*)\.exe$' }

function Get-NameKey([string]$name) { $n = ConvertTo-IconName $name; if ($n) { $n.ToLowerInvariant() } }

function Get-InstalledPrograms {
    # what Settings > Apps > Installed apps lists for desktop programs: the Uninstall keys
    $sources = @(
        @{ hive = [Microsoft.Win32.Registry]::LocalMachine; key = 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'; scope = 'HKLM' }
        @{ hive = [Microsoft.Win32.Registry]::LocalMachine; key = 'SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'; scope = 'HKLM32' }
        @{ hive = $HKCU; key = 'Software\Microsoft\Windows\CurrentVersion\Uninstall'; scope = 'HKCU' }
    )
    foreach ($s in $sources) {
        $base = $s.hive.OpenSubKey($s.key)
        if (-not $base) { continue }
        try {
            foreach ($n in $base.GetSubKeyNames()) {
                $k = $base.OpenSubKey($n)
                if (-not $k) { continue }
                try {
                    $name = [string]$k.GetValue('DisplayName')
                    if (-not $name.Trim() -or $k.GetValue('SystemComponent') -eq 1 -or $k.GetValue('ParentKeyName') -or $k.GetValue('ReleaseType')) { continue }
                    [pscustomobject]@{ name = $name.Trim(); icon = [string]$k.GetValue('DisplayIcon'); location = [string]$k.GetValue('InstallLocation')
                        publisher = [string]$k.GetValue('Publisher'); scope = $s.scope }
                } finally { $k.Close() }
            }
        } finally { $base.Close() }
    }
}

function New-Entry([hashtable]$e) {
    # suggested: a series icon of the right shape that matches a candidate name, else the proposed new name
    $sug = $null
    foreach ($c in @($e.candidates) + @($e.proposed)) { if ($c) { $sug = Find-SeriesIcon $c $e.shape; if ($sug) { break } } }
    $o = [ordered]@{ kind = $e.kind; target = $e.target; name = $e.name; icon = $e.icon
        suggested = $(if ($sug) { $sug } else { $e.proposed }); exists = [bool]$sug; shape = $e.shape; logoQuery = $e.logoQuery }
    if ($e.extra) { foreach ($k in $e.extra.Keys) { $o[$k] = $e.extra[$k] } }
    return [pscustomobject]$o
}

function Get-Inventory {
    $windir = $env:windir.TrimEnd('\') + '\'

    # programs: one entry per shortcut target (path and arguments), with the places its shortcuts are in
    $own = Get-StoreShortcutPaths
    $links = @(Get-Shortcuts | Where-Object { -not $own.Contains($_.path) -and -not (Test-Uninstaller $_) })
    $groups = @($links | Group-Object { if ($_.target) { "$($_.target)|$($_.arguments)".ToLowerInvariant() } else { "|$($_.name)".ToLowerInvariant() } })
    $keysPerTarget = @{}; $groupsPerName = @{}
    foreach ($g in $groups) {
        $t = $g.Group[0].target
        if ($t) { $keysPerTarget[$t] = 1 + [int]$keysPerTarget[$t] }
        foreach ($n in @($g.Group.name | Select-Object -Unique)) { $groupsPerName[$n] = 1 + [int]$groupsPerName[$n] }
    }
    foreach ($g in $groups) {
        $ls = @($g.Group)
        $first = @(@($ls | Where-Object place -like 'StartMenu*') + $ls)[0]
        $names = @($ls.name | Select-Object -Unique)
        $exe = $first.target
        # what apply -Target takes for exactly these shortcuts: the target path, else the name, else the .lnk
        $target = if ($exe -and $keysPerTarget[$exe] -eq 1) { $exe }
        elseif ($names.Count -eq 1 -and $groupsPerName[$names[0]] -eq 1) { $names[0] }
        else { $first.path }
        $icon = ($ls | Where-Object { $_.icon -and $_.icon -ne ',0' } | Select-Object -First 1).icon
        if (-not $icon -and $exe) { $icon = "$exe,0" }
        $exeName = if ($exe -and -not $first.arguments) { [IO.Path]::GetFileNameWithoutExtension($exe) }
        # Windows' own tools have translated shortcut names: their exe name is the English one
        $system = $exe -and $exe.StartsWith($windir, 'OrdinalIgnoreCase')
        $proposed = if ($system -and $exeName) { ConvertTo-IconName $exeName } else { ConvertTo-IconName $first.name }
        $logo = if ($system -and $exeName) { Get-LogoQuery "microsoft $(Split-Pascal $proposed)" } else { Get-LogoQuery $first.name }
        New-Entry @{ kind = 'program'; target = $target; name = $first.name; icon = $icon; shape = 'tile'; proposed = $proposed; logoQuery = $logo
            candidates = @($first.name, ($first.name -replace $VendorPattern, ''), $exeName, ($first.name -split '\s+')[0])
            extra = [ordered]@{ places = @($ls.place | Select-Object -Unique); shortcuts = @($ls.path); exe = $exe; arguments = $first.arguments } }
    }

    # Store (packaged) apps: their AUMID
    $apps = @(Get-StartAppList)
    foreach ($a in $apps | Where-Object { $_.appId -like '*!*' }) {
        $ms = Test-MicrosoftPackage $a.appId
        $pkg = Get-PackageIconName $a.appId
        $proposed = if ($ms -and $pkg) { $pkg } else { ConvertTo-IconName $a.name }
        if (-not $proposed) { $proposed = $pkg }
        $logo = if ($ms) { Get-LogoQuery "microsoft $(Split-Pascal $proposed)" } else { Get-LogoQuery $a.name }
        $assigned = Find-Assignment 'storeapp' $a.appId
        New-Entry @{ kind = 'storeapp'; target = $a.appId; name = $a.name; shape = 'tile'; proposed = $proposed; logoQuery = $logo; candidates = @($a.name, $pkg)
            icon = $(if ($assigned) { $assigned.iconPath } else { "shell:AppsFolder\$($a.appId)" })
            extra = [ordered]@{ applied = [bool]$assigned } }
    }

    # installed desktop programs no shortcut opens (by name, exe or install folder)
    $covered = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach ($l in $links) { $k = Get-NameKey $l.name; if ($k) { [void]$covered.Add($k) }; if ($l.target) { [void]$covered.Add($l.target) } }
    foreach ($a in $apps) { $k = Get-NameKey $a.name; if ($k) { [void]$covered.Add($k) } }
    $targetDirs = @($links | Where-Object target | ForEach-Object { [IO.Path]::GetDirectoryName($_.target) } | Where-Object { $_ } | Select-Object -Unique)
    $seen = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach ($p in Get-InstalledPrograms) {
        if ($p.name -match $NoiseProgram) { continue }
        $key = Get-NameKey $p.name
        if (-not $key -or $covered.Contains($key) -or -not $seen.Add($key)) { continue }
        $iconFile = [Environment]::ExpandEnvironmentVariables(($p.icon -replace ',\s*-?\d+\s*$', '').Trim().Trim('"'))
        $exe = if ($iconFile -match '\.exe$' -and (Test-Path -LiteralPath $iconFile -PathType Leaf)) { $iconFile }
        if ($exe -and $covered.Contains($exe)) { continue }
        $loc = $p.location.Trim().Trim('"').TrimEnd('\')
        $dirs = @($loc, $(if ($exe) { [IO.Path]::GetDirectoryName($exe) })) | Where-Object { $_ }
        if (@($targetDirs | Where-Object { $d = $_; @($dirs | Where-Object { $d -eq $_ -or $d.StartsWith("$_\", 'OrdinalIgnoreCase') }).Count }).Count) { continue }
        New-Entry @{ kind = 'installed'; target = $(if ($exe) { $exe } elseif ($loc) { $loc }); name = $p.name; icon = $(if ($p.icon) { $p.icon }); shape = 'tile'
            proposed = (ConvertTo-IconName $p.name); logoQuery = (Get-LogoQuery $p.name); candidates = @($p.name, ($p.name -replace $VendorPattern, ''))
            extra = [ordered]@{ publisher = $p.publisher; scope = $p.scope; note = 'No shortcut opens it: make one (Start menu or desktop), then apply -Kind program -Target <its exe>.' } }
    }

    # file types: the suggested ones, and more common ones when a program is registered for them
    $types = [ordered]@{}
    foreach ($k in $FileTypeIcons.Keys) { foreach ($e in $FileTypeIcons[$k].Split(' ')) { $types[$e] = @{ icon = $k; always = $true } } }
    foreach ($k in $MoreFileTypes.Keys) { foreach ($e in $MoreFileTypes[$k].Split(' ')) { if (-not $types.Contains($e)) { $types[$e] = @{ icon = $k; always = $false } } } }
    foreach ($e in $types.Keys) {
        $probe = if ($e -eq 'unknown') { '.zzunknownzz' } else { $e }
        $progId = if ($e -eq 'unknown') { 'Unknown' } else { Get-Assoc 20 $e }
        if (-not $types[$e].always -and (-not $progId -or $progId -eq 'Unknown')) { continue }
        $shared = if ($progId -and $progId -ne 'Unknown') { (Get-SharedWith $progId $e).Count } else { 0 }
        New-Entry @{ kind = 'filetype'; target = $e; name = (Get-Assoc 3 $probe); icon = (Get-Assoc 15 $probe); shape = 'file'; proposed = $types[$e].icon
            candidates = @($types[$e].icon); extra = [ordered]@{ progId = $progId; shared = $shared } }
    }

    foreach ($d in Get-Targets 'drive') {
        $proposed = if ($d.suggested) { $d.suggested } elseif ($d.type -eq 'Network') { 'DriveNetwork' } elseif ($d.type -eq 'CDRom') { 'DriveOptical' } else { 'Drive' }
        New-Entry @{ kind = 'drive'; target = $d.target; name = $(if ($d.label) { "$($d.label) ($($d.target):)" } else { "$($d.target):" }); icon = $d.icon; shape = 'drive'
            proposed = $proposed; candidates = @($d.suggested); extra = [ordered]@{ label = $d.label; type = $d.type } }
    }
    foreach ($s in Get-Targets 'system') {
        $shape = Get-Shape $s.target; if (-not $shape) { $shape = 'tile' }
        New-Entry @{ kind = 'system'; target = $s.target; name = $s.target; icon = $s.icon; shape = $shape; proposed = $s.target; candidates = @($s.target); extra = [ordered]@{ clsid = $s.clsid } }
    }
    foreach ($name in $KnownFolders.Keys) {
        try { $p = Resolve-FolderTarget $KnownFolders[$name] } catch { continue }
        New-Entry @{ kind = 'folder'; target = $p; name = $name; icon = (Get-FolderIcon $p); shape = 'folder'; proposed = $name; candidates = @($name); extra = [ordered]@{ shell = $KnownFolders[$name] } }
    }
}

function Invoke-Inventory {
    $items = @(Get-Inventory)
    $counts = [ordered]@{}
    foreach ($k in 'program', 'storeapp', 'installed', 'filetype', 'drive', 'system', 'folder') { $counts[$k] = @($items | Where-Object kind -eq $k).Count }
    $path = if ($Out) { $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Out) } elseif ($Root) { Join-Path $Root '_source/inventory.json' }
    $script:InventoryInfo = @{ counts = $counts; path = $path; written = $false }
    if ($path -and -not $WhatIf) {
        $dir = Split-Path $path -Parent
        if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
        $doc = [ordered]@{ version = 1; generatedAt = (Get-Date).ToString('s'); root = $Root; style = $StyleName; counts = $counts; items = $items }
        ConvertTo-Json -InputObject $doc -Depth 6 | Set-Content -LiteralPath $path -Encoding utf8NoBOM
        $InventoryInfo.written = $true
    }
    return $items
}

# ---------------------------------------------------------------- refresh

function Invoke-Refresh {
    $steps = [Collections.Generic.List[object]]::new()
    $ie4 = Join-Path $env:windir 'System32\ie4uinit.exe'
    if ($WhatIf) {
        $steps.Add([pscustomobject]@{ step = 'SHChangeNotify'; status = 'planned'; detail = 'association change: File Explorer reloads its icons' })
        $steps.Add([pscustomobject]@{ step = 'ie4uinit -show'; status = 'planned'; detail = $ie4 })
        if ($RestartExplorer) { $steps.Add([pscustomobject]@{ step = 'restart File Explorer'; status = 'planned'; detail = '' }) }
        return $steps
    }
    [IconApply.Native]::SHChangeNotify(0x08000000, 0x1000, [IntPtr]::Zero, [IntPtr]::Zero)   # SHCNE_ASSOCCHANGED, SHCNF_FLUSH
    $steps.Add([pscustomobject]@{ step = 'SHChangeNotify'; status = 'done'; detail = 'association change: File Explorer reloads its icons' })
    if (Test-Path -LiteralPath $ie4) {
        $p = Start-Process -FilePath $ie4 -ArgumentList '-show' -WindowStyle Hidden -Wait -PassThru
        $steps.Add([pscustomobject]@{ step = 'ie4uinit -show'; status = $(if ($p.ExitCode -eq 0) { 'done' } else { 'failed' }); detail = "exit code $($p.ExitCode)" })
    } else { $steps.Add([pscustomobject]@{ step = 'ie4uinit -show'; status = 'skipped'; detail = "not found: $ie4" }) }
    if ($RestartExplorer) {
        Get-Process -Name explorer -ErrorAction SilentlyContinue | Stop-Process -Force
        # Windows starts the shell again by itself (AutoRestartShell); start it when it does not
        $deadline = (Get-Date).AddSeconds(6)
        while (-not (Get-Process -Name explorer -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 300 }
        if (-not (Get-Process -Name explorer -ErrorAction SilentlyContinue)) { Start-Process explorer.exe }
        $steps.Add([pscustomobject]@{ step = 'restart File Explorer'; status = 'done'; detail = 'taskbar, desktop and Start reloaded' })
    } else {
        $steps.Add([pscustomobject]@{ step = 'restart File Explorer'; status = 'skipped'; detail = 'pinned taskbar icons need it: add -RestartExplorer (closes File Explorer windows)' })
    }
    return $steps
}

function Get-Icons {
    # the style's folder first; an icon found only at the root (not moved yet) comes after
    $seen = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    $files = foreach ($d in (Get-IconDirs)) { Get-ChildItem -LiteralPath $d -Filter *.ico -File | Where-Object { $seen.Add($_.BaseName) } }
    foreach ($f in $files | Sort-Object BaseName) {
        $s = $Series[$f.BaseName]
        [pscustomobject]@{ name = $f.BaseName; shape = Get-Shape $f.BaseName; color = $(if ($s) { $s.color }); path = $f.FullName }
    }
}

function Get-Styles {
    $names = @($SeriesFile.styles); if (-not $names) { $names = @($SeriesFile.style) }
    foreach ($n in $names | Where-Object { $_ }) {
        $d = Join-Path $Root $n
        $count = if (Test-Path -LiteralPath $d -PathType Container) { @(Get-ChildItem -LiteralPath $d -Filter *.ico -File).Count } else { 0 }
        [pscustomobject]@{ name = $n; folder = $d; icons = $count; main = ($n -eq $SeriesFile.style) }
    }
}

function Read-Batch {
    # -Batch: a JSON array of {kind, target, icon, copy, force, desktop} (apply) or {kind, target} (remove)
    if ($BatchItems) { $items = @($BatchItems) }
    else {
        if (-not (Test-Path -LiteralPath $Batch -PathType Leaf)) { throw "Batch file not found: $Batch" }
        $items = @(Get-Content -LiteralPath $Batch -Raw | ConvertFrom-Json -AsHashtable)
    }
    foreach ($it in $items) {
        if ($it.kind -notin $Kinds) { throw "Batch item with an unknown kind '$($it.kind)': $($Kinds -join ', ')." }
        if (-not $it.target) { throw 'Batch item without a target.' }
    }
    return , $items
}

function Get-Failure($action, $it, $err) {
    @{ action = $action; kind = $it.kind; target = $it.target; icon = $it.icon; status = 'failed'; changes = @(); notes = @(); noteItems = @()
        error = $err.Exception.Message; code = $err.Exception.Data['code'] }
}

function Invoke-Main {
    switch ($Action) {
        'apply' {
            if ($Batch -or $BatchItems) {
                # one item failing does not stop the others: its result says why
                return , @(foreach ($it in (Read-Batch)) {
                        try { Invoke-Apply $it.kind $it.target (Resolve-Icon $it.icon) ([bool]$it.copy) ([bool]$it.force -or $Force) ([bool]$it.desktop -or $Desktop) ([bool]$it.desktopSeries) }
                        catch { Get-Failure 'apply' $it $_ }
                    })
            }
            if (-not $Kind) { throw "Give -Kind ($($Kinds -join ', '))." }
            if (-not $Target) { throw 'Give -Target.' }
            if ($Copy -and $Kind -ne 'folder') { throw '-Copy is for folders only.' }
            Assert-Root
            return , @(Invoke-Apply $Kind $Target (Resolve-Icon $Icon) ([bool]$Copy) ([bool]$Force) ([bool]$Desktop))
        }
        'remove' {
            Assert-Root
            if ($All) { return , @(@($State.assignments) | ForEach-Object { Invoke-Remove $_ }) }
            if ($Batch -or $BatchItems) {
                return , @(foreach ($it in (Read-Batch)) {
                        try {
                            $a = Find-Assignment $it.kind (Get-TargetId $it.kind $it.target)
                            if ($it.desktopSeries -and !$a.desktopSeries) { throw 'No desktop series assignment for this target.' }
                            if ($a) { Invoke-Remove $a } else { Get-Failure 'remove' $it ([Management.Automation.ErrorRecord]::new([InvalidOperationException]::new('no icon applied by this script to this target'), 'NotApplied', 'ObjectNotFound', $null)) }
                        } catch { Get-Failure 'remove' $it $_ }
                    })
            }
            if (-not $Kind) { throw 'Give -Kind and -Target, or -All.' }
            $a = Find-Assignment $Kind (Get-TargetId $Kind $Target)
            if (-not $a) { throw "No icon applied by this script to $Kind '$Target'." }
            return , @(Invoke-Remove $a)
        }
        'status' { Assert-Root; return , @($State.assignments | ForEach-Object { [pscustomobject](Get-AssignmentStatus $_) }) }
        'reapply' {
            Assert-Root
            $result = foreach ($a in @($State.assignments)) {
                $s = Get-AssignmentStatus $a
                if ($s.status -in 'partial', 'drifted') { Invoke-Apply $a.kind $a.target $a.iconPath ([bool]$a.copy) ([bool]$a.force) ([bool]$a.desktop) }
                elseif ($s.status -eq 'moved') { Invoke-Apply $a.kind $a.target (Find-IconFile $a.icon (Get-StyleOf $a.iconPath)) ([bool]$a.copy) ([bool]$a.force) ([bool]$a.desktop) }
                else { @{ action = 'reapply'; kind = $a.kind; target = $a.target; icon = $a.icon; status = $s.status; changes = @(); notes = @($s.detail) } }
            }
            return , @($result)
        }
        'targets' {
            if (-not $Kind) { throw "Give -Kind ($($Kinds -join ', '))." }
            return , @(Get-Targets $Kind)
        }
        'inventory' { return , @(Invoke-Inventory) }
        'refresh' { return , @(Invoke-Refresh) }
        'icons' { Assert-Root; return , @(Get-Icons) }
        'styles' { Assert-Root; return , @(Get-Styles) }
    }
}

function Show-Human($items) {
    if ($Action -in 'apply', 'remove', 'reapply') {
        foreach ($r in $items) {
            $head = "{0} {1} '{2}'" -f $r.action, $r.kind, $r.target
            if ($r.icon -and $r.action -ne 'remove') { $head += " -> $($r.icon)" }
            if ($WhatIf) { $head = "[WhatIf] $head" }
            "$($head): $($r.status)"
            foreach ($c in $r.changes) {
                $extra = if ($c.error) { " - $($c.error)" } elseif ($c.detail) { " - $($c.detail)" } elseif ($c.status -eq 'planned' -and $c.to) { " ($(if ($c.from) { $c.from } else { 'none' }) -> $($c.to))" } else { '' }
                '  {0,-10} {1}{2}' -f $c.status, $c.location, $extra
            }
            foreach ($n in $r.notes) { "  note: $n" }
        }
        return
    }
    if ($Action -eq 'inventory') {
        $i = $script:InventoryInfo
        "Inventory: $($items.Count) items ($(($i.counts.Keys | ForEach-Object { "$_ $($i.counts[$_])" }) -join ', '))"
        if ($i.written) { "Written: $($i.path)" } elseif ($WhatIf) { "[WhatIf] not written: $($i.path)" } else { 'Not written: no icons folder, give -Out <file>.' }
        $items | Select-Object kind, name, target, suggested, exists, logoQuery | Format-Table -AutoSize | Out-String -Width 250
        return
    }
    if (-not $items.Count) { return 'Nothing to show.' }
    $items | Format-Table -AutoSize -Wrap | Out-String -Width 250
}

function Set-Request($req) {
    # one request of serve mode: its parameters replace the script's, and what may have changed is read again
    if ($req.action -notin 'apply', 'remove', 'status', 'reapply', 'targets', 'inventory', 'refresh', 'icons', 'styles') { throw "Unknown action '$($req.action)'." }
    if ($req.kind -and $req.kind -notin $Kinds) { throw "Unknown kind '$($req.kind)': $($Kinds -join ', ')." }
    $script:Action = $req.action; $script:Kind = $req.kind; $script:Target = $req.target; $script:Icon = $req.icon
    $script:Style = $req.style; $script:Copy = [bool]$req.copy; $script:Unblock = [bool]$req.unblock; $script:All = [bool]$req.all
    $script:Force = [bool]$req.force; $script:WhatIf = [bool]$req.whatIf
    $script:Desktop = [bool]$req.desktop; $script:Out = $req.out; $script:RestartExplorer = [bool]$req.restartExplorer
    $script:Batch = $null; $script:BatchItems = $req.items
    $script:State = Read-State
    # what the shell answered is kept for one request; the extension tables, until a request says refresh
    $script:AssocCache = $null; $script:SharedCache = $null; $script:StartApps = $null
    if ($req.refresh) { $script:ExtMap = $null; $script:ExtIndex = $null }
    Initialize-Series
}

if ($Action -eq 'serve') {
    # The parameters change with each request: their declared types and value sets would refuse $null.
    foreach ($n in 'Action', 'Kind', 'Target', 'Icon', 'Style', 'Copy', 'Unblock', 'All', 'Force', 'Desktop', 'Out', 'RestartExplorer', 'WhatIf', 'Batch') {
        (Get-Variable -Name $n -Scope Script).Attributes.Clear()
    }
    [Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
    $in = [Console]::In
    while ($null -ne ($line = $in.ReadLine())) {
        if (-not $line.Trim()) { continue }
        try {
            Set-Request ($line | ConvertFrom-Json -AsHashtable)
            $result = Invoke-Main   # an array, given as one object: @() around the call would nest it
            $answer = ConvertTo-Json -InputObject @($result) -Depth 10 -Compress
        } catch {
            $answer = ConvertTo-Json -InputObject @{ error = $_.Exception.Message; code = $_.Exception.Data['code'] } -Compress
        }
        [Console]::Out.WriteLine($answer)
        [Console]::Out.Flush()
    }
    exit 0
}

try {
    $result = Invoke-Main
    if ($Json) { ConvertTo-Json -InputObject @($result) -Depth 10 } else { Show-Human $result }
} catch {
    if ($Json) { ConvertTo-Json -InputObject @{ error = $_.Exception.Message; code = $_.Exception.Data['code'] } -Compress; exit 1 }
    throw
}
