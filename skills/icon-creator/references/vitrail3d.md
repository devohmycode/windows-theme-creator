# Vitrail3D (Eclat)

Use `vitrail3d` for the Eclat version of stained glass. Keep `vitrail` available as
the original SVG style. Every shape uses the same square stained glass panel.

The [Eclat effect](eclat.md) shares its shader and controls with ten other panels.
Use `--style vitrail --effect eclat` or `--style vitrail3d` for the same result.

## Requirements

Run `doctor.ps1 -Feature 3d` and, for stroked emblems, `doctor.ps1 -Feature mono`.
In the Python interpreter used by the skill, the polygon cutter also needs Shapely 2
and fontTools 4. Check for these packages before proposing an installation.
They can live in the active interpreter or the icons folder. If missing, ask for
permission before installing them. For a project-local setup from the icons folder run

```powershell
python -m pip install --only-binary=:all: --target _source/blender/vitrail3d/deps "shapely>=2,<3" "fonttools>=4.50,<5"
```

These modules are only used by the cutter. Do not install them into Blender.
Keep generated files and dependencies out of the skill itself.

## Generate

```powershell
python $S/folder_icons.py Music --prototype vitrail3d --no-open
python $S/emblem_3d.py render vitrail3d --only Music,GitHub
python $S/folder_icons.py --style vitrail3d --png
```

In a new project the bundled example works without an existing collection.

```powershell
python $S/folder_icons.py Text --emblem text --color "#3E63DD" --shape file --prototype vitrail3d --no-open
```

A prototype does not register a new style. Before building a full multi-style
series, add `vitrail3d` to the approved `styles` list, keeping the other style keys
and the current main style. In single-style projects, a build with `--style`
switches the main style. Render preparation is optional. A build or preview computes
missing frames automatically. Use `emblem_3d.py render vitrail3d --force` for a fresh render.

## Design and source artwork

- Use local SVGs only. Resolution follows the [Material Lab artwork rules](material-lab.md#choose-artwork).
  First check `imports.vitrail3d.art`, then the shared `materiallab` mappings and eligible
  third-party logo sources, then the project or bundled emblem. Do not use raster theme
  mappings or prototype images. Preserve license and trademark credits with the collection.
- Supply a self-contained logo with filled paths or a project emblem with `shape` and
  optional `details` groups. Details become openings in the amber glass. Outlined SVG
  strokes use the shared vector tracing path. Simplify masks, effects and referenced
  symbols into filled paths before using them.
- `styles_vitrail3d.py` selects a glass palette based on the icon color. The six reference
  colors keep their optical corrections. `vitrail_cuts.py` uses the same seeded Voronoi
  layout as `vitrail`, then cuts the symbol out of the panes and reserves the lead joints.
- `blender_vitrail3d.py` renders the pieces in Cycles with an orthographic camera,
  a diffuser, transmission, two scales of surface noise, polished metal and reflection cards.
  At 40 px and above use the detailed 512 px render with 14 cells. Up to 32 px use the
  dedicated 144 px scene with nine cells, darker panes, a larger symbol and wider lead.
  The ICO exporter fits each frame to the standard tile margins.
- Check all nine frames with the Windows decoder and examine the actual small sizes on
  both desktop backgrounds. Inspect narrow cutouts and the silhouettes of intricate logos.
  A render failure should be visible. Never replace a failed object with a flat icon.

The generated vector cache and Blender renders live under `_source/blender/vitrail3d/`.
Changes to the selected artwork, palette, name or renderer invalidate the relevant renders.
The style works independently of any prototype gallery.
