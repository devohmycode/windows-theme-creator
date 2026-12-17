---
name: cursor-creator
description: Design, generate, compare and verify Windows mouse pointer schemes (.cur, .ani, install.inf). Use for custom cursors, animated busy rings, hotspot checks, or pointers matching the colors, geometric motifs, textures and relief of local icons, material.json or a theme-designer theme.json. Apply or restore a scheme only on explicit request.
---

# Cursor Creator

Use the bundled scripts relative to this SKILL.md. Keep generated files under the user's
chosen output root, outside the installed skill. No sibling skill or online service is required.
Use Python 3.10+ and Pillow. Rendering uses Edge or Chrome by default. To choose another
Chromium executable set `ICON_CREATOR_BROWSER`. To use an already installed resvg-py
set `ICON_CREATOR_RENDERER=resvg`. Native verification and pointer settings require Windows.

## Choose a direction

For inspection, repair or an explicit selection go straight to the relevant operation.
For a new design, reuse choices already supplied. Ask in the user's language using
clickable multiple choice when available. Skip questions whose answers are known.
When the mode is open, offer:

- **Express** — one set. Use the supplied source and its preferred variant, modern
  silhouettes and a contrasting edge. For icons use automatic local material analysis,
  balanced detail and no external generation. Detect shared geometry and visually review
  its placement. For moving ornaments inspect the local graph evidence below.
  State the resolved method, palette, motif and output.
- **Guided** — ask only about missing choices. Offer an existing profile, a collection
  or a preset, then classic, rounded or modern. With a profile offer light or dark,
  and optionally invert the pointer body. With presets offer named or custom accents.
  For icons ask about fidelity, method and detail using the [material choices](references/materials.md#choices).
  When shared geometry is visible, offer [motif choices](references/patterns.md#choices).
  Skip irrelevant questions.
- **Comparative** — offer two or three named options that isolate one difference
  (motifs, palette vs hybrid, detail, shape or body). Build only the chosen alternatives and put
  them in a single gallery. Let the user select a favorite without applying it.

For materials, read [surface controls and examples](references/materials.md).
For patterned artwork, read [motif detection, authoring and review](references/patterns.md).
Inspect four to eight representative icons when available and compare the edges,
symmetry, spacing and direction of repeated decorations. Review
several different icons before interpreting the automatic profile. Preserve shared
features across the set. Adjust the editable profile if the sample misrepresents the art.
Keep the same drawing and hotspot for every method. Never branch on a collection name.

Run `patterns --icons DIR` before interpreting a new collection. Inspect
`evidence.lattice` for repeated cells, axis spacing and active and inactive tones.
Check the estimated row and column counts against the source. When a point lattice
does not qualify, aligned detection handles fans and ruled grids. The graph detector compares moving
strokes, attached rings or discs, and repeating marks across up to 16 icons.
Read `evidence.graph.candidates` when present. High confidence permits automatic
composition. Inspect medium candidates against multiple originals before manually
adding geometry. Leave low confidence candidates out. Without vision, keep the
automatic result and disclose this limitation. If the user is testing automation,
preserve the unedited output and distinguish any hand-authored variant.

If no source is given, use `styles --root ROOT --json`. Offer active root collections,
excluding archived or hidden folders. The separate preset list includes legacy looks.
Never infer the list of collections from the preset names. Avoid bulk builds by default.

## Make the selection explicit

In the examples, run from the project directory and substitute the absolute installed
path for `scripts/cursors.py`. Use the same selection and root throughout.

```text
python scripts/cursors.py styles --root Icons --json
python scripts/cursors.py plan --root Study --theme Study/Harbor/theme.json --form modern,rounded --json
python scripts/cursors.py build --root Study --theme Study/Harbor/theme.json --form modern,rounded
python scripts/cursors.py preview --root Study --theme Study/Harbor/theme.json --form modern,rounded --output Study/compare.html
python scripts/cursors.py verify --root Study --theme Study/Harbor/theme.json --form modern,rounded
```

Choose one source.

- `--theme FILE` reads a theme-designer profile. Review `components.cursors` as art
  direction. The script uses structured colors from the preferred variant or
  `--mode light|dark`. It does not interpret prose. Use `--body light|dark` to
  override the default fill. Check the proposed name, fill and edge in the plan.
- `--icons Icons/vitrail3d` samples PNGs or ICOs. The default uses extracted
  luminance tiles and procedural shading, with a procedural fallback for flat art.
  Use `patterns --icons DIR` for aligned and irregular geometry. Pattern detection is automatic
  for icon materials. Use `--motifs none` for plain surfaces, `--motifs extract` for
  recurring contours or `--motifs FILE` for an editable composition.
  `--method palette` reproduces the older color-only selection and its folder names.
- `--material FILE` reuses a saved surface without the original images. To prepare
  one, run `python scripts/cursors.py analyze --icons Icons/vitrail3d --output Study/material.json`.
  Inspect the palette, pattern, detail and sample count. On request, import a local texture
  with `--icons DIR --texture FILE`, or follow the [optional AI workflow](references/materials.md#optional-ai-atlas).
- `--style obsidian --form modern --variant sky` selects a built-in look.
  Presets accept comma-separated lists or `all`. Quote custom colors such as
  `--variant "coral=#FF7F50"`. Omitted preset filters may expand to a whole series.
  Without a series the default is fluent, classic, sky. Unsupported series styles
  are reported and skipped. Use `--icons` to adapt those individually.

Check the count and folders with `plan` before writing. Outputs live in
`ROOT/<style>/cursors/<form>[-<variant>]/`. The main preset accent has no suffix.
Use separate roots when comparing sources that would write the same path. Avoid
overwriting an existing or active set unless the user requested a rebuild. Never
move active paths. Reserve `build --accent` for explicitly requested changes to
the main accent in `ROOT/_source/series.json`. Use `--variant` for a single color.

## Review and deliver

1. Build writes 15 static roles at 32, 48, 64, 96 and 128 px, two animated roles
   at 32 through 96 px and an installer per set. It runs the portable checks.
   `plan --missing` and `build --missing` detect incomplete or malformed sets,
   and mismatched material profiles. Use a full rebuild for changes to drawing code.
2. Run `preview` and inspect the actual pointers on light and dark at 1× and 2×.
   Check the arrow tip, text beam, resize centers, hand and both animations.
   Use Hotspots to reveal click coordinates. For different sources pass
   `preview --folders DIR1 DIR2 --output Study/compare.html` with exact built folders.
   The offline gallery embeds the 32 px frames plus 128 px samples for close inspection.
   For patterned sets, add `--references DIR` for the local reference strip and isolated
   motif samples. Follow the [visual review loop](references/patterns.md#visual-review)
   on broad shapes, thin strokes, rings and actual-size tips before delivery.
3. Run `check` for portable validation of all sizes, hotspots, frames, timing
   and installer. On Windows run `verify` to also compare decoded pixels using
   Windows. State clearly if native checks were unavailable.
4. Return links to the gallery and set folders, the selected options and any
   limitations. A preview or a favorite is never consent to install.

Other tools: `inspect FILE...` reads individual files. `forms --style obsidian`
previews shapes before building. `sheet obsidian --form modern --variant sky`
writes a detailed PNG. For profiles use `sheet --theme FILE` or `sheet --icons DIR`.
`board` compares sets and prints arrow contrast. `inf` rewrites installers.
See [drawing and contrast](references/design.md) and [file formats](references/formats.md).

## Windows settings

Only apply when the user explicitly names the intended set. Verify first. Use a
stable root without commas, the style, form and variant printed by the JSON plan.
Use the same root for all switches and restoration.

```powershell
$script = "scripts/apply_cursors.ps1"
& $script status -Root Icons
& $script plan -Root Icons -Style obsidian -Form modern -Variant sky
```

Both operations are read-only. Check all 17 paths. Only for a requested change
replace `plan` with `apply`. A conflicting scheme name stops the operation.
Keep `ROOT/_source/cursor_assignments.json` intact. On explicit request use
`& $script restore -Root Icons`. Restoration preserves pre-existing schemes,
externally edited entries and older registrations without ownership information.
Never run install.inf as part of a preview or build. Installing it separately
changes system settings outside this backup mechanism.
