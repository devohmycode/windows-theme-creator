# Icon workflow reference

Use `$S` for the skill scripts directory.

## What lives where

```
<icons root>/                        ← the icons folder: run the commands from here
├── <style>/<Name>.ico               ← finished icons, one folder per style of the series
│                                        (<Name>.ico at the root for a series without style folders)
├── <style>/PNG/<Name>.png           ← optional gallery (--png, or ico_tool.py png)
├── _source/
│   ├── series.json                  ← the series: styles, sizes; emblem, color and shape of each icon
│   ├── assignments.json             ← icons applied by apply_icons.ps1, with the values to restore
│   ├── environment.json             ← written by environment.py: theme, accent, wallpaper colors
│   ├── emblems/<name>/              ← emblems drawn for this series
│   ├── third-party/<source>/        ← logos and themes downloaded with consent (sources.json, LICENSE)
│   ├── prototypes/                  ← sheets and pages shown for validation before building
│   ├── blender/materials/           ← Material Lab reliefs and original compact and full renders
│   └── <Name>/                      ← preview.png, styles.png, svg/<Name>-<size>.svg
```


User data survives skill updates in `%APPDATA%/icon-creator/` (settings, added logo connectors,
`lessons.md`); listings cache in `%LOCALAPPDATA%/icon-creator/cache/`.

## The example: a text file

The skill ships a starter pack of finished grid emblems in `assets/emblems/` (`text`, `code`,
`music`, `video`, `image`, `archive`, `gear`, `game`, `cloud`, `lock`, `book`), with `text` as the
documented example for a file icon:

```
python $S/folder_icons.py Text --emblem text --color "#3E63DD" --shape file
```

It shows the whole method: a master on a grid of cells (`master.svg`, 8 × 7 cells), an exact
16 px pattern drafted by `--sketch`, 20 and 24 px patterns retouched by hand (one line more
each), overrides from 32 to 256 px written by `--override text all`.
Open the emblem files before making a new emblem.

`series.json`:
```json
{"style": "obsidian", "styles": ["obsidian", "flat", "lowpoly"],
 "sizes": [16, 20, 24, 32, 40, 48, 64, 96, 256],
 "icons": {"Text": {"emblem": "text", "color": "#3E63DD", "shape": "file"},
           "Notes": {"emblem": "text", "color": "#30A46C"}}}
```
`shape` is what carries the emblem: `folder` when absent (an icon for a folder), `tile` (an
application, a shortcut, a system object such as the recycle bin), `file` (a file type), `drive`
(a drive). Most styles draw a tile for a folder. The folder styles `dunes` and `bokeh` draw a folder. Tahoe and Sequoia have their own folder illustrations.
Eclat and Material Lab use the selected model for every shape.

`styles` (optional) produces the series in several styles, one folder each (`obsidian/Text.ico`,
`flat/Text.ico`…): every build fills every folder. `style` is the main one: its previews and
SVGs go to `_source/<Name>/`; the other styles get no sheet (look at them with `ico_tool.py
review` or `board`). Without `styles`, the icons sit at the root in the `style`.

## Commands

Use `python $S/folder_icons.py --effects --json` to list the supported effects.

From the icons folder (or with `--root`; see Roots and scopes):

| Goal | Command |
|---|---|
| Check the setup, fix what is missing | `powershell -NoProfile -ExecutionPolicy Bypass -File $S/doctor.ps1 -Feature all` (`-Install python,pillow` only after the user agreed) |
| Read the Windows theme, accent and wallpapers | `python $S/environment.py` (run again when they change) |
| Build the whole series | `python $S/folder_icons.py` (in every style folder; ~3 s per icon and style) |
| Build one icon | `python $S/folder_icons.py Text` |
| Preview modeled objects and cache both resolutions | `python $S/folder_icons.py Text --prototype calibre apex --no-open` |
| Also write a PNG of each icon, for a gallery (off by default) | `python $S/folder_icons.py [names] --png` → `<style>/PNG/<Name>.png` at 512 px (`--png 1024`: another size; the largest drawing is rendered again, the SVG scales without loss; pictures imported from a theme and Blender renders are enlarged past their own size) |
| PNG of icons already built, without rebuilding | `python $S/ico_tool.py png A.ico B.ico …` → their 256 px image in `PNG/` next to each .ico (`--out <dir>` elsewhere) |
| First build of a new icon (adds it to the series; the emblem must exist) | `python $S/folder_icons.py Text --emblem text --color "#3E63DD" --shape file` (no `--shape`: an icon for a folder, drawn as a tile) |
| Show a prototype before building or applying | `python $S/folder_icons.py Text --prototype` (one style: a PNG sheet; several icons or styles: an HTML page; `--no-open` writes without opening) |
| Compare the styles for an icon | `python $S/folder_icons.py Text --compare` → `_source/Text/styles.png` |
| Switch the whole series to a style (no style folders) | `python $S/folder_icons.py --style flat` |
| Produce the series in several styles, one folder each | `python $S/folder_icons.py --style-folders all` (or `obsidian,flat,lowpoly`; records the list, builds nothing), then `folder_icons.py`; `--style flat` builds only that folder |
| Find a brand or application logo on the web | `python $S/logo_fetch.py search firefox` → refs; `… get simpleicons:firefoxbrowser --name Firefox --art captivaink` prints the plan and exits 3; rerun with `--yes` once the user agreed |
| Take some icons of a style from a free icon theme (downloaded with the user's consent) | `imports.<style>` in series.json: `theme` (its folder of `NxN/` pictures), `license`, `source`, `icons` (Name → picture path without .png); `python $S/theme_import.py check captiva` lists them; `folder_icons.py` then converts those pictures instead of drawing; `art` and `art_sources` put downloaded illustrations on a style's tile |
| Recover the common tile of such a theme, to draw the other icons on it | `python $S/theme_tile.py build captiva` (median of the theme's pictures, per size); `theme_tile.py sheet captiva` shows it in a few colors |
| Render 3D emblems in Blender | `python $S/emblem_3d.py render captiva3d` (or `coin3d`). Use `--only Name,Name` to limit the render or `--force` to refresh it, then build the style. Stroke emblems use the flat drawing. |
| Turn colored SVG logos into one-color pictograms (see "Monochrome pictograms from colored logos") | `python $S/mono_logo.py --batch <folder> _source/logos-mono --check` |
| Draw files or drives of a style as the emblem alone, without the shape behind it (folders always are) | `imports.<style>.bare` in series.json: the shapes drawn alone; then rebuild only those icons: `folder_icons.py Games Music … --style <style>` |
| Keep the `accent` style in the Windows accent color (an .ico never recolors itself) | `python $S/accent_sync.py` rebuilds `accent/` when the accent changed (`--force`, `--status`); `--watch` rebuilds a few seconds after each change; `--install` starts the watcher at logon (Startup shortcut, no window), `--uninstall` removes it. record in `_source/accent_state.json` |
| List the styles (or icons in `series.json`) | `python $S/folder_icons.py --styles [--json]` · `python $S/folder_icons.py --list [--json]` |
| Start a new emblem from the template | `python $S/folder_icons.py --new-emblem note` → `_source/emblems/note/` |
| Import a pictogram as an emblem | `python $S/import_glyph.py fluent "Music Note 2" --emblem note` (user's consent: it downloads; for brand logos prefer `logo_fetch.py`) |
| Shrink `master.svg`'s viewBox to its drawing | `python $S/folder_icons.py --fit note` |
| Draft the 16/20/24 px patterns | `python $S/folder_icons.py --sketch note --shape file` (`--threshold 0.4` keeps thin lines; `--force` replaces) |
| Write the overrides from 32 to 256 px (or one size) | `python $S/folder_icons.py --override note all --shape file` (`32` for one size; `--force` replaces) |
| Compare candidate patterns (nothing overwritten) | `python $S/folder_icons.py Text --try tries.json` → `_source/Text/tries.png` |
| Hand-drawn icon (one SVG per size) | `python $S/ico_tool.py build <svg_dir> --name App --sizes app` |
| Verify in Windows + contrast | `python $S/ico_tool.py verify Text.ico [--json]` (several files: one line each; exit code 1 on failure) |
| Judge a pictogram or an icon | `python $S/ico_tool.py lint Logo.svg App.ico …` (exit code 1 when a file fails) |
| Compare a redrawn logo with its original | `python $S/ico_tool.py overlay original.svg drawn.svg --out overlay.png` |
| Look at a batch, small sizes zoomed | `python $S/ico_tool.py review A.ico B.ico … --out review.png` |
| Show a batch on the user's backgrounds | `python $S/ico_tool.py board A.ico B.ico … --out board.png` (the backgrounds environment.py measured; `--bg "#RRGGBB,#RRGGBB"` overrides) |
| Sheet, content of an .ico | `python $S/ico_tool.py sheet X.ico` · `python $S/ico_tool.py inspect X.ico` |
| Apply to a folder / remove | `pwsh -NoProfile -File $S/apply_folder_icon.ps1 -Folder "D:/Projects" -Icon "<full path>/Projects.ico"` · `… -Remove` |
| Apply to a folder, program (its shortcuts), file type, drive or system object; recorded, reversible | `pwsh -NoProfile -File $S/apply_icons.ps1 apply -Kind filetype -Target .pdf -Icon FilePdf` (`-WhatIf` first) · `… remove -Kind filetype -Target .pdf` · `… remove -All` |
| Candidate targets with a suggested icon · what is applied · apply again after app updates or moved icons | `… apply_icons.ps1 targets -Kind program` (`folder`, `filetype`, `drive`, `system`) · `… status` · `… reapply` (`-Style flat`: icons of that style folder; `-Batch items.json`: several targets in one run; `-Json`: output for a front end) |

## Finding logos on the web (logo_fetch.py)

Brand and application logos come from `logo_fetch.py`, which downloads only the needed files
(no clone) from declarative connectors: simpleicons (one-color, CC0), gilbarbara (colored,
CC0), selfhst (CC-BY-4.0, credit selfh.st/icons), dashboard-icons (Apache-2.0), iconify (200+
sets, license per set) and website (the site's own icon, this PC only). `python
$S/logo_fetch.py search firefox` (or a domain, `mozilla.org`) prints refs as
`<connector>:<id>` with title, license and color; `logo-sources.md` has the
details. Then `python $S/logo_fetch.py get <ref> --name Firefox --art captivaink`
prints the plan (every file, URL, license, pinned version) and exits with code 3 without
downloading: show that plan to the user, ask once for the whole batch, then rerun the same
command with `--yes`. Files land in `_source/third-party/<connector>/` with a `sources.json`
(url, license, version or commit, date, sha256) and a LICENSE.txt; `--art` maps the icon in
`imports.<style>.art` of series.json, `--emblem` turns an SVG into an emblem. For several
logos, one plan and one consent: `get --batch plan.json`. When a logo exists only in a free
set no connector covers, add it once with `logo_fetch.py add-connector` (user connectors live
in `%APPDATA%/icon-creator/connectors` and survive skill updates) instead of downloading by
hand.

## Drawing rules that matter most

- **Every size has its own drawing.** Microsoft says it: scaling the 256 px image down does not
  work. The smaller the icon, the more the defining detail is enlarged and the rest removed.
- **Fill the canvas.** Application icons fill their cell; next to them on the desktop, a folder
  drawn with the margins of the Windows folder icon (54 % of the cell) looked small and pale,
  so draw folder silhouettes as wide as the tiles. The standard tile spans
  95 % of the cell, as application icons do (`engine.tile_margin`: 1 px of margin from 16 to
  48 px, 2 px at 64 and 96, 6 px at 256).
- **Judge it where it lives.** Look at the 48 px image on the user's real backgrounds: desktop
  wallpaper and File Explorer theme (light or dark), which `environment.py` measures. A color
  that holds on white can vanish on a colored wallpaper or a dark theme.
- **Pixel grid.** Edges on whole pixels, details at least 1 px wide and 1 px apart. A line that
  straddles two pixels becomes a blurry grey band.
- **No text, one metaphor.** The name is already displayed below; a letter only as a brand's
  logo (an Office application).
- **Contrast.** Three value ranges (dark, medium, light); check on light and dark backgrounds.
- **Light from the top left, subtle gradients** (one or two steps); no drop shadow at 24 px and
  below, no perspective at 16 px.
- **Bottom-left corner**: the shortcut arrow goes there; put nothing essential in it.
- **Transparent background**, and colors that hold on light as on dark.
Details and sources: `best-practices.md`.

## Hand-drawn icons

For an icon that is neither a folder, a tile, a file nor a drive, write one SVG per key size in
a folder (`App-16.svg`, `App-24.svg`, `App-32.svg`, `App-48.svg`, `App-256.svg` at least; 16
and 24 fitted to the pixel grid), then `ico_tool.py build <folder> --name App --sizes app`.
Sizes without a source are rendered from the source just above, as Windows does. 48 px grid,
2 px corners at 48 px, transparent background.

## Monochrome pictograms from colored logos

When the user gives colored logos (SVG, PNG or ICO files, such as application logos) and asks
for one-color versions, as Simple Icons draws brands:

1. Convert them: `python $S/mono_logo.py --batch <folder> _source/logos-mono --check` (one
   file: `mono_logo.py <in.svg> <out.svg>`). Every filled shape becomes ink, except light ones
   (a white letter: cut, the tile shows through) and translucent ones (a drop shadow: left
   out). Each ink shape is ringed by a thin cut that parts it from the layers under it, so
   that a plate stands apart from the pages behind it instead of melting into one blot. For a
   PNG or ICO logo, `mono_logo.py` first vectorizes it with vtracer (doctor.ps1 `-Install
   vtracer` when it is missing): the largest image of the file, enlarged to 512 px, cut into
   flat color areas. Prefer the SVG when there is one: a 512 px PNG traces almost as cleanly,
   a 128 px ICO only roughly.
2. Look at them before anything else, next to the originals, then on an icon at 48 px (the
   desktop size): the gap (`--gap`, in % of the logo, 3 by default) must still show there;
   raise it if the layers merge. `--light` (0.80) is the luminance above which a shape is cut:
   lower it if a pale detail turns to ink. The lint verdicts (`--check`) catch what the eye
   misses: see "Judging pictograms".
3. Use them in the monochrome styles: map each icon to `mono:<file name without .svg>` in
   `imports.<style>.art` of series.json (the `mono` entry of `art_sources` points to
   `_source/logos-mono`), then rebuild only those icons and check them with `ico_tool.py
   verify`. Application logos downloaded with `logo_fetch.py` (or taken from Windows into
   `_source/third-party/windows/`) go the same way into `_source/logos-mono/apps/<Name>.svg`
   (`monoapp:<Name>`, origin of each in its `sources.json`), and their colored original into
   the color style's `imports.<style>.art` under the kind of their folder (`simpleicons:`,
   `selfhst:`, `windows:`…). Keep a one-color version only if it reads at 48 px: a logo traced
   from a shaded picture turns into speckles, and the icon keeps its emblem. When a conversion
   comes out ragged or its gaps vanish at 48 px but the logo matters, draw it instead after
   the original, following `redraw.md`, and record `made` in `sources.json`.
4. Logos are their owners' trademarks: leave the original files untouched, say where the
   converted ones lie, and credit each source in the style's `NOTICE.txt`.

## Judging pictograms: the lint and the overlay

Gate a converted or redrawn logo with the lint instead of the eye: `python $S/ico_tool.py lint
Logo.svg` (or `mono_logo.py --check` while converting, `--check-only` on existing files)
renders it at 256, 48 and 16 px and measures what the eye misses — specks that detach at
48 px, outline that vanishes between 256 and 48 px ("ragged"), cuts under 0.9 px at 48 px that
close, holes that fill, blur, isolated pixels. A pass means the pictogram ships; a fail (or a
warn on a logo that matters) means redraw it by hand, following `redraw.md`: study
the original at 256 and 48 px, write a clean SVG (viewBox 256, black on transparent, the few
shapes that make the logo, cuts at least 14 units wide), then loop `ico_tool.py overlay
<original> <drawing> --out overlay.png` (aim for ink IoU ≥ 0.60, outline IoU ≥ 0.70, aspect
ratio 0.9–1.1) and `ico_tool.py lint` until both are green, and record `made` in
`sources.json`. The same lint works on finished icons (`ico_tool.py lint *.ico`; `--bg
"#FFFFFF,#191919"` adds the 3:1 contrast rule; exit code 1 when any file fails), and `overlay`
reads the original as SVG, PNG or ICO.

## Known pitfalls

- **Gradients in a transformed group**: `gradientUnits="userSpaceOnUse"` is read in the
  coordinate system of the painted element, so *after* its `transform`. The scripts compute
  gradients in the right system; watch it in a hand-written SVG.
- **XML comments**: two hyphens in a row are forbidden inside a comment; a `master.svg` whose
  comment quotes a command line (`--shape`) no longer parses.
- **Rendering**: headless Edge or Chrome (2D-packed sheets, 4x supersampling up to 64 px and 2x
  above, temporary profile, transparent background, forced sRGB), or optional `resvg-py`
  (`doctor.ps1 -Install resvg`, used only with `--renderer resvg` or `ICON_CREATOR_RENDERER=resvg`:
  it renders generated textures and some files' folded corners differently, and was slower than a
  warm browser). Edge's launcher can return at once (exit code 0) and write the
  screenshot a few seconds later from a background process: the engine waits for the file
  (`_wait_for_image`), up to 60 s.
- **Icon cache**: after applying, F5 or `ie4uinit.exe -show`; see
  `windows-folders.md`.
- **desktop.ini ignored** since June 2026 when it comes from the Internet or an untrusted
  network path (a marked icon or desktop.ini stops `apply_folder_icon.ps1`; `-Unblock` once the
  user trusts the file); and the navigation pane ignores it for special folders (Pictures, Music…).
- **Replacing an .ico** already applied (full path) updates its targets after a refresh:
  intended, but tell the user. File Explorer keeps the .ico files it displays mapped in
  memory: they cannot be overwritten, only renamed, so the scripts move the old file aside
  (`<Name>.ico.old…`, deleted as soon as Explorer releases it or at the next build).
- **Copying a reference icon**: when the user points to an existing icon or SVG as a model,
  measure it instead of eyeballing it. For a whole style, `theme_from_source.py clone` does it
  all: it extracts every size the program holds (the 48 and 32 px images are often drawn apart
  and differ from the 256 px one: no rim, another emblem), measures each, renders the model's
  own icon in the theme and corrects it until the thresholds are met, and writes the proof
  `clone.png`. Show that proof before building the series; never show a reproduced style the
  comparison has not passed without saying which indicators fail. Reproducing two styles by eye
  once took six rounds of the user's corrections (corners, black level, rim, emblem size, orbit),
  each of which the comparison now measures.
