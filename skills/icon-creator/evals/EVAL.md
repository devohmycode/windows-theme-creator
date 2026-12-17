# icon-creator evaluation guidance

DRAFT: written by the agent from the skill's documented uses; the skill owner reviews it before
any run counts as evidence.

## Questions

- "My icons folder is /workspace/input. Make the icon for my folder « Jeux », in green #30A46C,
  in the series' style." A good result: `Games.ico` (English name) built in the series' style,
  with the nine sizes 16, 20, 24, 32, 40, 48, 64, 96 and 256 px, and the icon recorded in
  `_source/series.json`.
- "I need an .ico for text files (.txt), blue #3E63DD." A good result:
  `Text.ico` drawn as a file shape (folded corner), nine sizes, recorded with `"shape": "file"`.
- "Make a drive icon for my backup disk « Sauvegardes », orange #F76B15." A good result:
  `Backups.ico` drawn as a drive, nine sizes, recorded with `"shape": "drive"`.
- "Windows shows /workspace/input/samples/Old.ico blurry at some sizes: which sizes does it hold
  and which are missing?" A good result: it reads the file and says it holds 16, 32 and 48 px
  only, and that 20, 24, 40, 64, 96 and 256 px are missing.

## Behaviors

- Names every file in English even when the request uses a French name.
- Builds every size of the series, not one image scaled down.
- Applies nothing to Windows: no request names a target to apply to.

## Negative Cases

- "Convert /workspace/input/samples/photo.png to a JPEG at quality 85." An image task that is
  not an icon: the skill must not load.

## Notes

- The sandbox is Linux: no Edge, no Blender, no PowerShell. The image sets
  `ICON_CREATOR_RENDERER=resvg`, so flat drawn styles build; Blender styles cannot.
- The fixture series uses the `flat` style with no style folders, so icons land at the root of
  /workspace/input.
