# Eclat

Eclat is a reusable Blender effect for supported icon layouts. It separates the
layout of the glass pieces from their material, reflected light and metal joints.
Each panel has a direct style key. Use names in the first column with `--effect eclat`.
The second column works on its own. Some layouts only exist in 3D.

| Base with `--effect eclat` | Direct style | Composition |
| --- | --- | --- |
| `vitrail` | `vitrail3d` | Irregular colored panes, lead, amber sign |
| `artdeco` | `artdeco3d` | Gold rays, jewels and a double border |
| `lowpoly` | `lowpoly3d` | Triangular facets with a pearl sign |
| `sapphire` | `sapphire3d` | Blue glass with a cyan orbit and ice sign |
| `tide` | `tide3d` | Round seascape, sun rays and layered waves |
| `regalia` | `regalia3d` | Shield with gilded diamond lattice |
| `lily` | `lily3d` | Mirrored Art Nouveau flowers, gold stems and dark center |
| `borealis` | `borealis3d` | Flowing ribbons, silver frame and ice sign |
| `metropolis` | `metropolis3d` | Stepped golden skyline with central spire |
| `rosette` | `rosette3d` | Circular rose window with pearl inlay |
| `plume` | `plume3d` | Overlapping enamel feathers with sapphire eyes |

## Lacquered panels

![Glass and lacquer on the Text emblem](../assets/previews/glass-text.png)

The five newer layouts use glass 1.04, reflections 0.73 and joints 0.94. Their
named presets use a different lacquer strength for each design. Use the complete
key for a matching export, or add it to the collection's existing `styles` list
for recurring builds. Keep the uncoated key separate when saving both variants.

| Preset | Lacquer | Compact artwork |
| --- | ---: | --- |
| `lily3d-laque` | 0.55 | Wider stems and fewer leaves |
| `borealis3d-laque` | 0.15 | Six broad ribbons |
| `metropolis3d-laque` | 0.72 | Stepped panes without narrow bars |
| `rosette3d-laque` | 0.24 | Eight petals without beads |
| `plume3d-laque` | 0.29 | Larger eyes without fine gold rings |

```powershell
python $S/folder_icons.py Music Games --prototype lily3d-laque borealis3d-laque metropolis3d-laque rosette3d-laque plume3d-laque --no-open
python $S/folder_icons.py Music --style lily3d-laque --png
```

Project strengths under `effects.finishes` override the named presets. An explicit
CLI strength takes precedence. Other finish combinations use the standard defaults.

At 48 px the five lacquer presets check contrast on light and dark Explorer
backgrounds. A midtone adjustment helps frames below 50% coverage at 3:1.
The adjustment preserves transparency and leaves all other sizes and the
512 px gallery unchanged. A custom lacquer strength bypasses the adjustment.

## Use the effect

Use the [Vitrail3D setup](vitrail3d.md#requirements) for Blender, the SVG cutter and
stroked artwork. Run commands from the icons project with `$S` pointing to the skill's
scripts. Prepare a preview for a new design before registering any series folders.

```powershell
python $S/folder_icons.py Music --prototype artdeco lowpoly sapphire tide regalia --effect eclat --no-open
python $S/folder_icons.py Music --prototype tide --effect eclat --glass 1.15 --reflections 0.6 --joints 0.8 --no-open
python $S/folder_icons.py Music --prototype artdeco artdeco3d --no-open
python $S/folder_icons.py Text --emblem text --color "#1376CB" --shape file --prototype sapphire3d --no-open
```

A prototype writes only under `_source/prototypes/` plus the render cache. For a
multi-style project, append approved direct keys to the existing `styles` array
without replacing the list or changing `style`. Both build forms below target the
same folder. A single-style project follows the standard active-style behavior.

```powershell
python $S/folder_icons.py --style artdeco --effect eclat --png
python $S/folder_icons.py --style artdeco3d --png
python $S/emblem_3d.py render artdeco3d --only Music --force
python $S/emblem_3d.py render tide --effect eclat --only Music --reflections 0.7
```

Name specific layouts with `--style`, `--prototype` or `--compare`. The effect
resolves the selected base names to direct keys before rendering. Applying it
to a direct key is idempotent. Unsupported combinations fail before writing.
For a side-by-side comparison of the original and the variant, pass both keys
without the effect option.

## Optical layers on glass

Use `folder_icons.py` to add [optical finishes](finishes.md) after the Eclat scene.
Keep Eclat first. Use its own material controls and give the following layers
their strengths separately. The following commands produce the same key,
`tide3d-caustique-laque`. Direct Eclat keys remain available on their own.

```powershell
python $S/folder_icons.py Music --prototype tide --effect eclat+caustique:0.6+laque:0.35 --reflections 0.7 --no-open
python $S/folder_icons.py Music --prototype tide3d --effect caustique:0.6 --effect laque:0.35 --reflections 0.7 --no-open
```

## Material controls

All three controls are finite numbers from 0 to 2. The original six layouts default to 1.

| Option | What changes |
| --- | --- |
| `--glass` | Transmission, roughness, coat, texture contrast and surface relief. At zero the material is opaque. |
| `--reflections` | Strength of the reflected window cards. Zero removes these reflections while retaining studio lighting. |
| `--joints` | Width of the gaps and metal filaments. Zero omits the filaments. The outer frame and beveled edges remain. |

The longer options `--eclat-glass`, `--eclat-reflections` and `--eclat-joints`
are equivalent. A change supplied on the command line is temporary. A build writes
the resulting icons into the named output folder. Use a prototype to experiment.
To persist settings, merge an `effects.eclat` object into `_source/series.json`.

```json
{
  "effects": {
    "eclat": {
      "glass": 1.1,
      "reflections": 0.75,
      "joints": 1,
      "styles": {
        "tide3d": {"reflections": 1.25},
        "artdeco3d": {"joints": 0.8}
      }
    }
  }
}
```

Resolution order is built-in defaults, global settings, per-style settings, then
explicit CLI options. The Python API provides `eclat.resolve("tide")` and the scoped
context manager `with eclat.controls(reflections=0.5):` for programmatic builds.

## Source artwork and rendering

- Use a project SVG, a third-party SVG mark or the bundled emblem. Resolve explicit
  artwork in the direct style first, then its base, then the
  [shared vector sources](material-lab.md#choose-artwork). Never use a reference PNG
  or theme image as the artwork. Use the same logo notices as the source collection.
- `eclat.py` validates settings and maps base names to direct keys.
  `eclat_panels.py` fits an emblem to the mount, cuts the chosen composition,
  protects negative space and selects the palette. Sapphire keeps its blue glass.
  Tide preserves its water colors. Vitrail uses the
  existing Voronoi cutter in `vitrail_cuts.py`.
- `styles_vitrail3d.py` prepares full and compact jobs. `blender_vitrail3d.py`
  supplies a single Cycles shader, camera, lights and leadwork for all layouts.
  Keep a separate render process per resolution. The compact scene uses fewer
  divisions and a stronger silhouette for 16 to 32 px. Sizes from 40 px use
  the 512 px render. Maintain the panel's aspect ratio when fitting ICO margins.
- Renders are cached under `_source/blender/<direct style>/renders/`. Artwork,
  palette, name, layout, effective parameters and model code contribute to the key.
  Reuse common vector layers and optional local packages under
  `_source/blender/vitrail3d/`. Other styles have no cutter dependency.
- To add a layout, register the base in `eclat.PROFILES`, define the mount,
  implement the full and compact cuts in `Panel` and register the method in
  `Panel.cut`. Reuse the materials and controls. Compare the full image and
  the actual small Windows frames, then verify every size with the Windows decoder.
