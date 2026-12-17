# Cursor files and Windows facts

Observations marked **here** refer to a Windows 11 test machine. Use `verify` on the target system.

## .cur

The `.ico` layout with type 2 ([Wikipedia](https://en.wikipedia.org/wiki/ICO_(file_format)),
[Raymond Chen](https://devblogs.microsoft.com/oldnewthing/20231025-00/?p=108925)):

| Offset | Size | Field |
|---|---|---|
| 0 | WORD | reserved, 0 |
| 2 | WORD | type: 1 icon, **2 cursor** |
| 4 | WORD | number of images |
| 6 + 16 i | BYTE ×4 | width, height (0 = 256), colors 0, reserved 0 |
| +4 | WORD | **hotspot X** (the planes field of an icon) |
| +6 | WORD | **hotspot Y** (the bit-count field of an icon) |
| +8 | DWORD | size of the image block |
| +12 | DWORD | offset of the block from the start of the file |

Each block is a BMP (BITMAPINFOHEADER, height doubled, 32-bit BGRA bottom-up with straight alpha,
then a 1-bit AND mask, 1 where alpha is 0) or a whole PNG file. `cursor_engine.dib_block` writes the BMP.

**Here**: Windows' aero cursors hold 32, 48, 64, 96 and 128 px, all 32-bit BMP, never PNG, with
a hotspot per size that is not an exact proportional scale (each size drawn on its own):

| File | Hotspots 32 / 48 / 64 / 96 / 128 | Art at 32 px |
|---|---|---|
| aero_arrow.cur | 0,0 at every size | 12 × 19, tip at 0,0, anti-aliased |
| aero_link.cur (hand) | 6,0 / 10,0 / 13,0 / 20,0 / 25,0 | 18 × 24 |
| aero_move.cur | 11,11 / 17,17 / 22,22 / 34,34 / 45,45 | 23 × 23 |
| aero_ns.cur | 4,11 … 19,45 | 9 × 23 |
| aero_unavail.cur | 8,8 … 31,31 | 16 × 16 |
| aero_pin.cur, aero_person.cur | 6,0 … 25,0 | hand with a badge |

`_l` and `_xl` files are the large and extra-large schemes, each again 32 to 128 px.

## .ani

A RIFF form `ACON` ([Wikipedia](https://en.wikipedia.org/wiki/ANI_(file_format)),
[AniTuner](https://www.gdgsoft.com/anituner/help/aniformat.htm)); chunks are padded to an even
length, the pad not counted in the size:

```
RIFF <size> ACON
  [LIST <size> INFO  INAM "title"  IART "author"]     optional, ignored by Windows
  anih <36>  cbSize=36, frames, steps, cx=0, cy=0, bitcount, planes, jiffies, flags
  [rate <4·steps>]  jiffies per step                  optional
  [seq  <4·steps>]  frame index per step              optional (flag AF_SEQUENCE = 2)
  LIST <size> fram  icon <size> <a whole .cur>  …
```

One jiffy is 1/60 s; `flags` has AF_ICON = 1 (frames are icons or cursors). **Here**:
`aero_busy.ani` and `aero_working.ani` have 18 frames, 18 steps, 3 jiffies (0.9 s per turn),
flags 1, no `rate`, `seq ` or INFO; each frame a `.cur` of 64, 48 and 32 px (hotspot 32,32 /
24,24 / 16,16 for busy; on the arrow tip for working). `cursor_files.ani_bytes` writes the same.

**Here, LoadImage limits** (tested): an `.ani` whose frames hold 32 to 128 px all in BMP (136 KB
per frame) is refused, whatever the number of frames (9 frames, 1.2 MB, fail); frames of 32 to
96 px in BMP (69 KB) or 128 px alone load. PNG entries inside frames load, but Windows does not
give back the same pixels (thousands differ at 96 and 128 px, semi-transparent ones included).
Hence `ANI_SIZES = (32, 48, 64, 96)` in `cursors.py`, all in BMP. The limit is per frame, not
per file: 36, 48 and 60 frames of 69 KB (2.5 to 4.1 MB) load, with their steps and timing. The
W11 pack installed here uses 37 frames of 2 jiffies; this skill uses 36. When asked for a size missing
from the frames, Windows enlarges the largest one (an `.ani` of 32-64 px read at 128 px gives
128 × 128 with hotspot 64,64); Windows' own animated cursors stop at 64 px.

## Checking with Windows

`verify_cursors.ps1` loads each file with `LoadImage(IMAGE_CURSOR, LR_LOADFROMFILE)` at each
size, reads the hotspot with `GetIconInfo`, the frames with `GetCursorFrameInfo` (user32,
undocumented, present since XP; a static cursor reports 1 step) and the pixels with `GetDIBits`.
`cursors.py verify` compares them with the file: no difference means Windows shows exactly what
was drawn.

## Sizes and display scale

Windows steps the cursor size with the display scale: 32 px below 150 %, then 48, 64, 96 and
128 px at 400 % ([About Cursors](https://learn.microsoft.com/en-us/windows/win32/menurc/about-cursors)).
The pointer-size slider of Settings writes `HKCU\Control Panel\Cursors\CursorBaseSize` (32 here);
its steps of 16 px up to 256 come from a Microsoft Q&A answer, not the documentation.
Windows' own cursors stop at 128 px.

## Registry and schemes

**Here**: `HKCU\Control Panel\Cursors` holds one REG_EXPAND_SZ value per role, `(Default)` =
the scheme name, `Scheme Source` (DWORD: 1 for a user scheme here; 2 is reported for system
schemes, so most likely 0 none, 1 user, 2 system), `CursorBaseSize`, `ContactVisualization`,
`GestureVisualization`. Schemes: `HKCU\Control Panel\Cursors\Schemes` (user) and
`HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Control Panel\Cursors\Schemes` (12 system schemes
here), one value per scheme, 17 comma-separated paths in this order:

```
Arrow, Help, AppStarting, Wait, Crosshair, IBeam, NWPen, No, SizeNS, SizeWE,
SizeNWSE, SizeNESW, SizeAll, UpArrow, Hand, Pin, Person
```

System schemes add an 18th item, their display name (`@main.cpl,-1020`); an empty slot means
the built-in cursor (Windows Aero leaves Crosshair and IBeam empty). Writing the values changes
nothing until `SystemParametersInfo(SPI_SETCURSORS = 0x0057, 0, NULL, SPIF_UPDATEINIFILE |
SPIF_SENDCHANGE)` reloads them ([SystemParametersInfo](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-systemparametersinfow),
[Scripting Guy](https://devblogs.microsoft.com/scripting/?p=4314)). Windows' pointer shadow is a
separate setting (`SPI_SETCURSORSHADOW` 0x101B): a shadow baked into a cursor doubles it.

Names in Settings: Normal select, Help select, Working in background, Busy, Precision select,
Text select, Handwriting, Unavailable, Vertical resize, Horizontal resize, Diagonal resize 1 and
2, Move, Alternate select, Link select, Location select, Person select.

## install.inf

The usual file of cursor packs, written in every set by `cursors.py` (ASCII, CRLF):
`[DefaultInstall]` copies the 17 files (`[Scheme.Cur]`) to `%10%\Cursors\<scheme>` (`%10%` is
the Windows folder: right-click > Install asks for administrator rights), adds the scheme to
`HKCU\Control Panel\Cursors\Schemes` (17 paths in the order above, `0x00020000` =
REG_EXPAND_SZ) and writes the role values, `(Default)` and `Scheme Source` = 1 (`0x00010001` =
DWORD) under `HKCU\Control Panel\Cursors`. An INF cannot call `SPI_SETCURSORS`, so, as cursor
packs do, it leaves in `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce\Setup` the command
`rundll32.exe shell32.dll,Control_RunDLL main.cpl @0,1`, run once the install is over: Mouse
Properties opens on its Pointers tab (tab 1) with the scheme selected, and OK applies it (if the
window does not open, the cursors change at the next sign-in)
([AddReg directive](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/inf-addreg-directive),
[DIRIDs](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/using-dirids)).
The installer changes Windows and bypasses the per-project restoration record.
Use `apply_cursors.ps1 plan` for a read-only review instead.

## Themes

**Here**: the shipped `.theme` files have a `[Control Panel\Cursors]` section with 15 roles
(no Pin, no Person), `DefaultValue=Windows Default` and `DefaultValue.MUI`; empty values
(`Crosshair=`, `IBeam=`) mean the built-in cursor ([format](https://learn.microsoft.com/en-us/windows/win32/controls/themesfileformat-overview)).

## Also here

`C:\Windows\Cursors` holds 17 SVG cursors (viewBox 0 0 32 32, fill `#FFFFFE`, stroke `#000001`,
stroke width 1), apparently the sources of the recolorable accessibility pointers: a reference
for proportions.

## Tools

- [clickgen](https://github.com/ful1e5/clickgen) (Python, MIT): writes PNG entries only, the
  same hotspot at every size, no `seq `; worth reading, not reusing as is.
- [win2xcur](https://github.com/quantum5/win2xcur) (GPL-3.0): `inspectcur` dumps sizes, hotspots
  and delays; do not copy its code into this skill.
- Pillow reads `.cur` (largest image); `cursors.py inspect` gives every entry and frame.
