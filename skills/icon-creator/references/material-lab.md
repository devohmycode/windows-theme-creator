# Material Lab

Use these built-in styles for a modeled object bearing the icon's own emblem.
The Blender scene supplies the shape, materials, lights, shadows and camera.
All four input shapes use this object. No prototype files or source PNGs are needed.

## Choose a style

| Key | Object | Key | Object | Key | Object |
| --- | --- | --- | --- | --- | --- |
| `calibre` | Luminous watch dial | `iris` | Camera shutter | `forma` | Ceramic key |
| `nixie` | Discharge tube | `silicon` | Microchip | `summit` | Mountain landscape |
| `forge` | Enamel steel case | `tide` | Layered waves | `apex` | Alloy wheel |

## Preview and build

Run from the icons root, with `$S` pointing to the skill's scripts directory.
Use Blender with Cycles (tested with Blender 5.3.1). Set `BLENDER` to an executable
to override Windows discovery. Cycles uses OptiX when available and otherwise the CPU.
Check `doctor.ps1 -Feature 3d`. For SVGs with strokes, also check
`doctor.ps1 -Feature mono` for vtracer 1.0 or later and the SVG renderer.

```powershell
python $S/folder_icons.py --styles
python $S/folder_icons.py Music GitHub --prototype calibre forge apex --no-open
python $S/folder_icons.py Music --compare calibre iris flat
python $S/emblem_3d.py render calibre --only Music,GitHub
python $S/folder_icons.py Music --style calibre --png 512
```

Substitute actual series entries. For a fresh project, try the bundled text emblem
without saving a series or changing the active style.

```powershell
python $S/folder_icons.py Text --emblem text --color "#3E63DD" --shape file --prototype tide forge --no-open
```

A prototype writes ICOs and a comparison under `_source/prototypes/`.
Show it before building the full collection. Preparation with `emblem_3d.py` is optional.
Prototypes, comparisons and builds render missing scenes automatically. Explicitly
requested styles fail if required renders are missing and Blender cannot run.

A regular build with `--style` changes the active style of a single-style series.
In a multi-style series, append approved keys to the existing `styles` array first.
The `--style-folders` option replaces the list, so preserve existing keys.
Use `--style` to build one configured style or omit it to build all configured styles.
Never enable styles across the user's collection just to test them.

## Choose artwork

1. An explicit `imports.<style>.art` mapping takes priority, followed by
   `imports.materiallab.art`. Each uses its own `art_sources`. Supply a self-contained
   SVG silhouette suitable for extrusion. Missing or raster-backed explicit art fails.
2. Use the local GitHub and Docker marks when present in
   `_source/third-party/simple-icons/github.svg` and `_source/third-party/logos/docker-icon.svg`.
   Other single-color marks can come from the project's `captivamono` or `captivaink` SVG sources
   (`si:` and simple `logo:` vectors). Preserve credits for Simple Icons, gilbarbara/logos,
   project emblems and any custom sources. Trademarks belong to their respective owners.
3. Otherwise use `_source/emblems/<emblem>/master.svg` or the bundled emblem.
   A filled `shape` group forms the relief and optional `details` become inlays.
   When there are strokes, the renderer expands the SVG layers on the same grid and
   vtracer traces their alpha masks in memory. This avoids losing stroke widths in Blender.

This example adds a shared entry inside the existing `imports` object.

```json
{
  "materiallab": {
    "art": {"Example": "local:example"},
    "art_sources": {
      "local": {"dir": "_source/third-party", "file": "{name}.svg"}
    }
  }
}
```

The six accent families are red, violet, amber, blue, green and slate.
The icon color selects the family. Music, GitHub, Games, Docker, Downloads and Settings
retain their original accent choices at their original project colors. Optical corrections
for these six silhouettes are independent of palette selection.

## Render and verify

- `styles_material_lab.py` resolves sources, prepares SVG layers and batches work.
  `blender_materials.py` contains the models and shares mesh primitives with
  `blender_objects.py`. Add a model to both the style registry and the scene dispatch table.
- Each object has a simplified 144 px scene for outputs up to 32 px and a detailed
  512 px scene for larger frames. Check both versions at actual size. Pixel overrides
  and `--try` do not apply. The inspection SVGs embed the newly rendered frames.
- The cache lives in `_source/blender/materials/`. Changes to vectors, accents or model
  code select fresh renders. Use `emblem_3d.py render <style> --force --only <Name>`
  to repeat a render after changing Blender or hardware.
- Test in an isolated project with only the required emblem folders and individual SVGs.
  Compare full and compact renders with the approved examples using the maximum absolute
  difference per RGBA channel. A rounded mean can hide changed pixels.
  Decode every ICO frame through Windows before delivery.
