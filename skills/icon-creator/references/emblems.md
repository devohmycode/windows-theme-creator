# Emblems: format, zones, pixel drawing

The emblem is the pictogram laid on the face of the icon, whatever its shape (folder, tile, file,
drive): the lines of text of the example "Text" file. The style decides the colors; the emblem
only provides shapes.

## Emblem format
A folder `_source/emblems/<name>/` (the user's emblems) or `assets/emblems/<name>/` (emblems
shipped with the skill; `_source` comes first):

| File | Role |
|---|---|
| `emblem.json` | `name`, `description`, `license`, and `pixels`: the patterns drawn pixel by pixel for 16, 20 and 24 px |
| `master.svg` | master drawing; `viewBox` = tight box around the drawing (`--fit` computes it); groups `id="shape"` and `id="details"`; no `fill` |
| `<size>.svg` (optional) | override for one size (e.g. `32.svg`): icon coordinates (`viewBox="0 0 32 32"`), same groups, attribute `data-box` (see below) |

For each size the script takes: the pixel pattern if there is one, else the override, else the
master fitted into the emblem box (no distortion, centered): the zone below on a folder or a
drive; on a tile or a file, as wide as the zone and half the icon high. Start a new emblem with
`folder_icons.py --new-emblem <name>` (a copy of `assets/emblems/_template/`, renamed).
Full example: `assets/emblems/text/` (grid master, patterns 16-24, overrides 32-256).

- **shape** = the silhouette. **details** = what stands out from it: knocked out (the face
  shows through) in single-color styles, laid in white by `paint_color` (a gradient emblem). The `details`
  group may be empty (lines of text or a beamed note have no details, their shapes are enough).
- A stroke takes the color of its group; prefer filled shapes, which are sharper.
- `data-box="x0 y0 x1 y1"` = tight box of the drawing in icon pixels. Only the gradient of
  `paint_color` uses it; without it, the zone is used. `--override` writes it for you.

## Emblem zones (pixels)
| Size | Front panel (x, y) | Emblem zone | Note |
|---|---|---|---|
| 16 | 0-16, 5-15 | x 3-13, y 7-13 (10 × 6) | pixel pattern |
| 20 | 0-20, 6-19 | x 4-16, y 9-16 (12 × 7) | pixel pattern |
| 24 | 0-24, 7-23 | x 5-19, y 11-19 (14 × 8) | pixel pattern |
| 32 | 0-32, 9-30 | x 6-26, y 13-26 (20 × 13) | override advised for fine details |
| 40 | 0-40, 11-38 | x 7-33, y 16-33 (26 × 17) | override if strokes blur |
| 48 | 0-48, 14-45 | x 9-39, y 20-39 (30 × 19) | override if strokes blur |
| 64 | 1-63, 18-61 | x 12-52, y 26-53 (40 × 27) | override if strokes blur |
| 96 | 1-95, 27-91 | x 18-78, y 39-79 (60 × 40) | master; check vertical strokes |
| 256 | 2-254, 72-242 | x 48-208, y 104-210 (160 × 106) | master |

The folder fills the whole width and about 88 % of the height (like application icons, which
fill their cell); the emblem takes about 62 % of the folder width.

Upper bounds are exclusive (x 3-13 = columns 3 to 12). The templates
`assets/templates/zone-<size>.svg` show the folder, the zone in dashed red and the pixel grid.

On a tile, a file or a drive, the emblem is moved to the middle of the face, by whole pixels
when it is a pattern or an override (give it an even width so that it can be centered). An
emblem for a tile or a file is about half the icon high (8 px at 16 px, 24 px at 48 px); a drive
takes the folder's zone, and an emblem no wider than it clears the drive's light.

## Drawing the pixel patterns (16, 20, 24 px)
A pattern is a list of lines, one character per pixel, placed at `origin` [column, row]:
`#` = shape, `+`, `o` or any other character = detail, `.` = empty.

A page with its corner cut and two lines of text knocked out (`+`):

```json
"16": {"origin": [5, 7], "pattern": [
  "####..",
  "#####.",
  "######",
  "#++++#",
  "######",
  "#+++##",
  "######"
]}
```

1. **Draft**: `python <skill>/scripts/folder_icons.py --sketch <name> --shape <shape>` thresholds
   the master and writes the patterns: a grid master (below) at 1, 1.25 and 1.5 pixel per cell,
   so that its 16 px pattern is exact; a free master fitted into the emblem box of the shape,
   which is coarse (details lost, spindly shapes). `--threshold 0.4` keeps thin lines;
   `--force` replaces patterns that exist.
2. **Retouch by hand**, thinking about every pixel:
   - keep the silhouette recognizable: it is what reads at 16 px;
   - exaggerate the detail that defines the object (a file's folded corner, a phone's earpiece);
   - a detail is at least 1 px and stays separated from others by 1 px of shape;
   - round corners with an empty pixel (`.`); keep symmetry when the object is symmetrical;
   - **keep the pattern centered**: the zones are 10, 12 and 14 px wide (even), so give the
     drawing an even width and as many empty columns on each side; the draft is often a pixel off;
   - leave at least one free row of front panel above and below.
3. **Compare candidates** without overwriting anything: write them in a JSON file
   (`{"label": {"16": {"origin": [3, 7], "pattern": [...]}, "20": {...}}, ...}`) and run
   `folder_icons.py <Name> --try <file>.json` → `_source/<Name>/tries.png`, one row per candidate
   next to the current version, zoomed at 16, 20 and 24 px.
4. **Build and look** at the zoomed sheet (`_source/<Name>/preview.png`), fix, start again.

## Starting from a free pictogram
`python <skill>/scripts/import_glyph.py fluent "Music Note 2" --emblem note` (or `material`,
`lucide`, `phosphor`, `tabler`, `bootstrap`, `pixelart`, `simpleicons` for a brand logo,
`file <path.svg>`) writes an emblem whose
master is the pictogram, cropped to what it draws, with its license. Sets, licenses and URL
forms: `references/styles.md`, section 5. Prefer a **filled** variant: a thin stroke pictogram
vanishes at 16 px and forces a complete redraw of the patterns. Download only with the user's consent.

## Drawing the master
- Think on a 48 grid: simple silhouette, few corners, rounded corners (2 px at 48 px for an outer
  corner, 1 px for an inner corner), no extremes of thin and thick.
- Draw inside a generous viewBox, then `folder_icons.py --fit <name>` shrinks it to the drawing
  (needed for rotated or curved shapes, whose box is hard to compute by hand).
- Details and strokes scale with the rest: from 32 to 96 px a fine detail or a vertical stroke
  usually falls between two pixels and blurs. Provide overrides then (`32.svg`, `48.svg`, `96.svg`…)
  with edges on whole coordinates (or half-integer ones for an odd width).
  `folder_icons.py --override <name> <size> --shape <shape>` writes the fitted master as a
  starting point (`all` for every size from 32 to 256).
- Check the drawing in every style: `folder_icons.py <Name> --compare`.
- No two hyphens in a row inside an XML comment of `master.svg` (a quoted `--shape`, say): the
  file no longer parses.

## Masters on a grid of cells
The fastest way to sharp icons at every size: draw the master on a grid of cells, with every
straight edge on a whole cell (diagonals and curves are free), `viewBox="0 0 W H"` in cells,
12 at most. The scripts recognize such a master:
- `--sketch <name>` reads it at 1 pixel per cell for 16 px (an exact pattern), 1.25 and 1.5 for
  20 and 24 px (to retouch: one cell becomes 1 or 2 pixels);
- `--override <name> all` writes it at a whole number of pixels per cell, its box on whole
  pixels: ready to use, nothing to redraw. Pixels per cell: 2 at 32 and 40 px, 3 at 48, 4 at 64,
  6 at 96, 16 at 256; a stroke of one cell is 2 px at 32 px and 3 px at 48 px.

How many cells: 8 high for a tile or a file (an emblem half the icon high), 6 (7 at most) for a
folder or a drive (6 rows at 16 px, 18 px at 48 px). A centered line needs an even number of
pixels at each size, so it cannot be one cell wide: give that drawing its own numbers per size
(write those overrides by hand). Example: the skill's `text` emblem (8 x 7 cells).
