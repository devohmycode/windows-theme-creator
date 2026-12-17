# Cursor design

How the cursors are drawn (`roles.py`), dressed (`cursor_styles.py`) and judged. Read before
adding a look or changing a role.

## The grid

- 32 units = the 32 px cursor, the size a 100 % display shows. The art sits in the top-left of
  the canvas, as in Windows' own cursors (its arrow uses 12 × 19 px, tip at 0,0); the rest of
  the canvas stays transparent.
- Parts describe the inner shape; the style's outline grows outward by `line_w` with round
  joins. The arrow's inner tip is at 1,1, so its outlined tip lands on 0,0.
- Straight edges lie on whole units, 1-unit strokes on half units (crosshair, I-beam, finger
  lines): the 32 px image stays crisp. Diagonals are anti-aliased, as Windows' are.
- Outlines are drawn for all parts before any fill: overlapping parts (the fingers and palm of
  the hand) merge into one silhouette, and a gap smaller than two outlines closes (the head and
  shoulders of the person badge).
- Larger sizes are the same drawing scaled (48 px is 1.5 ×): outlines grow with them.

## Roles

| Role | Settings name | File | Hotspot (units) | Art (units) | Drawing |
|---|---|---|---|---|---|
| Arrow | Normal select | arrow.cur | 0, 0 | 13 × 20 | 45° arrow, tail at the lower right |
| Help | Help select | help.cur | 0, 0 | 24 × 24 | arrow and a "?" in the accent |
| AppStarting | Working in background | appstarting.ani | 0, 0 | 25 × 29 | arrow and a small spinner (an hourglass in `retro`) |
| Wait | Busy | wait.ani | 16, 16 | 20 × 20 | ring with a 120° accent arc (an hourglass in `retro`) |
| Crosshair | Precision select | crosshair.cur | 15.5, 15.5 | 23 × 23 | four 1-px lines, a 3 px gap around the hotspot |
| IBeam | Text select | ibeam.cur | 4.5, 12 | 9 × 22 | 1-px stem and serifs |
| NWPen | Handwriting | nwpen.cur | 0, 0 | 19 × 19 | pen, nib at the top left, accent cap |
| No | Unavailable | no.cur | 8.5, 8.5 | 17 × 17 | ring and slash |
| SizeNS | Vertical resize | sizens.cur | 4.5, 11.5 | 9 × 23 | double arrow |
| SizeWE | Horizontal resize | sizewe.cur | 11.5, 4.5 | 23 × 9 | double arrow |
| SizeNWSE | Diagonal resize 1 | sizenwse.cur | 8.5, 8.5 | 17 × 17 | double arrow ↖↘ |
| SizeNESW | Diagonal resize 2 | sizenesw.cur | 8.5, 8.5 | 17 × 17 | double arrow ↗↙ |
| SizeAll | Move | sizeall.cur | 11.5, 11.5 | 23 × 23 | four-headed cross |
| UpArrow | Alternate select | uparrow.cur | 4.5, 0 | 9 × 21 | upward arrow |
| Hand | Link select | hand.cur | 6, 0 | 19 × 24 | pointing hand, three finger lines |
| Pin | Location select | pin.cur | 6, 0 | 29 × 30 | hand and a map pin in the accent |
| Person | Person select | person.cur | 6, 0 | 30 × 30 | hand and a person in the accent |

The pixel of a hotspot at size n is `floor(x * n / 32)`; `build` warns when the hotspot pixel of
a pointing role is transparent. The busy ring and the crosshair keep a transparent center, as
Windows' do. The table is the classic form; the other forms keep the roles and the tips but
move some centers by half a unit (see below).

## Forms

A form is a family of silhouettes (`FORMS` in `roles.py`); a look dresses any form. All three
use original drawings.

| Role | `classic` | `rounded` | `modern` |
|---|---|---|---|
| Arrow, Help, AppStarting | arrow with a 2.5-unit tail | tail 3.4 units, round end; corners rounded 2 units | full tailless dart (11.4 × 15 inside the outline), softened tip, hotspot 1,1 |
| Spinner (AppStarting, Wait) | ring, 120° accent arc | thicker ring (3.9 units) | trackless arc that grows and shrinks |
| Crosshair | four 1-px lines, square ends | round ends | reticle: ring, four ticks, center dot |
| IBeam | straight serifs | round ends | curved serifs |
| No | ring and slash (2.4) | thicker (3.0) | filled disc with a slash in the outline color |
| SizeNS / SizeWE | double arrow, shaft 2, center 4.5,11.5 / 11.5,4.5 | shaft 3, heads 8 wide, center 5,11.5 / 11.5,5 | two heads apart and a center dot, center 5.5,11.5 / 11.5,5.5 |
| Diagonals, SizeAll | double and four-headed arrows | thicker | split heads around a dot (diagonals centered 9,9) |
| UpArrow | shaft 2, hotspot 4.5,0 | shaft 3, hotspot 5,0 | thin shaft, rounded head, hotspot 5.5,0.5 |
| Hand, Pin, Person | hand with finger lines; pin and person badges | same | smooth hand (index and one fist), hotspot 6.2,0.5; accent disc badge with the glyph in the body color |

The modern form also adds a soft shadow down and to the right (`MODERN_SHADOW`) when the look
has none, except in pixel art. `MODERN_LINE` defaults to 1. Inspect at native size as well as at higher zoom. Windows can add a second shadow if pointer shadows are enabled.

Corner rounding: `rounded_path` cuts each corner by up to `ROUND` (2 units; 1 hardly shows at
32 px) and joins with a quadratic curve; a point `(x, y, r)` sets its own radius, 0 for a sharp
tip (the arrow's hotspot). Compare forms with `cursors.py forms --style …`.

## Looks

Use `python cursors.py styles --json` to distinguish presets from active collections.
For collections, [material analysis](materials.md) samples up to 16 files, separates
accent, base and outline, and reuses the body mask as a surface boundary. Narrow
stems use simplified shading. `--method palette` keeps the original single accent.
`--theme` uses the requested variant's canvas and text for the pointer and outline
and its accent for highlights. A contrast ratio below 7 between fill and outline
triggers a neutral fallback for this theme mode.

Fields of `Look`: `body` (color,
or a vertical `"v"` or diagonal `"d"` gradient over the role's art box), `line` and `line_w` (the
outline), `halo` and `halo_w` (an outer edge around the whole cursor), `accent` and
`accent_line` (badges, "?", spinner arc, sand), `detail`, `glow`, `shadow`, `gloss`, `pixel`,
`variant`, `tone` (light, dark or accent: names and accent use) and `spinner` (the ring's color).

Painting order: shadow, glow, halo, outline, body, gloss, accent marks (spinner arc, sand),
progress ring (rim, then color), accent parts with their outline, details.

**The rule**: a fill and an outline of opposite lightness, so one of them stands out on any
background. A light rim (glass, clear, sticker, vivid) needs a dark halo of 1 unit; a dark
outline on a dark body (neon) needs a light or glowing one.

Run `board` to measure the share of the 32 px arrow reaching 3:1 contrast
against white, beige and charcoal. Check thin edges, spinners and badges visually.
A low score is a review signal. Outline and alpha coverage also affect visibility.

## Pixel art (`retro`)

Drawn at 4 times the size with `shape-rendering="crispEdges"`, sampled back (nearest pixel),
alpha set to 0 or 255, colors snapped to the look's palette (a grey edge pixel goes to the nearest
grey, not to the navy accent). 32 and 48 px are drawn; 64, 96 and 128 px enlarge the 32 px
image by 2, 3 and 4. The busy cursors become an hourglass whose sand runs over the loop.

## Animation

36 frames of 2 jiffies, 30 images a second and 1.2 s per loop (Windows' own: 18 frames of 3,
which looks jerky next to Windows 11-style packs), each frame 32 to 96 px (see formats.md for why
not 128). AppStarting keeps the arrow still and its hotspot on the tip; Wait has its hotspot in
the center.

- Classic and rounded: a ring track in the body color and a 120° accent arc turning 10° per
  frame, one full turn per loop.
- Modern: Windows 11's indeterminate progress ring, no track. `ring_arc(t)`: during the first
  half of the loop the head runs ahead while the tail creeps (the arc grows from 20° to 260°),
  then the tail catches up; head and tail both turn 360° per loop, so the last frame flows into
  the first. The arc takes the pure accent (`Look.spinner`, set by `looks()`) with a thin rim one
  shade darker (lighter for a dark color), plus the form's soft shadow.

## Color variants and names

Run `styles` for current accent names. Presets accept a named accent or
`name=#RRGGBB`. The main accent defaults to sky and uses the bare form folder.
Preset scheme names include the style, form and tone or color. Profile names
include the source and mode so sampled sets stay separate from presets.

## Changing things

- **A new look**: add it to `looks()` (with a short `note`), build it, read its sheet (both
  backgrounds, every size, hotspots in red) and the board, check the contrast, run `verify`.
  A look named after an icon style is built for that style's folder.
- **A role**: edit its drawing in `roles.py` (in `_classic` for classic and rounded, in
  `_modern`), keep its hotspot point, rebuild every look (the drawing is shared), read the sheets
  of a dark, a light and the pixel-art look.
- **A form**: add it to `FORMS` with a note and a drawing function for its roles, then run
  `forms` to compare it with the others before building it for every look.
- **The accent**: `build --accent "#RRGGBB"`; badges and spinners follow, each look derives its
  own tones from it in OKLCH.
