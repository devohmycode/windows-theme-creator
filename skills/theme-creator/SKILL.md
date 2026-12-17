---
name: theme-creator
description: Build, preview and check a portable Windows .theme and .themepack from a local wallpaper, optional theme.json design profile, accent and cursor set. Use for assembling existing assets into an installable Windows theme.
---

# Theme Creator

Use Python 3.10+ and Pillow. Locate `scripts/theme.py` relative to this file.
Use local assets. A design profile supplies the display name, preferred variant
and accent. It does not contain a wallpaper or a pointer scheme.

## Select existing assets

Reuse explicit choices. If needed, offer clickable choices among existing local
wallpapers and complete cursor folders. Ask only for missing decisions. For a
quick build, use the profile preference, fill layout and a new output directory.
Without a profile, use a plain display name and an accent chosen from the artwork.
If the user requests pointers but the folder is incomplete, report the missing
file and offer a complete set or an explicit wallpaper-only alternative.

## Package and verify

Replace S with the installed scripts directory. Run from the asset workspace.

```text
python S/theme.py plan --theme Design/theme.json --wallpaper Scene.png --cursors Pointers --output Study/Bundle
python S/theme.py build --theme Design/theme.json --wallpaper Scene.png --cursors Pointers --output Study/Bundle
python S/theme.py check Study/Bundle
```

Inspect the planned settings, asset names and omissions before building.
Omit `--cursors` to leave the scheme unspecified. Use `--name`, `--mode light|dark`,
`--accent "#RRGGBB"` and `--style fill|fit|stretch|center|span` to override defaults.
Use still PNG, JPEG or BMP images. Point to a directory with the 17 standard
role names, including appstarting.ani and wait.ani. Only the image and pointers
are bundled with the generated theme. Check licensing before sharing a pack.

On Windows the builder uses MakeCab and Expand to check every packaged byte
in a temporary directory. Elsewhere add `--folder-only` to both plan and build.
The portable folder retains relative asset paths. The cabinet carries the
wallpaper in DesktopBackground and pointers at the root, following the
[Windows format](https://learn.microsoft.com/en-us/windows/win32/controls/themesfileformat-overview).
The local check validates the generated theme, cursor headers and recorded hashes.
Use native cursor verification when available for detailed animation checks.

Return the offline index.html preview, output folder, omissions and test limits.
Distinguish successful cabinet extraction from testing personalization in a fresh
Windows account. Never launch the theme, installer or cabinet during a build or
preview. Opening .theme or .themepack may change Windows settings.
