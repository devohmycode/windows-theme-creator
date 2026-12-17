# Tahoe and Sequoia

Use an existing project with _source/series.json and the requested emblems. In PowerShell,
set $S to this skill's scripts directory and $Root to the icons project. Choose one preset.

| Preset | Drawing |
| --- | --- |
| tahoe | Glass highlights, a visible paper layer inside blue folders, freestanding folded pages and translucent bins. |
| sequoia | More solid saturated surfaces, stamped blue folders, framed documents and sculpted devices. |

```powershell
$Style = "sequoia"
python "$S/$Style.py" preview --root "$Root"
```

Show the generated gallery in _source/prototypes/<style>/preview-*/ next to the staged
icons and NOTICE.txt. Check the actual 64 and 16 px frames on contrasting backgrounds.
Inspect the individual ICOs at full size and run ico_tool.py verify before applying.
Use the exact directory name of the approved preview for publication.

```powershell
python "$S/$Style.py" build preview-EXAMPLE --root "$Root"
```

Add --replace only after approval to overwrite existing files. The command checks the
series entries, sizes and file hashes before copying the staged ICOs. It registers the
style and removes its legacy imports.<style>.icons mapping. Keep NOTICE.txt with the icons
and include applicable third-party license files when distributing them.

## Extending a style

Use folder_icons.py for subsequent rebuilds of registered styles. These built-ins take
precedence over legacy local themes. Never feed source PNGs to these styles. The PNG
gallery and the PNG compression of the largest ICO frame are output formats only.

- Set each new entry's emblem, color and shape in the series. Put external vector emblems
  in _source/emblems/<emblem>/ with emblem.json, master.svg and optional size overrides.
  Use shape tile for a new app, folder for a stamped folder and file for a document.
- For a full-color mark, set imports.<style>.art[Name] to a kind:item reference and
  define art_sources[kind] with dir, file, license and source as in captivacolor.
  Shared SVG artwork comes from captivacolor. Raster assets and image-backed SVGs
  fall back to the project emblem. Keep origin and license information with the artwork.
- vector_art.py selects artwork. styles_drawn.py draws the surface and uses the catalog
  to distinguish known apps from folders. drawn_symbols.py contains native object drawings.
  Add a specialized object to OBJECTS only when a custom illustration is needed.
  Keep logos external. Inspect dark marks on dark tiles and adjust surface() as needed.
