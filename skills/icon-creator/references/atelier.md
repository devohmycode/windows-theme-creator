# Atelier styles

These three styles use the project emblem or an existing SVG logo. They can draw
folders, applications, drives and file types without Blender. Give every icon a
color and emblem in the normal series format. Test at actual desktop size first.

| Style | Drawing | Detail at small sizes |
| --- | --- | --- |
| `vesper` | A pale emblem above layers of mountains and pines at dusk | The sky darkens for contrast. The finest stars and trees disappear. |
| `cassette` | A dark audio cassette with a cream label, color stripes and twin reels | The mark grows. Screws, scale and reel teeth drop out. |
| `mosaic` | A glass mosaic with an irregular gold rim and emblem | The tesserae grow, then the gold inlay becomes solid. |

## Preview and export

Run from the collection root. Replace the sample names with entries from `--list`.

```powershell
python $S/folder_icons.py Music GitHub --prototype vesper cassette mosaic --no-open
python $S/folder_icons.py Music --compare mosaic mosaic-patine mosaic-patine-laque
python $S/folder_icons.py Music --prototype vesper --effect patine:0.6+laque:0.3 --no-open
python $S/folder_icons.py Music --style cassette --png
```

In a collection with style folders, an explicit Atelier export writes to its own
folder even before registration. The export leaves the current series list intact.
Remove the icon names only for a requested full build. To include a style in later
multi-style builds, append its key to the existing list with `--style-folders`,
preserving the other chosen keys. In a single-style collection, `--style` changes the
main style as usual. Use `--prototype` for an isolated preview.

A collection with an archive lists active top-level ICO folders in `--styles`.
An explicitly named Atelier style still works before its first export.
Do not create a full series simply to populate that list.

All three styles accept the five [optical finishes](finishes.md). The Eclat glass
constructor has its own supported layouts. Mosaic and optical finishes use
[NumPy](finishes.md#requirements-and-implementation). Plain Vesper and Cassette use the standard
SVG renderer and Pillow.

## Artwork

`styles_atelier.py` uses the shared artwork resolver. For a brand, map an SVG
through `imports.<style>.art` and `art_sources` using the Material Lab format.
The resolver also checks shared Material Lab mappings and eligible single-color
logos. Otherwise it reads the project or bundled emblem's `master.svg`.
Keep the source viewBox tight and use the `shape` and `details` groups for
emblems. The second group cuts openings in the first. Keep original logo credits.

The generators ignore legacy theme picture mappings. They reject embedded raster
art and external links. Vesper and Cassette draw vector layers at each size.
Mosaic renders a fresh, supersampled SVG mask for the procedural material in
`atelier_materials.py`. A generated preview can contain a rasterized result.
No reference PNG, ICO or gallery picture supplies the source art.
