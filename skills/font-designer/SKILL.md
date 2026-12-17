---
name: font-designer
description: Match typography to icons, a theme.json or a visual brief. Search Windows and web font catalogs, compare type pairings in a local gallery, install selected OFL specimens for the current user, or apply and restore Windows Terminal or VS Code fonts. Use for font selection and configuration, not glyph drawing or changing the Windows system font.
---

# Font Designer

Speak the user's language. Write English artifacts. Replace S with this skill's
scripts directory. Run `uv run --script S/fonts.py` for isolated dependencies.
Alternatively use Python 3.10+ with Pillow, fonttools and brotli installed.
On Windows use the same user account as the target application.

## Decide what to compare

Keep any supplied choices. Ask only unresolved questions, using clickable
choices when available. Skip the questionnaire for a fully specified test.

- Express picks one coherent pairing. Guided asks about style, glyphs and targets.
  Comparative presents two to four distinct directions.
- Offer installed only, web only or both. Default to installed when offline.
  For web requests distinguish metadata lookup from fetching named specimens.
  The gallery embeds local icon thumbnails and selected OFL web fonts.
- For preview only, stop after the gallery. Installing a font, changing one
  application's settings, restoring settings and uninstalling a font are
  separate actions. Run only actions the user requested. Resolve an ambiguous
  family, host, settings file or profile before writing.

Inspect several supplied icons and any theme profile. Translate the shared
shapes, stroke contrast, period and detail into a display choice. Choose a
readable text family and a fixed-width terminal family. Compare the same
sample at small sizes on both backgrounds. Avoid per-collection rules.

## Discover fonts

```powershell
uv run --script S/fonts.py search --french --limit 80
uv run --script S/fonts.py search --category monospace --prompt
uv run --script S/fonts.py search --source folder --directory MyFonts
uv run --script S/fonts.py search --source google --query Cinzel
uv run --script S/fonts.py search --source nerd --query JetBrains
```

Search reads font tables for registered user and system families or a trusted
local directory. Check skipped counts. Category estimates use sample widths
and PANOSE. French coverage checks accented letters. Prompt coverage checks
the frame, symbols and separators used by terminal-creator. Check other
custom glyphs separately. A folder scan inventories uninstalled fonts only.

Google Fonts metadata and Nerd Fonts release names are public, keyless
catalogs. Their formats and availability can change. If a provider fails,
use the official catalog in a browser or report the gap. A release name is
not an installed family name. Never infer license or glyph coverage from it.
Nerd Fonts downloads are a manual choice. Do not fetch archives automatically.

## Build a comparison

Use exact family names. Each repeated --set takes a label and display, text
and terminal families in order. Prefer families found locally. For a requested
web comparison use --web once per missing family. This fetches an upright TTF
and license from the Google Fonts OFL repository. No API key, installation,
profile edit or upload is involved. If unsupported, choose a verified substitute
and disclose it. Keep the OFL files with the specimens.

```powershell
uv run --script S/fonts.py build --icons Icons --name Harbor --web Lora --set Editorial Lora Georgia Consolas --set Local Georgia "Segoe UI" Consolas --output Study/Typography
uv run --script S/fonts.py check Study/Typography
```

Optional --theme Design/theme.json supplies name and dark accent. Use --accent
for a specific terminal chip color and --samples followed by icon stems to
choose up to six examples. Use a fresh output folder. Inspect index.html for
fallback warnings, legibility, accents, and terminal alignment. A portable
prompt replaces missing sample glyphs. Share the gallery, typography.json
and a recommendation. Select a pairing in the gallery to save selection.json.
The file records the choice only. Leave settings and backups outside the gallery.

## Apply and undo

Use the verified original bundle. Run the desired command without --write
first. Review the resolved target and family. Only repeat with --write when
the user has authorized that specific operation. Close editors writing to
the same settings. Keep the original bundle and a private, fresh backup folder
per settings change. Never use a cloud-shared or public backup location.

```powershell
uv run --script S/fonts.py install Study/Typography --family Lora
uv run --script S/fonts.py apply Study/Typography --family Consolas --app terminal --profile PowerShell --settings WT/settings.json --backup Private/wt-original
uv run --script S/fonts.py apply Study/Typography --family Consolas --app vscode-editor --settings Code/User/settings.json --backup Private/editor-original
uv run --script S/fonts.py apply Study/Typography --family Consolas --app vscode-terminal --settings Code/User/settings.json --backup Private/shell-original
uv run --script S/fonts.py restore --settings Code/User/settings.json --backup Private/shell-original
uv run --script S/fonts.py uninstall Study/Typography --family Lora
```

Use the selected Windows Terminal profile's unique name or GUID. Oh My Posh
uses the host font. Do not edit the PowerShell profile. For VS Code confirm
the active user or workspace settings scope. Only installed fixed-width
families can be applied to these targets. No global Windows font replacement.
Restore stacked changes to the same file in reverse order. Stop on any drift.
Report the backup path and verify the result in a new tab or reopened app.

Installation rechecks the OFL specimen online before writing the current
user's font folder and HKCU registration. Uninstallation requires the same
verified bundle and matching registration and bytes. Restore any affected
settings first. If a font is in use, close the relevant app before retrying.
Never remove a pre-existing font.
