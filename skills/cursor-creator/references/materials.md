# Reusable cursor materials

## Choices

Use the user's language and offer clickable options when the host supports them.
Ask one decision at a time in Guided mode. Preserve all explicit choices.

1. For a collection, offer **Essential** (palette only), **Stylized** (procedural)
   or **Faithful** (local hybrid by default). For Essential, stop the material
   questions and use `--method palette`.
2. When the method is open for Faithful, offer **Automatic**, **Extracted samples**,
   **Local hybrid**, **Existing texture** and **Generated atlas** if an image route
   is available. If an explicit method conflicts with an inferred default, keep the
   explicit choice. Show the resolved source before building.
3. For material rendering offer **Subtle**, **Balanced** and **Rich**. These map to
   `--detail subtle|balanced|rich`. Density, grain and internal seams respond to
   detail. Thin stems stay continuous. Offer a dark or light body when relevant.
4. For recurring decorations use the [pattern choices](patterns.md#choices).
   Motif emphasis controls repetitions independently of surface detail.
5. For Comparative, hold the form fixed when comparing methods. Compare a source
   against its palette version, or balanced against rich. Use the same lighting
   across related options and present all alternatives together with `preview --folders`.

## Local workflow

Use the installed scripts directory in place of S. Paths are relative to the project.
The analysis summary includes a digest, counts and palette. The output JSON includes
the actual 32 x 32 luminance samples. Treat it as derived artwork when sharing.

```text
python S/cursors.py analyze --icons Icons/vitrail3d --output Study/material.json
python S/cursors.py plan --material Study/material.json --form modern --root Study --json
python S/cursors.py build --material Study/material.json --form modern --root Study
python S/cursors.py verify --material Study/material.json --form modern --root Study
python S/cursors.py build --icons Icons/vitrail3d --method palette --root Study
python S/cursors.py preview --folders Study/vitrail3d/cursors/modern-sampled-dark Study/vitrail3d/cursors/modern-hybrid-dark --output Study/compare.html
```

The example assumes automatic analysis found usable tiles. Read the actual folders
from the plan. Use `check` where native Windows decoding is unavailable. Each
material build saves its own `material.json`. Use that copy with the same root and
form for repeatable checks after the original collection has changed. Distinct
edits to a profile with the same name, method, tone and detail can select the same
destination. Choose another root for variants that would collide.

| Method | Input and behavior |
| --- | --- |
| `auto` | Read up to 16 evenly spaced icons. Use hybrid when there are clean samples, procedural otherwise. An explicit texture selects texture mode. |
| `palette` | Legacy accent and neutral body. No material profile. |
| `procedural` | Use measured colors and reusable surface effects without embedded artwork. |
| `extract` | Tint sampled light and shade with the palette, leaving cell borders and bevel lighting off. Requires usable patches. |
| `hybrid` | Combine extracted tiles, geometry-aware pattern and lighting. Requires clean samples or an explicit texture. |
| `texture` | Use an external swatch or atlas in place of icon-derived tiles, with procedural shading. |

## Editing the profile

Use the [schema](../assets/material.schema.json). The script checks required fields,
ranges, safe names, colors and the decoded size of each tile. Edit a copy before
building. Keep `name` a lower-case ASCII slug. Use numeric controls from 0 to 1.

- **Palette** separates primary and secondary surface colors from the highlight
  and outline. The analyzer counts saturated hues with extra weight near the
  perimeter. It estimates internal seams from narrow dark valleys. These are
  heuristics. Compare them with several PNGs at high resolution.
- **Structure** supports `smooth`, `grain`, `cells`, `weave` and `stripes`. Automatic
  analysis selects among the first three. For woven or striped art, select the
  appropriate pattern after visual review. Use density for spacing, irregularity
  for cell placement and seamWidth for the internal edge.
- **Motifs** provide optional geometry above the surface. Explicit geometry replaces
  the cell subdivision to keep small shapes clear. Omit the motif fields to replay
  an earlier material exactly. See the [motif language](patterns.md#geometry).
- **Surface** controls roughness, gloss, metallic highlights, simulated transmission
  and textureStrength. The result is a shaded 2D image. It cannot refract a live
  desktop through the pointer. Extracted tiles contain brightness variations only.
- **Geometry and lighting** control bevel, depth, reflection, shadow and light direction.
  Use `top-left`, `top-right`, `bottom-left` or `bottom-right`. Preserve the original
  outlines, masks, animation timing and hotspot coordinates.
- **Resolution** uses simpler material geometry at 32 px, a middle tier at 48 and
  64 px and the richest tier at 96 and 128 px. Keep moving highlights legible
  and reuse the stationary body across animation frames.

For a theme-designer profile, `--theme` retains its existing color workflow.
To combine it with an icon surface, first analyze the icons and use the theme's
component guidance to edit the material palette and lighting. Pass that file via
`--material`. The two JSON formats serve different purposes.

## Optional AI atlas

Only for a requested AI route, discover the actual image tools, provider, model,
square output sizes and billing. Offer available choices with their costs. Use
`python S/cursors.py analyze --icons DIR --prompt` for a text-only starting prompt.
Add a short visual description of the material when useful. Request a single
opaque, square 2 x 2 surface study. Avoid logos, cursors, lettering and borders.
Do not transmit icons, profiles or local paths without explicit permission.
Obtain approval before a paid or unknown-cost job, including the amount or
uncertainty, provider, model, number of images and resolution. A failed
generation never authorizes a second paid attempt.

Use a confirmed native image tool or connector. If the optional icon-wallpaper
API client is installed, its offline session route is also supported. Use W for
its scripts directory. Follow its current API and budget references. Check
`python W/api.py list` for a supported square route. Write one local route JSON with
only api, provider, model, resolution, unit, price and, for ratio-based models,
ratio set to 1:1. Keep keys out of the route, brief and generated profile.

```text
python S/cursors.py analyze --icons DIR --route Study/route.json --brief Study/atlas.json
python W/session.py init Study/AtlasRun Study/atlas.json
python W/api.py preview Study/AtlasRun 01
```

These steps are offline. Confirm the request and its scope through the provider
workflow before any submission. Fetch an existing job instead of resubmitting it.
After retrieving the result, inspect all four panels. Import the original opaque
square sheet with `--icons DIR --texture Study/atlas.png --atlas`. Omit `--atlas`
for a single swatch. A tile must be at least 32 px on each side. The importer
normalizes luminance and uses the icon palette for color. The renderer never
needs a network connection or API credentials.
