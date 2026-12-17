<#
.SYNOPSIS
    Decodes every size of an .ico with the Windows icon loader (LoadImage).

.DESCRIPTION
    For each requested size, writes the image as Windows decodes it (32-bit BGRA, top-down)
    to <OutDir>\<size>.raw. engine.py then compares these images with the ones in the file:
    a zero difference proves that Windows reads the icon exactly as it was produced, alpha included.

.EXAMPLE
    .\verify_windows.ps1 -Ico D:\Icons\Text.ico -OutDir $env:TEMP\verify -Sizes 16,32,48,256
#>
param(
    [Parameter(Mandatory)] [string]$Ico,
    [Parameter(Mandatory)] [string]$OutDir,
    [string]$Sizes = "16,20,24,32,40,48,64,96,256"
)
$ErrorActionPreference = 'Stop'

$code = @'
using System;
using System.Runtime.InteropServices;

public static class IconDecoder {
    [StructLayout(LayoutKind.Sequential)] struct ICONINFO { public bool fIcon; public int xHotspot, yHotspot; public IntPtr hbmMask, hbmColor; }
    [StructLayout(LayoutKind.Sequential)] struct BITMAPINFOHEADER { public int biSize, biWidth, biHeight; public short biPlanes, biBitCount; public int biCompression, biSizeImage, biXPelsPerMeter, biYPelsPerMeter, biClrUsed, biClrImportant; }
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr LoadImage(IntPtr hInst, string name, uint type, int cx, int cy, uint fuLoad);
    [DllImport("user32.dll")] static extern bool GetIconInfo(IntPtr hIcon, out ICONINFO info);
    [DllImport("user32.dll")] static extern bool DestroyIcon(IntPtr h);
    [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr hwnd);
    [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr hwnd, IntPtr hdc);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr h);
    [DllImport("gdi32.dll")] static extern int GetDIBits(IntPtr hdc, IntPtr hbm, uint start, uint lines, byte[] bits, ref BITMAPINFOHEADER bmi, uint usage);

    public static byte[] Decode(string path, int size) {
        IntPtr h = LoadImage(IntPtr.Zero, path, 1, size, size, 0x10); // IMAGE_ICON, LR_LOADFROMFILE
        if (h == IntPtr.Zero) throw new Exception("LoadImage failed for " + size + " px");
        ICONINFO ii;
        GetIconInfo(h, out ii);
        var bmi = new BITMAPINFOHEADER { biSize = 40, biWidth = size, biHeight = -size, biPlanes = 1, biBitCount = 32 };
        byte[] bits = new byte[size * size * 4];
        IntPtr dc = GetDC(IntPtr.Zero);
        int lines = GetDIBits(dc, ii.hbmColor, 0, (uint)size, bits, ref bmi, 0);
        ReleaseDC(IntPtr.Zero, dc);
        DeleteObject(ii.hbmColor); DeleteObject(ii.hbmMask); DestroyIcon(h);
        if (lines != size) throw new Exception("GetDIBits: read " + lines + " lines out of " + size);
        return bits;
    }
}
'@
Add-Type -TypeDefinition $code

New-Item -ItemType Directory -Force $OutDir | Out-Null
foreach ($s in $Sizes.Split(',') | ForEach-Object { [int]$_ }) {
    [IO.File]::WriteAllBytes((Join-Path $OutDir "$s.raw"), [IconDecoder]::Decode($Ico, $s))
}
