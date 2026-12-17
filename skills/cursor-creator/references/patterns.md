# Geometric ornaments

## Choices

Keep earlier selections. Use clickable choices in the user's language when possible.
Skip the motif questions for plain art or an explicit palette-only request.

- **Express** uses local detection, visual interpretation and balanced emphasis.
- **Guided** offers Automatic, Vector reconstruction, Shared contours and Creative.
  Automatic starts from `--motifs auto`. For reconstruction, describe recurring geometry
  in JSON and compare it to the original. Shared contours uses `--motifs extract`.
  Creative uses the same JSON vocabulary with a deliberate change in placement,
  line spacing or rhythm. State the change. Offer subtle, balanced, faithful or
  ornate emphasis via `--ornament subtle|balanced|faithful|ornate`.
- **Comparative** holds the form, source palette, textures and lighting fixed. Show
  two or three requested variations, such as a plain surface and a reconstruction.
  Choose separate roots when testing different files with the same output key.

## Observe and detect

Review four to eight different PNGs from the collection with vision when available.
Identify what repeats across applications. Separate ornaments from the main logo,
outer frame and incidental reflections. Estimate the axes of symmetry, spacing,
point of convergence, width and metal or paint color. Compare against the local
measurements before changing the profile. If vision is unavailable, state that
only the local analysis and technical checks were performed.

```text
python S/cursors.py patterns --icons Icons/Collection
python S/cursors.py patterns --icons Icons/Collection --output Study/lines.json
python S/cursors.py patterns --icons Icons/Collection --extract --output Study/edges.json
```

S is the installed scripts directory. The aligned pass uses up to eight registered
thumbnails and votes on shared opaque internal edges. It reports line orientations,
a candidate convergence point and symmetry, periodic rows and columns, and an
estimate of edge color and relative width. The score ranks candidates within one
collection and is not a probability. The search covers a discrete grid of origins
and four cardinal directions. A broad edge band can include both sides of a stroke.

Automatic analysis uses convergent rays or evenly spaced grid lines when available.
The optional extraction command traces a 96 x 96 binary consensus stencil.
It requires recurring contours in at least two aligned images. Check for remnants
of logos and avoid sharing extracted art without permission. Other arrangements
such as spirals and interlaced curves require visual interpretation by the agent.
Use the same reusable operations for every collection. Never select special code
by name, path or source identity.

## Periodic point arrays

Before selecting rays, ruled grids or isolated runs, automatic mode searches for
two independent translations among compact color regions in up to 16 images.
It fits each image's origin separately, checks neighboring cells and complete
four-corner groups, and requires support across at least three images and 55%
of the sample. High confidence takes priority. A one-dimensional row cannot
qualify. At small resolutions or with heavily obscured cells, the estimate can
miss a period or select a multiple of it.

Read `evidence.lattice` for the median occupied dimensions, pitch, angle, axis
separation, diameter, occupancy, support and score. Counts describe detected
cells. The renderer coarsens the spacing to keep small pointers readable.
It uses the pointer silhouette as the active graphic and can shade perimeter
cells with the weaker tone. The contrast split estimates two states when both
groups have sufficient support. One representative image provides the gradient.
Preserve the complete analyzed material to replay its background and accents.

The `pointLattice` primitive uses `pitch` as a fraction of the short source side,
`ratio` for the second step divided by the first, `angle` and `skew` in degrees,
and `diameter` relative to the shorter step. Choose `circle` or `rounded` as
`shape`. The gradient runs from the stroke color to `endColor`. Omit `inactive`
for a single state. Like a stencil, the field covers the mask without transforms.

## Irregular geometry

When neither a point array nor an aligned family qualifies, automatic mode examines up to 16 local
images at up to 320 px on the longest side. It skips samples smaller than 64 px
on the short side for graph extraction. Small and transparent inputs still count
in the support denominator. The graph pass uses Pillow and the standard library.

1. `geometry_detection.py` groups opaque pixels into connected color regions,
   tests for compact shapes and contrasting bands and limits the number of
   regions passed to thinning.
2. `geometry_graph.py` thins narrow regions to skeletons, splits chains at
   junctions, simplifies polylines, checks endpoint proximity and direction
   and finds equally spaced runs of similar marks.
3. `pattern_learning.py` compares relative width, turn sequences, node size,
   branching and repetition across images. Translation, rotation and reflection
   can change without losing the match. A local contrast test rejects many rims.
4. `pattern_synthesis.py` fits representative paths and repeated marks to role
   groups. The result uses ordinary editable layers. Density and minimum sizes
   protect small shapes. Graph-based automatic materials can adapt the accent,
   border and gradient for contrast. Save the analyzed material to replay these
   choices. Exported motif JSON alone carries geometry and stroke colors.

Read `evidence.selection` and, for the second pass, `evidence.graph`.
`primitives` counts raw candidates before filtering. `support` counts matching
sample images once each. `occurrences` includes multiple matches per image.
The score combines coverage, width consistency, color agreement and variation
or repetition. Additional safeguards determine the confidence level. High
confidence requires three supporting images and at least half the sample.
Standalone bends need stronger evidence. Only high candidates are eligible for
automatic use, with at most one path family and one repeated family selected.
Medium confidence calls for visual review. Low confidence or no eligible group
keeps the plain material. `--motifs none`, custom JSON and `--motifs extract`
bypass graph inference during material creation.

With `preview --references DIR`, the gallery recomputes the reference evidence.
It shows schematic fragments and support for medium and high candidates alongside
the actual saved layers. The first eight thumbnails and the graph sample may
differ. Soft gradients, overlapping strokes, busy logos and irregular curves can
break connectivity or introduce false matches. Avoid claiming exact recovery.

## Geometry

Use the [pattern schema](../assets/pattern.schema.json). A file contains one to
twelve ordered layers in `motifs` and optional `ornament`. The same fields can
live directly in [material.json](../assets/material.schema.json). Existing profiles
without them keep their original workflow. Each layer has a unique lower-case
`id`, a `primitive` and a `stroke`. Use structured coordinates, never raw SVG or code.

```json
{
  "ornament": "balanced",
  "motifs": [
    {
      "id": "rays",
      "primitive": {"type": "line", "from": [0.5, 1], "to": [0.5, -0.5]},
      "anchor": "base",
      "align": "inward",
      "transform": {
        "type": "radialRepeat",
        "center": [0.5, 1],
        "startAngle": -64,
        "endAngle": 64,
        "count": 11
      },
      "stroke": {"color": "outline", "width": 0.62, "metallic": 0.85, "bevel": 0.32},
      "roles": ["Arrow", "Help", "AppStarting", "Hand", "Pin", "Person"]
    }
  ]
}
```

Coordinates refer to a unit square, with y increasing downwards. Points can extend
from -4 to 4 before clipping. Widths and contour insets use the 32-unit cursor grid.
Positive angles are clockwise. Use a single transform or an ordered list of up to
six. The engine rejects excessive replication and invalid numbers.

| Feature | Controls |
| --- | --- |
| Straight and curved lines | `line` takes from and to. `curve` takes three or four Bezier control points. `path` takes a list of points and an optional closed flag. |
| Outlines | `polygon` uses points. `rectangle` uses opposite corners from and to. `circle` and `arc` take center and radius. Arc also takes startAngle and endAngle. |
| Repeated structures | `grid` takes rows and columns. `voronoi` takes seed points. `wave` takes from, to, cycles and amplitude. `spiral` takes center, radius and turns. |
| Mask geometry | `contour` follows the silhouette at inset. `stencil` uses the extracted one-bit data. Both fit the whole mask without transforms. |
| Placement | `offset` takes delta. `repeat` adds count. `rotate` takes angle. `scale` takes factor. `mirror` reflects x or y coordinates about center. `radialRepeat` uses the fields above. |
| Controlled variation | `warp` uses amplitude and cycles. `jitter` uses amount with a stable seed. |
| Composition | `op` defaults to paint. `intersect` and `subtract` modify the accumulated ornament mask. Supply fill on a closed path to use its interior. |
| Finish | Stroke color and optional fill accept primary, secondary, highlight, outline or a hex RGB color. Stroke supports width, opacity, metallic and bevel. |

## Adapt to each role

Use `anchor` to map `origin` (default radial center or shape center) to tip, base,
center, centroid, hotspot, widestPoint, top, left or right. Use `align` fixed,
inward or principalAxis. Inward partial radial repetitions can narrow their aperture
to the occupied angular range. Narrow stems skip decoration. Repetitions decrease
with the actual body area, final size, line width and emphasis. Use `minSize` for
small diamonds or inset lines and `roles` for exceptions using the Windows role
names in [design.md](design.md). For example, put a small polygon at the base of
a palm, align paired lines to the pen axis, and keep the text beam plain.

The default clip is body. Use `"clip": "spinner"` with center anchoring and a
full 360-degree repeat for the modern moving arc. Its pattern stays stationary while
the arc changes. Classic and rounded tracks use the body surface. Keep click
coordinates and timing unchanged. Inspect the saved material with the same form
and root used for the build.

## Visual review

```text
python S/cursors.py plan --material Study/source.json --motifs Study/lines.json --root Study --json
python S/cursors.py build --material Study/source.json --motifs Study/lines.json --root Study
python S/cursors.py preview --references Icons/Collection --folders ORIGINAL NEW --output Study/review.html
python S/cursors.py verify --material NEW/material.json --form modern --root Study
```

Use the actual folders printed by the plan for ORIGINAL and NEW. For one set,
pass only NEW. Reference thumbnails and isolated body and ring studies are optional
local embeds. They are illustrative samples. Inspect the actual 128 px entries,
the 32 px grid at 1x and 2x, hotspots and animation on both light and dark.
The gallery embeds the chosen reference images, so review their licenses before sharing.

Evaluate pattern fidelity (30%), material (25%), palette (15%), readability (20%)
and consistency (10%) as a visual rubric. These weights guide judgment and are
not an automated score. Check the most visible flaw first. If needed, revise the
JSON, regenerate locally and inspect again for up to three passes. Keep the best
legible result. Never rerun a paid job in this loop. Verify the final files even
when the visual result looks correct. Report remaining approximations.
