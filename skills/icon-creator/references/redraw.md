# Redrawing a logo by hand as a one-color pictogram

When `mono_logo.py` converts a colored logo, or a logo comes from another source, judge the
result with the lint gate, not with the eye at 256 px:

    python ico_tool.py lint Logo.svg            # or mono_logo.py --check / --check-only

A **pass** means the pictogram holds at the sizes Windows shows it (48 px on the desktop, 16 px
in menus). A **warn** is acceptable for a minor icon; a **fail** — or a warn on a logo that
matters — means redraw it by hand. Typical failures of an automatic conversion:

- specks: fragments that detach from the drawing at 48 px (traced shading, thin strokes);
- ragged: far more outline at 256 px than survives at 48 px — the shape is noise, not design;
- thin cuts: the gaps that separate the shapes close or turn grey at 48 px;
- soft or blurry: half of the pixels are neither ink nor background (sub-pixel lines);
- holes that close: an enclosed counter (a letter's eye, a ring's middle) fills in.

## Procedure

1. **Study the original.** Render it at 256 px and at 48 px (the desktop size) and look at both.
   Name the few shapes that make the logo — the ones still visible at 48 px. Everything else is
   decoration to drop: gradients, shadows, inner strokes, fine text.
2. **Write a clean SVG.** `viewBox="0 0 256 256"`, black shapes on a transparent background, one
   path per shape of step 1, nothing else:
   - every cut between two shapes (a gap, a letter, a detail shown in the background's color)
     at least **14 units wide** — under that it closes at 48 px;
   - a shape that sits in front of another is ringed by such a cut, so the two read as two
     layers instead of one blot;
   - letters and figures are `<text>` in Segoe UI bold, cut out of the shape behind them;
   - an application logo built as "letter plate in front of the product's shape" (the Office
     family) keeps exactly that construction: the product's shape, a cut, the plate, the letter
     cut out of the plate.
3. **Compare with the original.** `python ico_tool.py overlay <original> <drawing.svg> --out
   overlay.png` aligns the silhouettes at 256 px and prints the IoU. Aim for an ink IoU of
   **0.60 or more** and an outline IoU (holes filled) of **0.70 or more**; above 0.9 the drawing
   is nearly a tracing. Check the printed aspect ratio stays between 0.9 and 1.1. Look at the
   image: what is only in the original (orange) should be detail you chose to drop, never a
   defining shape; what is only in the drawing (blue) should be nothing. If the original's ink
   includes a dark plate your pictogram deliberately drops, the ink IoU stays low by
   construction: judge the strokes in the image and the outline IoU instead.
4. **Lint the drawing.** `python ico_tool.py lint Logo.svg` must pass, or warn only on thin cuts
   you have widened as far as the logo allows. Iterate 2-4 until it does.
5. **Record it.** Save the SVG next to the converted pictograms under the logo's name, and mark
   it in the folder's `sources.json` (`made`: drawn by hand after the original, which `from`
   keeps pointing to), so the next conversion run does not silently replace it.
6. **Small sizes.** If the drawing must also live at 16-24 px as an emblem of a series icon, the
   single master is not enough: draw those sizes as pixel patterns, per `references/emblems.md`.

## What "good" looks like

The redrawn pictogram reads at 48 px at arm's length: one recognizes the logo before one
recognizes the simplifications. It keeps the silhouette, the orientation and the two or three
shapes the brand is recognized by, and loses everything that needed more than one pixel to
survive. The lint report is the gate, the overlay image the proof of fidelity: both green, and
the drawing is done.
