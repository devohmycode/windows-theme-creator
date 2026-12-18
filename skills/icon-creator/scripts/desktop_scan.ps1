# Read only the two desktop directories. Never launch a shortcut.
param([switch]$Pictures)
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
if ($Pictures) {
    Add-Type -AssemblyName System.Drawing
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class DesktopIcons {
    [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
    public struct Info {
        public IntPtr icon;
        public int index;
        public uint attributes;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst=260)] public string name;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst=80)] public string type;
    }
    [DllImport("shell32.dll", CharSet=CharSet.Unicode)]
    public static extern IntPtr SHGetFileInfo(string path, uint attributes, out Info info, uint size, uint flags);
    [DllImport("user32.dll")] public static extern bool DestroyIcon(IntPtr icon);
}
'@
}
function Get-Picture([string]$path) {
    $info = [DesktopIcons+Info]::new()
    $size = [Runtime.InteropServices.Marshal]::SizeOf($info)
    [void][DesktopIcons]::SHGetFileInfo($path, 0, [ref]$info, $size, 0x100)
    if (!$info.icon) { return }
    try {
        $bitmap = [Drawing.Icon]::FromHandle($info.icon).ToBitmap()
        $stream = [IO.MemoryStream]::new()
        $bitmap.Save($stream, [Drawing.Imaging.ImageFormat]::Png)
        [Convert]::ToBase64String($stream.ToArray())
    } finally {
        if ($bitmap) { $bitmap.Dispose() }
        if ($stream) { $stream.Dispose() }
        [void][DesktopIcons]::DestroyIcon($info.icon)
    }
}
$items = foreach ($place in 'DesktopDirectory','CommonDesktopDirectory') {
    $dir = [Environment]::GetFolderPath($place)
    if (!$dir -or !(Test-Path -LiteralPath $dir)) { continue }
    foreach ($f in Get-ChildItem -LiteralPath $dir) {
        $kind = if ($f.PSIsContainer) { 'folder' } elseif ($f.Extension -eq '.lnk') { 'program' } else { 'file' }
        $exe = $null
        $blocked = $place -ne 'DesktopDirectory' -or $kind -eq 'file' -or $f.FullName.Contains('%') -or
            [bool]($f.Attributes -band [IO.FileAttributes]::ReparsePoint)
        if (!$blocked -and $kind -eq 'program') {
            try {
                $link = $shell.CreateShortcut($f.FullName)
                if (!$link.Arguments -and $link.TargetPath -like '*.exe') {
                    $exe = [IO.Path]::GetFileNameWithoutExtension($link.TargetPath)
                }
            } catch { $blocked = $true }
        }
        $picture = if ($Pictures) { try { Get-Picture $f.FullName } catch { $null } }
        [ordered]@{ target=$f.FullName; kind=$kind; exe=$exe; blocked=$blocked; picture=$picture }
    }
}
ConvertTo-Json -InputObject @($items) -Compress
