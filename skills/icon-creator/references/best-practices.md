# Windows icon best practices

Summary of Microsoft's official guides (sources at the end). Rules marked **(Win32)** come from
the guide written for Windows 7, which Microsoft says still applies in principle.

## Contents
1. Sizes and uses
2. Small sizes
3. Shape and metaphor
4. Colors and gradients
5. Contrast
6. Layers, shadows, light, perspective
7. Overlays (shortcuts, annotations)
8. .ico format
9. Checks to run

## 1. Sizes and uses

Windows looks for the exact size first; otherwise it takes **the next size above and scales it
down**. The more sizes in the file, the sharper the display. A 256 px image guarantees that
Windows only ever scales down, never up.

| Location (Windows 11) | 100 % | 125 % | 150 % | 200 % | 250 % | 300 % | 400 % |
|---|---|---|---|---|---|---|---|
| Context menu, title bar, system tray | 16 | 20 | 24 | 32 | 40 | 48 | 64 |
| Taskbar, search results, Start "All apps" list | 24 | 30 | 36 | 48 | 60 | 72 | 96 |
| Start pins | 32 | 40 | 48 | 64 | 80 | 96 | 256 |

- **Minimum**: 16, 24, 32, 48 and 256.
- **Full application set**: 16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 80, 96, 256
  (`--sizes app` in `ico_tool.py`).
- **Folder icons** (default set of the scripts): 16, 20, 24, 32, 40, 48, 64, 96, 256. They cover
  File Explorer's small icons (16 to 32 depending on scaling), medium icons (48), large icons
  (96, scaled down from 256) and extra large icons (256).
- **(Win32)** Adding 40 px makes Alt+Tab sharper; 24 and 64 px served the classic mode.

## 2. Small sizes

This is where quality is decided: an icon scaled down from 256 px is blurry at 16 px.

- **Simplify and exaggerate**: each size has its own level of detail. The smaller the icon, the
  more its defining details are enlarged and the others sacrificed. (Win32)
- **Fit the pixel grid**: edges on whole pixels, 1 px lines on one pixel (not straddling two),
  details separated by at least 1 px of empty space.
- **16 px and below: front view, no perspective. 24 px and below: no drop shadow.** (Win32)
- Draw 16, 20 and 24 px **pixel by pixel** (ASCII patterns of the emblems), then check zoomed in.
- Test every size on light and dark backgrounds, and in the real interface.

## 3. Shape and metaphor

- **One clear metaphor**, two at most; as literal as possible (envelope = mail). A good test:
  the icon is understood without its name.
- **No text** in the icon: the name is displayed next to it.
- **48 px grid**: Microsoft aligns its icons on a 48 × 48 grid. Rounded corners: 2 px radius at
  48 px for an outer corner, 1 px for an inner corner.
- **Balanced silhouette**: no extremes of very thick and very thin; as few shapes and corners as possible.
- **Details only on the main layer**, and only when they stay legible small.
- **Transparent background**: the icon sits on any background. A backplate requires light and
  dark variants.

## 4. Colors and gradients

- Do not rely on color alone to convey meaning: shape and metaphor first.
- **Subtle gradients**: one or two steps; default angle 120°; ambient light from **the top
  left**. No tight transitions that imitate a reflection.
- **Monochrome palette** (Microsoft's method): three colors of the same hue (the light one
  brighter, the dark one less saturated), three steps between each; tints toward white and shades
  toward black only for extra contrast. `engine.tone()` computes these steps in OKLCH (perceptually
  even lightness).
- **Analogous palette**: same method with three neighboring hues; light hues at the top left.

## 5. Contrast

- Use values **in all three ranges**: dark, medium, light.
- **At least half of the icon must reach a 3:1 contrast ratio on the light and on the dark
  theme.** `ico_tool.py verify` measures it (reference backgrounds: white and #191919); judge the icon on the
  user's own backgrounds too (`environment.py`: desktop wallpaper, File Explorer theme).
- **Yellow never passes on a light background until it is brown; reds struggle on dark
  backgrounds.** The Windows yellow folder fails on white itself: acceptable for a folder, not for
  an emblem that carries the meaning.
- Windows 11 no longer requires high contrast versions of application icons.

## 6. Layers, shadows, light, perspective

- **Flat objects stacked**, perpendicular to the viewing angle; as few layers as possible.
- **Inner shadows** to separate layers: a light shadow on a dark shape works best; they are set
  at 48 px, then scaled.
- **(Win32)** Light from above, slightly in front and to the left; shadows cast to the back
  right, 30 to 50 % opacity. Flat icon shadow: black, 22 to 50 %, angle 120-130°, distance 3 px at
  256 down to 1 px at 32, blur 7 px at 256 down to 2 px at 32.
- **Perspective**: Windows 11 draws straight on. Exceptions: when the metaphor does not read
  without another side (a cylinder), or for a 3D application.

## 7. Overlays (shortcuts, annotations)

- **(Win32)** The shortcut arrow and other overlays sit **at the bottom left** and cover about
  25 % of the icon (10 × 10 px on a 16 px icon). Put nothing essential in that corner.
- Annotations and Fluent "modifiers" go **at the bottom right**, one at a time.

## 8. .ico format

- An .ico holds several images. Since Vista, an image can be a **PNG** (32-bit ARGB, no mask:
  Windows derives it from alpha). Some old editors crash on such entries.
- **(Win32)** Only the 256 px image should be compressed: the scripts write **32-bit BMP
  (alpha + AND mask)** below 256 px and **PNG at 256 px**. This is the most compatible format.
- The Win32 guide also asked for 8-bit and 4-bit versions for Windows 7 Remote Desktop: useless
  today, the scripts do not produce them.

## 9. Checks to run

1. Sheet `preview.png`: every size on light and dark backgrounds; 16-48 px zoomed.
2. `ico_tool.py verify`: Windows decodes every size exactly (difference ≤ 2/255); 3:1 contrast on
   at least half of the icon.
3. Real test on a folder (`apply_folder_icon.ps1`), "Small icons" to "Extra large icons" views,
   light and dark themes.

## Sources
- [Construct your Windows app's icon](https://learn.microsoft.com/en-us/windows/apps/design/iconography/app-icon-construction) — sizes, scaling, transparent background.
- [Design guidelines for Windows app icons](https://learn.microsoft.com/en-us/windows/apps/design/iconography/app-icon-design) — metaphor, grid, colors, contrast, shadows, perspective.
- [Icons (Design basics), Win32](https://learn.microsoft.com/en-us/windows/win32/uxguide/vis-icons) — small sizes, light, shadows, overlays, .ico sizes.
- [Fluent 2 — Iconography](https://fluent2.microsoft.design/iconography) — system icons (MIT), regular/filled, modifiers at the bottom right.
- [The evolution of the ICO file format, part 4: PNG images](https://devblogs.microsoft.com/oldnewthing/20101022-00/?p=12473) — PNG entries.
