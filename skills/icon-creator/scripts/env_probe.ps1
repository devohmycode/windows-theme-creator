<#
.SYNOPSIS
    Reads how this Windows session looks (theme, accent, wallpapers, displays, icon and pointer
    sizes) and prints it as JSON. Changes nothing.

.DESCRIPTION
    Runs on Windows PowerShell 5.1 and PowerShell 7. Sources:

      theme          HKCU\...\Themes\Personalize AppsUseLightTheme, SystemUsesLightTheme
      accent         HKCU\...\DWM AccentColor (ABGR), ColorPrevalence (title bars);
                     Personalize ColorPrevalence (Start and taskbar)
      transparency   Personalize EnableTransparency
      background     HKCU\...\Explorer\Wallpapers BackgroundType (picture, solid, slideshow,
                     spotlight), HKCU\Control Panel\Colors Background
      wallpapers     IDesktopWallpaper per monitor (device path, rectangle, picture, position);
                     else HKCU\Control Panel\Desktop WallPaper / WallpaperStyle / TileWallpaper and
                     %APPDATA%\Microsoft\Windows\Themes\TranscodedWallpaper
      displays       EnumDisplayMonitors + GetDpiForMonitor, read per-monitor DPI aware (physical
                     pixels, scale in %)
      desktopIconSize  HKCU\Software\Microsoft\Windows\Shell\Bags\1\Desktop IconSize
      cursorSize       HKCU\Control Panel\Cursors CursorBaseSize
      windows        HKLM\...\Windows NT\CurrentVersion

    Monitor rectangles and display bounds are in physical pixels of the virtual desktop. Values
    that cannot be read are null.

.EXAMPLE
    pwsh -NoProfile -File env_probe.ps1
.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File env_probe.ps1 | ConvertFrom-Json
#>
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }

if (-not ('EnvProbe.Native' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

namespace EnvProbe {
    [StructLayout(LayoutKind.Sequential)]
    public struct RECT { public int Left, Top, Right, Bottom; }

    [ComImport, Guid("B92B56A9-8B55-4E14-9A89-0199BBB6F93B"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IDesktopWallpaper {
        void SetWallpaper([MarshalAs(UnmanagedType.LPWStr)] string monitorID, [MarshalAs(UnmanagedType.LPWStr)] string wallpaper);
        [return: MarshalAs(UnmanagedType.LPWStr)] string GetWallpaper([MarshalAs(UnmanagedType.LPWStr)] string monitorID);
        [return: MarshalAs(UnmanagedType.LPWStr)] string GetMonitorDevicePathAt(uint monitorIndex);
        uint GetMonitorDevicePathCount();
        RECT GetMonitorRECT([MarshalAs(UnmanagedType.LPWStr)] string monitorID);
        void SetBackgroundColor(uint color);
        uint GetBackgroundColor();
        void SetPosition(int position);
        int GetPosition();
        void SetSlideshow(IntPtr items);
        IntPtr GetSlideshow();
        void SetSlideshowOptions(int options, uint slideshowTick);
        void GetSlideshowOptions(out int options, out uint slideshowTick);
        void AdvanceSlideshow([MarshalAs(UnmanagedType.LPWStr)] string monitorID, int direction);
        int GetStatus();
        void Enable([MarshalAs(UnmanagedType.Bool)] bool enable);
    }

    [ComImport, Guid("C2CF3110-460E-4fc1-B9D0-8A1C0C9CC4BD")]
    class DesktopWallpaperClass { }

    public class Monitor {
        public string Device; public int X, Y, Width, Height; public bool Primary; public int Dpi;
        public int WorkX, WorkY, WorkWidth, WorkHeight;
    }

    public class Wallpaper {
        public string Monitor; public int X, Y, Width, Height; public string Path;
    }

    public class WallpaperState {
        public List<Wallpaper> Monitors = new List<Wallpaper>();
        public int Position = -1; public long Background = -1; public int Status = -1; public string Error;
    }

    public static class Native {
        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        struct MONITORINFOEX {
            public int cbSize; public RECT rcMonitor; public RECT rcWork; public uint dwFlags;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string szDevice;
        }
        delegate bool MonitorEnumProc(IntPtr hMonitor, IntPtr hdc, ref RECT rect, IntPtr data);
        [DllImport("user32.dll")] static extern bool EnumDisplayMonitors(IntPtr hdc, IntPtr clip, MonitorEnumProc proc, IntPtr data);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern bool GetMonitorInfo(IntPtr hMonitor, ref MONITORINFOEX info);
        [DllImport("shcore.dll")] static extern int GetDpiForMonitor(IntPtr hMonitor, int type, out uint dpiX, out uint dpiY);
        [DllImport("user32.dll")] static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);

        // Per-monitor aware for this thread only, so that rectangles are physical pixels and
        // GetDpiForMonitor returns each monitor's own scale instead of 96.
        static IntPtr Aware() {
            try { return SetThreadDpiAwarenessContext(new IntPtr(-4)); } catch { return IntPtr.Zero; }
        }
        static void Restore(IntPtr previous) {
            if (previous != IntPtr.Zero) { try { SetThreadDpiAwarenessContext(previous); } catch { } }
        }

        public static List<Monitor> Monitors() {
            var list = new List<Monitor>();
            IntPtr previous = Aware();
            try {
                EnumDisplayMonitors(IntPtr.Zero, IntPtr.Zero, delegate (IntPtr h, IntPtr hdc, ref RECT r, IntPtr d) {
                    var info = new MONITORINFOEX();
                    info.cbSize = Marshal.SizeOf(typeof(MONITORINFOEX));
                    if (!GetMonitorInfo(h, ref info)) return true;
                    uint dx = 96, dy = 96;
                    try { if (GetDpiForMonitor(h, 0, out dx, out dy) != 0) dx = 96; } catch { dx = 96; }
                    var m = new Monitor();
                    m.Device = info.szDevice;
                    m.X = info.rcMonitor.Left; m.Y = info.rcMonitor.Top;
                    m.Width = info.rcMonitor.Right - info.rcMonitor.Left; m.Height = info.rcMonitor.Bottom - info.rcMonitor.Top;
                    m.WorkX = info.rcWork.Left; m.WorkY = info.rcWork.Top;
                    m.WorkWidth = info.rcWork.Right - info.rcWork.Left; m.WorkHeight = info.rcWork.Bottom - info.rcWork.Top;
                    m.Primary = (info.dwFlags & 1) != 0;
                    m.Dpi = (int)dx;
                    list.Add(m);
                    return true;
                }, IntPtr.Zero);
            } finally { Restore(previous); }
            return list;
        }

        public static WallpaperState Wallpapers() {
            var state = new WallpaperState();
            IntPtr previous = Aware();
            try {
                var dw = (IDesktopWallpaper)new DesktopWallpaperClass();
                uint count = dw.GetMonitorDevicePathCount();
                for (uint i = 0; i < count; i++) {
                    string id = dw.GetMonitorDevicePathAt(i);
                    RECT r;
                    // Monitors that are attached but not part of the desktop throw here.
                    try { r = dw.GetMonitorRECT(id); } catch { continue; }
                    var w = new Wallpaper();
                    w.Monitor = id; w.X = r.Left; w.Y = r.Top; w.Width = r.Right - r.Left; w.Height = r.Bottom - r.Top;
                    try { w.Path = dw.GetWallpaper(id); } catch { w.Path = null; }
                    state.Monitors.Add(w);
                }
                try { state.Position = dw.GetPosition(); } catch { }
                try { state.Background = dw.GetBackgroundColor(); } catch { }
                try { state.Status = dw.GetStatus(); } catch { }
                Marshal.ReleaseComObject(dw);
            } catch (Exception e) {
                state.Error = e.Message;
            } finally { Restore(previous); }
            return state;
        }
    }
}
'@
}

function Get-Reg([string]$Path, [string]$Name) {
    try { (Get-ItemProperty -LiteralPath $Path -Name $Name -ErrorAction Stop).$Name } catch { $null }
}

function Hex([int]$R, [int]$G, [int]$B) { '#{0:X2}{1:X2}{2:X2}' -f $R, $G, $B }

function Bool($Value) { if ($null -eq $Value) { $null } else { [int]$Value -ne 0 } }

$personalize = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'
$dwm = 'HKCU:\Software\Microsoft\Windows\DWM'
$desktop = 'HKCU:\Control Panel\Desktop'

$apps = Get-Reg $personalize 'AppsUseLightTheme'
$system = Get-Reg $personalize 'SystemUsesLightTheme'
$theme = [ordered]@{
    apps   = $(if ($null -eq $apps) { 'light' } elseif ($apps) { 'light' } else { 'dark' })
    system = $(if ($null -eq $system) { 'light' } elseif ($system) { 'light' } else { 'dark' })
}

$accentColor = $null
$abgr = Get-Reg $dwm 'AccentColor'
if ($null -ne $abgr) {
    $v = [uint32]([int64]$abgr -band 0xFFFFFFFF)
    $accentColor = Hex ($v -band 0xFF) (($v -shr 8) -band 0xFF) (($v -shr 16) -band 0xFF)
}
$accent = [ordered]@{
    color        = $accentColor
    titleBars    = Bool (Get-Reg $dwm 'ColorPrevalence')
    startTaskbar = Bool (Get-Reg $personalize 'ColorPrevalence')
    automatic    = Bool (Get-Reg $desktop 'AutoColorization')
}

$solid = $null
$rgb = Get-Reg 'HKCU:\Control Panel\Colors' 'Background'
if ($rgb -and $rgb -match '^\s*(\d+)\s+(\d+)\s+(\d+)\s*$') { $solid = Hex ([int]$Matches[1]) ([int]$Matches[2]) ([int]$Matches[3]) }

$types = @{ 0 = 'picture'; 1 = 'solid'; 2 = 'slideshow'; 3 = 'spotlight' }
$bgType = Get-Reg 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Wallpapers' 'BackgroundType'
$positions = @{ 0 = 'center'; 1 = 'tile'; 2 = 'stretch'; 3 = 'fit'; 4 = 'fill'; 5 = 'span' }

$state = $null
try { $state = [EnvProbe.Native]::Wallpapers() } catch { $state = $null }

$position = $null
if ($state -and $state.Position -ge 0) { $position = $positions[[int]$state.Position] }
if (-not $position) {
    $style = "$(Get-Reg $desktop 'WallpaperStyle')"; $tile = "$(Get-Reg $desktop 'TileWallpaper')"
    if ($tile -eq '1') { $position = 'tile' }
    else { $position = @{ '0' = 'center'; '2' = 'stretch'; '6' = 'fit'; '10' = 'fill'; '22' = 'span' }[$style] }
}
if ($state -and $state.Background -ge 0 -and -not $solid) {
    $c = [int64]$state.Background
    $solid = Hex ($c -band 0xFF) (($c -shr 8) -band 0xFF) (($c -shr 16) -band 0xFF)
}

$type = $null
if ($null -ne $bgType) { $type = $types[[int]$bgType] }
$slideshow = ($type -eq 'slideshow')
if ($state -and $state.Status -ge 0 -and ($state.Status -band 2)) { $slideshow = $true }
$spotlightEnabled = Get-Reg 'HKCU:\Software\Microsoft\Windows\CurrentVersion\DesktopSpotlight\Settings' 'EnabledState'
$spotlight = ($type -eq 'spotlight') -or ($null -ne $spotlightEnabled -and [int]$spotlightEnabled -eq 1 -and $type -ne 'picture' -and $type -ne 'solid' -and $type -ne 'slideshow')
if (-not $type) { if ($slideshow) { $type = 'slideshow' } elseif ($spotlight) { $type = 'spotlight' } }

$fallbackFile = Get-Reg $desktop 'WallPaper'
$transcoded = Join-Path $env:APPDATA 'Microsoft\Windows\Themes\TranscodedWallpaper'

function Resolve-Picture([string]$Path, [int]$Index) {
    if ($Path -and (Test-Path -LiteralPath $Path -PathType Leaf)) { return @($Path, 'IDesktopWallpaper') }
    # Windows keeps a copy of each monitor's picture when the original is gone or was a slideshow.
    $per = Join-Path $env:APPDATA ('Microsoft\Windows\Themes\Transcoded_{0:D3}' -f $Index)
    if (Test-Path -LiteralPath $per -PathType Leaf) { return @($per, 'Transcoded') }
    if ($fallbackFile -and (Test-Path -LiteralPath $fallbackFile -PathType Leaf)) { return @($fallbackFile, 'registry') }
    if (Test-Path -LiteralPath $transcoded -PathType Leaf) { return @($transcoded, 'TranscodedWallpaper') }
    @($null, $null)
}

$wallpapers = @()
if ($state -and $state.Monitors.Count) {
    $i = 0
    foreach ($m in $state.Monitors) {
        $pic = @($null, $null)
        if ($type -ne 'solid') { $pic = Resolve-Picture $m.Path $i }
        $wallpapers += [ordered]@{
            monitor = $m.Monitor
            rect = [ordered]@{ x = $m.X; y = $m.Y; width = $m.Width; height = $m.Height }
            path = $pic[0]; configured = $(if ($m.Path) { $m.Path } else { $null }); source = $pic[1]
            position = $position
        }
        $i++
    }
}
elseif ($type -ne 'solid') {
    $pic = Resolve-Picture $null 0
    $wallpapers += [ordered]@{ monitor = $null; rect = $null; path = $pic[0]; configured = $fallbackFile
                               source = $pic[1]; position = $position }
}

$displays = @()
try {
    foreach ($m in [EnvProbe.Native]::Monitors()) {
        $displays += [ordered]@{
            device = $m.Device; x = $m.X; y = $m.Y; width = $m.Width; height = $m.Height; primary = $m.Primary
            dpi = $m.Dpi; scale = [int][math]::Round($m.Dpi * 100 / 96)
            workArea = [ordered]@{ x = $m.WorkX; y = $m.WorkY; width = $m.WorkWidth; height = $m.WorkHeight }
        }
    }
} catch { }

$iconSize = Get-Reg 'HKCU:\Software\Microsoft\Windows\Shell\Bags\1\Desktop' 'IconSize'
$cursor = Get-Reg 'HKCU:\Control Panel\Cursors' 'CursorBaseSize'
$nt = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$build = Get-Reg $nt 'CurrentBuild'
$name = Get-Reg $nt 'ProductName'
if ($build -and [int]$build -ge 22000 -and $name) { $name = $name -replace 'Windows 10', 'Windows 11' }

$result = [ordered]@{
    probe        = 1
    windows      = [ordered]@{ name = $name; version = (Get-Reg $nt 'DisplayVersion'); build = $(if ($build) { [int]$build } else { $null }); ubr = (Get-Reg $nt 'UBR') }
    theme        = $theme
    accent       = $accent
    transparency = Bool (Get-Reg $personalize 'EnableTransparency')
    background   = [ordered]@{ type = $type; color = $solid; slideshow = $slideshow; spotlight = $spotlight; position = $position }
    wallpapers   = @($wallpapers)
    displays     = @($displays)
    desktopIconSize = $(if ($null -ne $iconSize) { [int]$iconSize } else { $null })
    cursorSize   = $(if ($null -ne $cursor) { [int]$cursor } else { $null })
    errors       = @(@($(if ($state -and $state.Error) { "IDesktopWallpaper: $($state.Error)" })) | Where-Object { $_ })
}
ConvertTo-Json -InputObject $result -Depth 6
