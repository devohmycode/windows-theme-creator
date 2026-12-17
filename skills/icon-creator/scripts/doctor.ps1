<#
.SYNOPSIS
    Checks what the icon, cursor and wallpaper skills need on this PC, says how to install what is
    missing, and installs the named components only when asked (-Install).

.DESCRIPTION
    Runs on Windows PowerShell 5.1 and PowerShell 7 (Python may be missing, so the check cannot be
    written in Python). One line per component:

      OK                present and recent enough
      MISSING           required for -Feature and absent or too old
      OPTIONAL-MISSING  not needed for -Feature, absent
      WARN              present but something gets in the way (Store alias, execution policy...)

    When a component is not OK, the line is followed by the exact command that fixes it ("fix") and
    any step that only the user can do ("manual"). Nothing is installed without -Install.

    Components: python (3.10+, through the py launcher or python.exe), python-alias (the Microsoft
    Store stub that shadows python.exe), pillow, resvg (optional Rust SVG renderer, resvg-py, used only on request),
    vtracer, browser (Edge or Chrome, or ICON_CREATOR_BROWSER), pwsh (PowerShell 7),
    blender (4.2+, BLENDER or the newest install), winget, node (22.20+, only for npx skills
    add/update), execution-policy.

.PARAMETER Feature
    What the user is about to do; decides which components are required:
      build       python, pillow, browser                      (default)
      mono        build + vtracer (tracing PNG/ICO logos)
      3d          build + blender
      apply       pwsh (apply_icons.ps1, apply_folder_icon.ps1)
      cursors     build + pwsh
      wallpapers  build + pwsh
      all         every component except node
.PARAMETER Install
    Components to install (python, pillow, resvg, vtracer, browser, pwsh, blender, node), comma-separated,
    or "missing" for every required component that is not OK. Ask the user before passing it.
    Every install is per user when the installer allows it; the check runs again afterwards.
.PARAMETER Json
    Machine output: a JSON array of {name, status, required, version, detail, fix, manual}.

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File doctor.ps1
.EXAMPLE
    pwsh -NoProfile -File doctor.ps1 -Feature 3d -Json
.EXAMPLE
    pwsh -NoProfile -File doctor.ps1 -Feature mono -Install vtracer
#>
[CmdletBinding()]
param(
    [ValidateSet('build', 'mono', '3d', 'apply', 'cursors', 'wallpapers', 'all')]
    [string]$Feature = 'build',
    [string[]]$Install = @(),
    [switch]$Json
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }

$SkillDir = Split-Path -Parent $PSScriptRoot
$SkillsDir = Split-Path -Parent $SkillDir
$MinPython = [version]'3.10'
$MinBlender = [version]'4.2'
$MinNode = [version]'22.20'
$MinPwsh = [version]'7.0'
$WingetFlags = @('--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity')

$Required = @{
    build      = @('python', 'pillow', 'browser')
    mono       = @('python', 'pillow', 'browser', 'vtracer')
    '3d'       = @('python', 'pillow', 'browser', 'blender')
    apply      = @('pwsh')
    cursors    = @('python', 'pillow', 'browser', 'pwsh')
    wallpapers = @('python', 'pillow', 'browser', 'pwsh')
    all        = @('python', 'pillow', 'vtracer', 'browser', 'pwsh', 'blender')
}[$Feature]
$Installable = @('python', 'pillow', 'resvg', 'vtracer', 'browser', 'pwsh', 'blender', 'node')

function Invoke-Exe([string]$Path, [string[]]$Arguments = @(), [int]$TimeoutSec = 30) {
    # A timeout matters: a broken alias or a first-run prompt must not hang the check.
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $Path
    $quoted = foreach ($a in $Arguments) {
        if ($a -match '[\s"]') { '"' + ($a -replace '"', '\"') + '"' } else { $a }
    }
    $psi.Arguments = ($quoted -join ' ')
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    # PowerShell 7's module path makes Windows PowerShell load modules it cannot run.
    if ($psi.EnvironmentVariables.ContainsKey('PSModulePath')) { $psi.EnvironmentVariables.Remove('PSModulePath') }
    try { $p = [System.Diagnostics.Process]::Start($psi) }
    catch { return [pscustomobject]@{ ExitCode = -1; Output = ''; Error = $_.Exception.Message } }
    $out = $p.StandardOutput.ReadToEndAsync()
    $err = $p.StandardError.ReadToEndAsync()
    if (-not $p.WaitForExit($TimeoutSec * 1000)) {
        try { $p.Kill() } catch { }
        return [pscustomobject]@{ ExitCode = -2; Output = ''; Error = "no answer after $TimeoutSec s" }
    }
    [pscustomobject]@{ ExitCode = $p.ExitCode; Output = $out.Result.Trim(); Error = $err.Result.Trim() }
}

function Get-Version([string]$Text) {
    if ($Text -match '(\d+)\.(\d+)(\.(\d+))?') {
        $patch = 0
        if ($Matches[4]) { $patch = [int]$Matches[4] }
        return New-Object version([int]$Matches[1], [int]$Matches[2], $patch)
    }
    $null
}

function Find-Exe([string]$Name, [string[]]$Extra = @()) {
    foreach ($c in @(Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue)) {
        return $c.Source
    }
    foreach ($p in $Extra) { if ($p -and (Test-Path -LiteralPath $p)) { return $p } }
    $null
}

function Update-SessionPath {
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $user = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = (@($machine, $user) | Where-Object { $_ }) -join ';'
}

function Format-Command([string[]]$Cmd) {
    ($Cmd | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' '
}

function New-Result([string]$Name, [bool]$Found, [string]$Version, [string]$Detail, [string[]]$Cmd,
                    [string]$Manual, [string]$Problem) {
    $req = $Required -contains $Name
    if ($Found -and -not $Problem) { $status = 'OK' }
    elseif ($Found -and $Problem -and -not $req) { $status = 'WARN' }
    elseif ($req) { $status = 'MISSING' }
    else { $status = 'OPTIONAL-MISSING' }
    if ($Problem) { $Detail = (@($Problem, $Detail) | Where-Object { $_ }) -join '; ' }
    $fix = $null
    if ($status -ne 'OK' -and $Cmd) { $fix = Format-Command $Cmd }
    if ($status -eq 'OK') { $Manual = $null }
    $out = [pscustomobject]@{
        name = $Name; status = $status; required = $req; version = $null; detail = $null
        fix = $fix; manual = $null; command = $Cmd
    }
    if ($Version) { $out.version = $Version }
    if ($Detail) { $out.detail = $Detail }
    if ($Manual) { $out.manual = $Manual }
    $out
}

# --- probes -----------------------------------------------------------------

$script:HasWinget = $false
$script:Py = $null   # the interpreter the skill scripts should run: @{ cmd; exe; version; pillow; resvg; vtracer }

function Test-Python([string]$Exe, [string]$Label) {
    $code = "import sys, json, importlib.util as u; pil = u.find_spec('PIL') and __import__('PIL').__version__; " +
            "md = __import__('importlib.metadata').metadata.version; " +
            "print(json.dumps(dict(version=sys.version.split()[0], exe=sys.executable, pillow=pil or None, " +
            "resvg=u.find_spec('resvg_py') and md('resvg-py'), " +
            "vtracer=u.find_spec('vtracer') and md('vtracer'))))"
    $r = Invoke-Exe $Exe @('-c', $code) 30
    if ($r.ExitCode -ne 0) { return $null }
    try { $info = $r.Output | ConvertFrom-Json } catch { return $null }
    [pscustomobject]@{ cmd = $Label; path = $Exe; exe = $info.exe; version = $info.version
                       pillow = $info.pillow; resvg = $info.resvg; vtracer = $info.vtracer }
}

function Check-Winget {
    $exe = Find-Exe 'winget' @("$env:LOCALAPPDATA\Microsoft\WindowsApps\winget.exe")
    $ver = $null
    if ($exe) {
        $r = Invoke-Exe $exe @('--version') 30
        if ($r.ExitCode -eq 0) { $ver = $r.Output } else { $exe = $null }
    }
    $script:HasWinget = [bool]$exe
    New-Result 'winget' ([bool]$exe) $ver $exe $null `
        ('Install "App Installer" from the Microsoft Store (ms-windows-store://pdp/?productid=9NBLGGH4NNS1) ' +
         'or from https://aka.ms/getwinget, then open a new terminal. Without winget, install the other ' +
         'components from the download pages named in their "manual" line.') $null
}

function Winget-Or([string]$Id, [string[]]$More, [string]$Page) {
    if ($script:HasWinget) { return , (@('winget', 'install', '-e', '--id', $Id) + $More + $WingetFlags) }
    $null
}

function Check-Python {
    $launcher = Find-Exe 'py' @("$env:LOCALAPPDATA\Programs\Python\Launcher\py.exe", "$env:WINDIR\py.exe")
    $pathPython = Find-Exe 'python'
    $viaPy = $null; $viaPython = $null
    if ($launcher) { $viaPy = Test-Python $launcher 'py' }
    if ($pathPython) { $viaPython = Test-Python $pathPython 'python' }
    $best = $viaPy
    if (-not $best -or ((Get-Version $best.version) -lt $MinPython -and $viaPython -and
            (Get-Version $viaPython.version) -ge $MinPython)) { $best = $viaPython }
    $script:Py = $best

    $cmd = Winget-Or 'Python.Python.3.13' @('--scope', 'user')
    $manual = 'Open a new terminal afterwards so PATH picks up py and python.'
    if (-not $script:HasWinget) { $manual = 'Install Python 3.13 from https://www.python.org/downloads/windows/ (keep "py launcher" checked), then open a new terminal.' }
    $problem = $null; $detail = $null; $ver = $null
    if ($best) {
        $ver = $best.version
        $detail = "run scripts with '$($best.cmd)' ($($best.exe))"
        if ((Get-Version $best.version) -lt $MinPython) { $problem = "Python $($best.version) is older than $MinPython" }
    }
    $results = @(New-Result 'python' ([bool]$best) $ver $detail $cmd $manual $problem)

    # python.exe from WindowsApps that does not run is the App Execution Alias opening the Store.
    $stub = "$env:LOCALAPPDATA\Microsoft\WindowsApps\python.exe"
    $aliasProblem = $null
    if ($pathPython -and -not $viaPython -and $pathPython -like '*\WindowsApps\*') {
        $aliasProblem = "'python' is the Microsoft Store alias ($stub), not a real Python"
    }
    elseif (-not $pathPython -and $viaPy) {
        $aliasProblem = "'python' is not on PATH"
    }
    if ($aliasProblem) {
        $results += New-Result 'python-alias' $true $null $aliasProblem $null `
            ('Run the scripts with "py" instead of "python", or turn off the alias: Settings > Apps > ' +
             'Advanced app settings > App execution aliases > "App Installer python.exe" and "python3.exe" off; ' +
             'then open a new terminal.') 'python command unusable'
    }
    $results
}

function Check-Module([string]$Name, [string]$Package) {
    $found = $false; $ver = $null; $cmd = $null
    $manual = $null
    if ($script:Py) {
        $ver = $script:Py.$Name
        $found = [bool]$ver
        $cmd = @($script:Py.cmd, '-m', 'pip', 'install', '--user', $Package)
    }
    else { $manual = 'Install Python first (component python).' }
    $detail = $null
    if ($script:Py) { $detail = "in $($script:Py.exe)" }
    New-Result $Name $found $ver $detail $cmd $manual $null
}

function Check-Browser {
    $exe = $null; $source = $null
    if ($env:ICON_CREATOR_BROWSER) {
        $exe = $env:ICON_CREATOR_BROWSER; $source = 'ICON_CREATOR_BROWSER'
        if (-not (Test-Path -LiteralPath $exe)) {
            return New-Result 'browser' $false $null "ICON_CREATOR_BROWSER points to a missing file: $exe" $null `
                'Fix or remove the ICON_CREATOR_BROWSER environment variable.' $null
        }
    }
    else {
        $candidates = @(
            "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
            "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
            "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
            "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe")
        foreach ($c in $candidates) { if ($c -and (Test-Path -LiteralPath $c)) { $exe = $c; break } }
        if (-not $exe) { $exe = Find-Exe 'msedge'; if (-not $exe) { $exe = Find-Exe 'chrome' } }
    }
    $ver = $null
    if ($exe) { $ver = (Get-Item -LiteralPath $exe).VersionInfo.ProductVersion }
    $detail = $exe
    if ($source) { $detail = "$exe (from $source)" }
    New-Result 'browser' ([bool]$exe) $ver $detail (Winget-Or 'Microsoft.Edge' @()) `
        'Microsoft Edge ships with Windows; reinstall it from https://www.microsoft.com/edge or set ICON_CREATOR_BROWSER to a Chromium browser.' $null
}

function Check-Pwsh {
    $exe = Find-Exe 'pwsh' @("$env:ProgramFiles\PowerShell\7\pwsh.exe")
    $ver = $null; $problem = $null
    if ($exe) {
        # The Store edition is an App Execution Alias without version information: ask it.
        if ($PSVersionTable.PSEdition -eq 'Core') { $v = $PSVersionTable.PSVersion }
        else {
            $r = Invoke-Exe $exe @('-NoProfile', '-NonInteractive', '-Command', '$PSVersionTable.PSVersion.ToString()') 30
            $v = Get-Version $r.Output
            if (-not $v) { $v = Get-Version (Get-Item -LiteralPath $exe).VersionInfo.ProductVersion }
        }
        if ($v) { $ver = "$v"; if ($v -lt $MinPwsh) { $problem = "PowerShell $ver is older than $MinPwsh" } }
        else { $problem = "pwsh does not start ($exe)" }
    }
    New-Result 'pwsh' ([bool]$exe) $ver $exe (Winget-Or 'Microsoft.PowerShell' @()) `
        'Open a new terminal afterwards. Without winget: https://aka.ms/powershell-release?tag=stable (MSI).' $problem
}

function Check-Blender {
    $exe = $null; $source = $null
    if ($env:BLENDER) { $exe = $env:BLENDER; $source = 'BLENDER' }
    else {
        $root = Join-Path $env:ProgramFiles 'Blender Foundation'
        $found = @(Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue |
            Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'blender.exe') } |
            Sort-Object { $v = Get-Version $_.Name; if ($v) { $v } else { [version]'0.0' } })
        if ($found.Count) { $exe = Join-Path $found[-1].FullName 'blender.exe' }
    }
    $ver = $null; $problem = $null
    if ($exe -and (Test-Path -LiteralPath $exe)) {
        $v = Get-Version (Get-Item -LiteralPath $exe).VersionInfo.ProductVersion
        if (-not $v) { $v = Get-Version (Split-Path -Leaf (Split-Path -Parent $exe)) }
        if ($v) { $ver = "$v"; if ($v -lt $MinBlender) { $problem = "Blender $v is older than $MinBlender" } }
    }
    elseif ($exe) {
        return New-Result 'blender' $false $null "BLENDER points to a missing file: $exe" $null `
            'Fix or remove the BLENDER environment variable.' $null
    }
    $detail = $exe
    if ($source) { $detail = "$exe (from $source)" }
    New-Result 'blender' ([bool]$exe) $ver $detail (Winget-Or 'BlenderFoundation.Blender' @()) `
        'About 400 MB. Without winget: https://www.blender.org/download/ . Or set BLENDER to blender.exe.' $problem
}

function Check-Node {
    $exe = Find-Exe 'node' @("$env:ProgramFiles\nodejs\node.exe")
    $ver = $null; $problem = $null
    if ($exe) {
        $r = Invoke-Exe $exe @('-v') 15
        $ver = $r.Output.TrimStart('v')
        if ((Get-Version $ver) -lt $MinNode) { $problem = "Node.js $ver is older than $MinNode (npx skills needs it)" }
    }
    New-Result 'node' ([bool]$exe) $ver 'only for "npx skills add/update"' (Winget-Or 'OpenJS.NodeJS.LTS' @()) `
        'Open a new terminal afterwards. Without winget: https://nodejs.org/' $problem
}

function Get-EffectivePolicy([hashtable]$Scopes, [string]$Default) {
    # Process scope is left out: it only lasts for the session that set it.
    foreach ($s in 'MachinePolicy', 'UserPolicy', 'CurrentUser', 'LocalMachine') {
        if ($Scopes[$s] -and $Scopes[$s] -ne 'Undefined') { return "$($Scopes[$s]) ($s)" }
    }
    "$Default (default)"
}

function Check-ExecutionPolicy {
    $hosts = @()
    $current = @{}
    foreach ($e in Get-ExecutionPolicy -List) { $current["$($e.Scope)"] = "$($e.ExecutionPolicy)" }
    $isCore = $PSVersionTable.PSEdition -eq 'Core'
    $hosts += [pscustomobject]@{ name = $(if ($isCore) { 'pwsh' } else { 'powershell' }); scopes = $current
                                 default = $(if ($isCore) { 'RemoteSigned' } else { 'Restricted' }) }
    $other = $null
    if ($isCore) { $other = Find-Exe 'powershell' @("$env:WINDIR\System32\WindowsPowerShell\v1.0\powershell.exe"); $otherName = 'powershell'; $otherDefault = 'Restricted' }
    else { $other = Find-Exe 'pwsh' @("$env:ProgramFiles\PowerShell\7\pwsh.exe"); $otherName = 'pwsh'; $otherDefault = 'RemoteSigned' }
    if ($other) {
        $r = Invoke-Exe $other @('-NoProfile', '-NonInteractive', '-Command',
            'Get-ExecutionPolicy -List | ForEach-Object { $_.Scope.ToString() + [char]61 + $_.ExecutionPolicy.ToString() }') 30
        if ($r.ExitCode -eq 0) {
            $sc = @{}
            foreach ($line in ($r.Output -split "`r?`n")) { $kv = $line -split '=', 2; if ($kv.Count -eq 2) { $sc[$kv[0].Trim()] = $kv[1].Trim() } }
            $hosts += [pscustomobject]@{ name = $otherName; scopes = $sc; default = $otherDefault }
        }
    }
    $parts = @(); $blocked = @()
    foreach ($h in $hosts) {
        $eff = Get-EffectivePolicy $h.scopes $h.default
        $parts += "$($h.name): $eff"
        if ($eff -match '^(Restricted|AllSigned)') { $blocked += $h.name }
    }
    $marked = @(Get-ChildItem -LiteralPath $SkillsDir -Recurse -Filter '*.ps1' -File -ErrorAction SilentlyContinue |
        Where-Object { Get-Item -LiteralPath $_.FullName -Stream 'Zone.Identifier' -ErrorAction SilentlyContinue })
    $problem = $null; $manual = $null; $cmd = $null
    if ($blocked.Count) {
        $problem = "scripts started with -File are blocked in $($blocked -join ', ')"
        $manual = 'Start every script with -ExecutionPolicy Bypass (pwsh -NoProfile -ExecutionPolicy Bypass -File ...), ' +
                  'or allow local scripts for this user once: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned ' +
                  '(in each of powershell and pwsh). A Group Policy (MachinePolicy/UserPolicy) cannot be overridden that way.'
    }
    if ($marked.Count) {
        $msg = "$($marked.Count) skill script(s) carry the downloaded-from-the-Internet mark, which RemoteSigned blocks"
        $problem = (@($problem, $msg) | Where-Object { $_ }) -join '; '
        $cmd = @('Get-ChildItem', '-LiteralPath', $SkillsDir, '-Recurse', '|', 'Unblock-File')
        if (-not $manual) { $manual = 'Or start the scripts with -ExecutionPolicy Bypass.' }
    }
    $r = New-Result 'execution-policy' $true ($parts -join '; ') $null $null $manual $problem
    if ($cmd) { $r.fix = "Get-ChildItem -LiteralPath '$SkillsDir' -Recurse | Unblock-File" }
    $r.command = $null
    $r
}

function Get-Report {
    $list = @()
    $list += Check-Winget
    $list += Check-Python
    $list += Check-Module 'pillow' 'pillow'
    $list += Check-Module 'resvg' 'resvg-py'
    $list += Check-Module 'vtracer' 'vtracer'
    $list += Check-Browser
    $list += Check-Pwsh
    $list += Check-Blender
    $list += Check-Node
    $list += Check-ExecutionPolicy
    $list
}

function Write-Report($Report) {
    if ($Json) {
        $clean = @($Report | Select-Object name, status, required, version, detail, fix, manual)
        ConvertTo-Json -InputObject $clean -Depth 4
        return
    }
    Write-Output "Setup check for '$Feature' (PowerShell $($PSVersionTable.PSVersion), $($PSVersionTable.PSEdition))"
    foreach ($r in $Report) {
        $info = (@($r.version, $r.detail) | Where-Object { $_ }) -join '  '
        Write-Output ('{0,-17} {1,-17} {2}' -f $r.name, $r.status, $info)
        if ($r.fix) { Write-Output "    fix:    $($r.fix)" }
        if ($r.manual) { Write-Output "    manual: $($r.manual)" }
    }
    $bad = @($Report | Where-Object { $_.required -and $_.status -ne 'OK' })
    if ($bad.Count) { Write-Output "Not ready: $(($bad | ForEach-Object name) -join ', ') missing for '$Feature'." }
    else { Write-Output "Ready for '$Feature'." }
}

$report = @(Get-Report)

if ($Install.Count) {
    $names = @($Install | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim().ToLower() } | Where-Object { $_ })
    if ($names -contains 'missing') {
        $names = @($names | Where-Object { $_ -ne 'missing' }) +
                 @($report | Where-Object { $_.required -and $_.status -ne 'OK' -and $Installable -contains $_.name } | ForEach-Object name)
    }
    $unknown = @($names | Where-Object { $Installable -notcontains $_ })
    if ($unknown.Count) { throw "Cannot install: $($unknown -join ', '). Installable: $($Installable -join ', ')." }
    # Python first: pip needs it, and the new interpreter must be found again before pip runs.
    foreach ($name in ($Installable | Where-Object { $names -contains $_ })) {
        if ($name -in 'pillow', 'resvg', 'vtracer') { Check-Python | Out-Null }
        $item = @(Get-Report | Where-Object name -eq $name)[0]
        if ($item.status -eq 'OK') { if (-not $Json) { Write-Output "$name is already OK." }; continue }
        if (-not $item.command) {
            if (-not $Json) { Write-Output "$name cannot be installed from here: $($item.manual)" }
            continue
        }
        $exe = $item.command[0]; $rest = @($item.command | Select-Object -Skip 1)
        if (-not $Json) { Write-Output "Installing $name : $(Format-Command $item.command)" }
        if ($exe -eq 'py' -or $exe -eq 'python') { $exe = $script:Py.path }
        $out = & $exe @rest 2>&1
        $code = $LASTEXITCODE
        if (-not $Json) { $out | Select-Object -Last 5 | ForEach-Object { Write-Output "    $_" } ; Write-Output "    exit code $code" }
        Update-SessionPath
    }
    $report = @(Get-Report)
}

Write-Report $report
$failed = @($report | Where-Object { $_.required -and $_.status -ne 'OK' })
if ($failed.Count) { exit 1 }
exit 0
