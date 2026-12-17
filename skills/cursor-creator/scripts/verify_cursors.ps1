<#
.SYNOPSIS
    Decodes .cur and .ani files with the Windows cursor loader (LoadImage), size by size and
    frame by frame. Changes nothing.

.DESCRIPTION
    -List is a text file with one cursor path per line. For line i and each size, writes every
    frame as Windows decodes it (32-bit BGRA, top-down) to <OutDir>\<i>\<size>-<frame>.raw and
    prints "i size width height hotspotX hotspotY steps jiffies". cursors.py compares them with
    the images and hotspots written in the files: no difference proves that Windows reads each
    cursor exactly as it was produced. Frames come from GetCursorFrameInfo (user32, undocumented
    but present since Windows XP); a static cursor reports one step.

.EXAMPLE
    .\verify_cursors.ps1 -List $env:TEMP\cursors.txt -OutDir $env:TEMP\verify -Sizes 32,48,64
#>
param(
    [Parameter(Mandatory)] [string]$List,
    [Parameter(Mandatory)] [string]$OutDir,
    [string]$Sizes = "32,48,64,96,128"
)
$ErrorActionPreference = 'Stop'

$code = @'
using System;
using System.IO;
using System.Runtime.InteropServices;

public static class CursorDecoder {
    [StructLayout(LayoutKind.Sequential)] struct ICONINFO { public bool fIcon; public int xHotspot, yHotspot; public IntPtr hbmMask, hbmColor; }
    [StructLayout(LayoutKind.Sequential)] struct BITMAP { public int bmType, bmWidth, bmHeight, bmWidthBytes; public ushort bmPlanes, bmBitsPixel; public IntPtr bmBits; }
    [StructLayout(LayoutKind.Sequential)] struct BITMAPINFOHEADER { public int biSize, biWidth, biHeight; public short biPlanes, biBitCount; public int biCompression, biSizeImage, biXPelsPerMeter, biYPelsPerMeter, biClrUsed, biClrImportant; }
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr LoadImage(IntPtr hInst, string name, uint type, int cx, int cy, uint fuLoad);
    [DllImport("user32.dll")] static extern bool GetIconInfo(IntPtr h, out ICONINFO info);
    [DllImport("user32.dll")] static extern bool DestroyCursor(IntPtr h);
    [DllImport("user32.dll")] static extern IntPtr GetCursorFrameInfo(IntPtr hCursor, int reserved, int step, out int jiffies, out int steps);
    [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr hwnd);
    [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr hwnd, IntPtr hdc);
    [DllImport("gdi32.dll")] static extern int GetObject(IntPtr h, int size, ref BITMAP bm);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr h);
    [DllImport("gdi32.dll")] static extern int GetDIBits(IntPtr hdc, IntPtr hbm, uint start, uint lines, byte[] bits, ref BITMAPINFOHEADER bmi, uint usage);

    public static string Decode(string path, int size, string outDir) {
        IntPtr h = LoadImage(IntPtr.Zero, path, 2, size, size, 0x10); // IMAGE_CURSOR, LR_LOADFROMFILE
        if (h == IntPtr.Zero) throw new Exception("LoadImage failed for " + path + " at " + size + " px");
        int jiffies = 0, steps = 1;
        IntPtr first = GetCursorFrameInfo(h, 0, 0, out jiffies, out steps);
        if (first == IntPtr.Zero || steps < 1) { steps = 1; first = IntPtr.Zero; }
        int w = 0, ht = 0, hx = 0, hy = 0;
        for (int i = 0; i < steps; i++) {
            IntPtr frame = h;
            if (first != IntPtr.Zero) { int j, s; frame = GetCursorFrameInfo(h, 0, i, out j, out s); }
            ICONINFO ii;
            if (!GetIconInfo(frame, out ii)) throw new Exception("GetIconInfo failed, frame " + i);
            BITMAP bm = new BITMAP();
            GetObject(ii.hbmColor, Marshal.SizeOf(typeof(BITMAP)), ref bm);
            if (i == 0) { w = bm.bmWidth; ht = bm.bmHeight; hx = ii.xHotspot; hy = ii.yHotspot; }
            var bmi = new BITMAPINFOHEADER { biSize = 40, biWidth = bm.bmWidth, biHeight = -bm.bmHeight, biPlanes = 1, biBitCount = 32 };
            byte[] bits = new byte[bm.bmWidth * bm.bmHeight * 4];
            IntPtr dc = GetDC(IntPtr.Zero);
            int lines = GetDIBits(dc, ii.hbmColor, 0, (uint)bm.bmHeight, bits, ref bmi, 0);
            ReleaseDC(IntPtr.Zero, dc);
            DeleteObject(ii.hbmColor); DeleteObject(ii.hbmMask);
            if (lines != bm.bmHeight) throw new Exception("GetDIBits read " + lines + " lines out of " + bm.bmHeight);
            File.WriteAllBytes(Path.Combine(outDir, size + "-" + i + ".raw"), bits);
        }
        DestroyCursor(h);
        return size + " " + w + " " + ht + " " + hx + " " + hy + " " + steps + " " + jiffies;
    }
}
'@
Add-Type -TypeDefinition $code

$paths = @(Get-Content -LiteralPath $List -Encoding UTF8 | Where-Object { $_.Trim() })   # @(): one line stays an array
for ($i = 0; $i -lt $paths.Count; $i++) {
    $dir = Join-Path $OutDir "$i"
    New-Item -ItemType Directory -Force $dir | Out-Null
    foreach ($s in $Sizes.Split(',') | ForEach-Object { [int]$_ }) {
        "$i " + [CursorDecoder]::Decode($paths[$i], $s, $dir)
    }
}
