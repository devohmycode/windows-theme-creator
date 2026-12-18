# Optical finishes and ordered layers

Apply one or more finishes to a generated drawing or scene. Each optical layer
acts on the previous layer's RGB in command order. Reversing layers can change
the result. The renderer preserves the exact alpha channel at every icon size.
Use project SVG emblems and the base style's vector logo rules. Never use a
reference PNG, a gallery image or an existing ICO as source artwork.

## Quick start

Run these commands from the icons project with `$S` set to the skill's scripts
directory. Start with a prototype. Use `--no-open` to keep previews on disk.

```powershell
python $S/folder_icons.py Music GitHub --prototype artdeco --effect patine:0.6 --no-open
python $S/folder_icons.py Terminal Games --prototype pcb pcb-vernis --no-open
python $S/folder_icons.py Terminal --prototype pcb --effect vernis:0.85 --no-open
python $S/folder_icons.py Music --prototype forge --effect anodisation --effect laque:0.78 --no-open
python $S/folder_icons.py Music --prototype artdeco --effect eclat+laque:0.88 --no-open
python $S/folder_icons.py Music --prototype mosaic mosaic-patine-laque mosaic-laque-patine --no-open
python $S/folder_icons.py Music --compare bokeh bokeh-caustique
```

Check the actual 16, 32 and 48 px frames on both desktop backgrounds. Reduce
light or texture strength if a small mark loses definition. Inspect the 256 px
frame and the PNG gallery before approving a full build.

## Choose a finish

| Effect | Appearance | Suggested starting points |
| --- | --- | --- |
| `caustique` | Light focused by a rippling surface | tide, iris, bokeh |
| `anodisation` | Directional reflections and brushed metal grain | forge, silicon, apex |
| `laque` | Deep gloss, curved window reflection and polished rim | obsidian, onyx, artdeco |
| `patine` | Aged copper with turquoise oxidation | artdeco, mosaic, forge |
| `vernis` | Semi-gloss resin, with selective metallic relief on PCB | pcb, onyx, carbon |

### Selective coating on PCB

Use `--style pcb --effect vernis` to export into `pcb-vernis`. Start at 1.
The board and its material map share the same vector geometry. The map separates
raised copper traces, silver solder rings and reflective gold contacts from the
resin. It stays aligned even when a previous layer changes the board colors.
For a weathered board with freshly plated contacts, try `--effect patine:0.4+vernis`.
Reverse the order to age the metal too.

The compact drawing keeps just the emblem and coating through 24 px. Traces
appear at 32 px, solder rings at 48 px and the three contact fingers at 64 px.
Other bases receive a clear coat and edge relief in their own colors. They need
no additional drawing. Vernis on PCB runs without Blender.

## Choose a base

The five finishes support 44 bases.

- 21 native drawings include `obsidian`, `flat`, `lowpoly`, `vitrail`, `origami`,
  `comic`, `carbon`, `glitch`, `sketch`, `pcb`, `onyx`, `artdeco`, `longshadow`,
  `linocut`, `ukiyo`, `stamp`, `clapper`, `dunes`, `bokeh`, `tahoe` and `sequoia`.
- Three [Atelier](atelier.md) drawings use the project logo or emblem.
- Nine [Material Lab](material-lab.md) models share compact and full Blender renders.
- Eleven [Eclat](eclat.md) panels use Blender for the glass. Put Eclat first or
  name the direct key, such as `artdeco3d`. Prepare models with `emblem_3d.py`.
  Use `folder_icons.py` to add finishes.

## Order and strength

- Repeat `--effect`, join layers with `+`, or combine both forms. Append a
  layer to a finished key with `--prototype lowpoly-patine --effect laque`.
  Each optical finish can appear once per stack, in any order.
- Use `name:value` for individual strengths. A value of 0 bypasses the layer,
  1 is the default and 2 is the maximum. The renderer attenuates surface
  detail at small sizes. Layers without a value use saved or default settings.
- Alternatively use `--intensity` once for all named optical finishes, or
  once per optical finish in order. Pick one strength syntax per command.
  `--effect patine --intensity 0.6 --effect laque --intensity 0.4` is equivalent
  to `--effect patine:0.6+laque:0.4`.
- Eclat keeps its own `--glass`, `--reflections` and `--joints` controls.
  For example, `--effect eclat+laque:0.8 --reflections 0.55` reduces the
  reflected light in the glass before applying lacquer.
- Unknown layers, duplicates, Eclat after an optical layer and invalid strengths
  are rejected. The default comparison and `--style-folders all` use the catalog from `--styles`.
  Explicit stacks remain available by name.

## Export and repeat

```powershell
python $S/folder_icons.py Music --style forge --effect anodisation+laque --png
python $S/folder_icons.py Music --style forge-anodisation-laque --png
```

Both commands target `forge-anodisation-laque/Music.ico` and a 512 px image
under its `PNG` directory. Reverse the order to use a distinct folder.
Rebuilding the same key with changed strengths replaces that key's output.
A standalone optical export leaves the registry and base style unchanged.
Omit names only for an approved full series. Retain applicable artwork notices.

To include a stack in recurring builds, append its exact direct key to the
existing `styles` list in `_source/series.json`. Preserve the main style and
all other entries. To save strengths, merge the relevant entries into
`effects.finishes`. Keep any `effects.eclat` controls in their own section.
Order comes from the key. Each object may only contain strengths for layers
in that key. CLI settings are temporary and take precedence over saved values.

```json
{
  "effects": {
    "finishes": {
      "artdeco3d-laque": {"laque": 0.88},
      "forge-anodisation-laque": {"anodisation": 1, "laque": 0.78}
    }
  }
}
```

## Requirements and implementation

NumPy is required for optical finishes and the Mosaic base. Check the current interpreter and
`_source/blender/vitrail3d/deps` in the project first. If missing, ask before
installing it, as in [the project-local setup](vitrail3d.md#requirements).
For NumPy alone, use the following command after approval.

```powershell
python -m pip install --only-binary=:all: --target _source/blender/vitrail3d/deps numpy
```

`finishes.resolve("artdeco", "eclat+laque")` returns `artdeco3d-laque`.
Use `with finishes.intensity({"laque": 0.88}):` for temporary programmatic
overrides around `folder_icons.prepare_objects`. The latter batches native SVG
drawings and shares each model across variants. The cache key includes the
source, ordered layers, effective strengths and renderer code. The final frames
use the same deterministic optical passes as single finishes. Run
`tests/test_finishes.py` and verify the actual ICO sizes with the Windows decoder.
