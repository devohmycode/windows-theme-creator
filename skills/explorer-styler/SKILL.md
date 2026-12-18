---
name: explorer-styler
description: Apply reversible File Explorer blur, acrylic, mica, borders and view settings from outside the process. Detect ExplorerBlurMica and Windhawk anywhere, offer their official GitHub releases when missing, compare presets in an offline page, and apply one only after it is chosen. Use for Explorer effects, explorateur and effets. Plan first and apply only when asked.
---

# Explorer Styler

Use Python 3.10+ and the standard library. Replace S with this skill's
scripts directory. Presets write an ExplorerBlurMica `config.ini` and, for
mods that are already installed, Windhawk settings. The tool stays outside
`explorer.exe`.

## Procedure

Ask and describe the plan in the user's language. An explicit yes comes
before any write, before `--force`, before `watch`, and before restarting
Windhawk. `install` and `apply-preset` record that yes with `--yes`. Do not
restart Explorer.

1. Run `propose --preview` first and show the HTML file before any question.
   Pass `--theme` when a design profile exists. Add `--root` only to search
   an extra folder.

```text
python S/explorer_style.py propose --preview Study/explorer-presets.html --theme Design/theme.json
```

The first card is the installed configuration when one copy is known. Preset
cards are the choices. The recommended option is first, and its card is marked.

2. Ask every question whose `ask` field is true, in order, with one clickable
   choice, and wait. Map each answer to the option `id`. For the preset
   question, offer only options whose `available` field is true. Card ids
   match those option ids.

3. When the install question was asked, carry out its option id before a preset.

- `install-explorer-blur-mica`, `install-windhawk`, and `install-both`
  download the official GitHub release, verify the sha256 published by
  GitHub, and install. Windows may ask for approval. The Windhawk setup
  window stays visible. ExplorerBlurMica is registered with `regsvr32` after
  the files are copied.
- `register-existing` installs `explorer-blur-mica` with `--dll`. The file
  name must be `ExplorerBlurMica.dll`.
- `already-installed` asks for a folder, then step 1 runs again with `--root`.
- `skip` downloads nothing.

```text
python S/explorer_style.py install explorer-blur-mica --yes
```

`windhawk` and `both` use that same command. After a successful install or
registration, start again at step 1.

4. Once a preset id is known, presets are the only apply path while
   ExplorerBlurMica is registered, because that extension paints over
   `apply --effect`. If no preset id is given while it is registered, stop.
   When a copy question was answered, pass that option id as `--dll`. Run
   `plan-preset` first.

```text
python S/explorer_style.py plan-preset mica-clear --theme Design/theme.json
```

`plan-preset` writes nothing. Describe `look` before `apply-preset`.
`effect` is the backdrop. `addressBar`, `commandBar`, and `scrollbar` are
`clear` or `solid`. `splitLine` is true when the split line is shown.
`clear` means that bar becomes transparent. `solid` means that bar keeps its
own fill. Do not say the bars stay opaque when `look` says `clear`. Also
describe the blend colors, whether each Windhawk mod is included or skipped,
and whether `reach` is `explorer` or `all-windows`. With `--theme`, the light
and dark canvas colors replace the preset blend and the preset opacity stays.

```text
python S/explorer_style.py apply-preset mica-clear --yes --theme Design/theme.json --state Study/explorer-style.json
```

A protected folder may show one Windows approval prompt that copies only
`config.ini`. If that prompt is declined, `config.ini` stays unchanged. After
a write, `confirmedEffect` is the effect read back from disk. When it does
not match the plan, the previous file is restored and nothing is applied.
Ask for Explorer windows to be reopened after a successful write. A skipped
mod has to be installed from the Windhawk catalog before a later plan can
include it. Ask before restarting Windhawk when the result lists applied mods.

5. Otherwise, when ExplorerBlurMica is not registered and no preset id was
   given, a backdrop on open windows uses `plan`, then `apply --effect`.
   This path changes only the window backdrop, so the address bar, command
   bar, and scrollbar stay opaque. The command has no `--yes` flag. Explain
   a conflict and wait. `--scope explorer` matches folder windows.
   `--scope toplevel` also matches ordinary captioned windows and leaves the
   taskbar and desktop alone; use toplevel only when every window is
   requested. Run `watch` in the foreground when folders opened later should
   receive the same backdrop.

```text
python S/explorer_style.py plan --effect mica --scope explorer
python S/explorer_style.py apply --effect mica --border none --state Study/explorer-style.json
```

6. Restore host changes with the state path from the apply.

```text
python S/explorer_style.py restore --part hosts --state Study/explorer-style.json
```

`restore` without `--part` also returns a direct backdrop and the view
settings this tool changed. `draft-ini` writes a `config.ini` copy and does
not register a DLL.

7. For view flags alone, skip steps 1 to 5. `settings plan` reads the current
   values. `settings apply` changes only the named flags. `hidden` and
   `extensions` accept `show` or `hide`. `checkboxes`, `compact`,
   `separate-process`, `transparency`, and `classic-menu` accept `on` or
   `off`. Transparency applies to every window. A menu that is already open
   stays until Explorer loads it again.

```text
python S/explorer_style.py settings plan
python S/explorer_style.py settings apply --extensions show --state Study/explorer-style.json
```
