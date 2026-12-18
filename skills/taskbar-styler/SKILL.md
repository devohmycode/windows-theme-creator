---
name: taskbar-styler
description: Plan, preview, apply, and restore Windows taskbar styling from a theme.json design profile or plain request. Offer Windows settings only, TranslucentTB only, two layers (Windows settings plus one material host), or an agent decision rule via a single-choice question. Preview Desktop and Maximized states offline before any write. Use for taskbar, barre des taches, TranslucentTB, and Windhawk taskbar styling.
---

# Taskbar Styler

Use Python 3.10+ and the standard library. Replace `S` with this skill's `scripts` directory. `propose`, `plan`, `preview`, and `status` work without Windows and write no system settings. `apply` and `restore` require Windows. Never restart `explorer.exe`.

See `references/questions.md` for the adaptive question order and `references/mechanisms.md` for registry keys, TranslucentTB schema rules, and Windhawk single-consumer limits.

## Procedure

Ask every question and explain the plan in the user's language. Keep option ids in English. Never treat silence or a preselected option as an answer. An explicit yes comes before any download, install, or `apply --yes`.

1. Run `propose` first to detect TranslucentTB (Microsoft Store or portable) and Windhawk (`windows-11-taskbar-styler`), and obtain the ordered questions. Pass `--theme` when a `theme.json` profile exists, `--root` only to search an extra folder, and `--buttons` only when Search, Widgets, or Task View was mentioned.

```text
python S/taskbar_style.py propose --theme Design/theme.json
```

2. Ask every question whose `ask` field is `true`, in order, one clickable single-choice question at a time, and wait for the answer. Skip `path` only when the request already names a path or already asks the agent to decide. Re-run `propose` with `--path`, `--host`, `--color`, or `--copy` as answers arrive so follow-up questions filter cleanly.

- `path`: `two-layers`, `translucenttb`, `windows-settings`, or `agent` ("Choose for me").
- `host`: asked whenever TranslucentTB is active and Windhawk Taskbar Styler is enabled, or when an explicit path would start the second painter. Only one host keeps the background; the other stays untouched. There is no flag to write both.
- `install`: asked only when the selected path needs a missing host. `agent` never installs software. Carry out the chosen official install with `install <product> --yes` after confirmation, then re-run `propose`. For `already-installed`, ask for a folder and re-run `propose --root <folder>`. For `windows-only`, continue on `windows-settings`. For `stop`, end without writing a material plan.
- `copy`: asked when multiple TranslucentTB `settings.json` files exist and no single running process identifies one.
- `color`: asked when a TranslucentTB material preset needs a tint and neither `--theme` nor `--color` was given. Tinted presets are refused until a profile or `#RRGGBB` color exists; `windows-default` remains available.
- `preset`: filtered by the active path and host. Blur is not a preset; only write `blur` when explicitly requested, and repeat the Windows 10 / build 22000 limit in the plan.
- `buttons`: asked only when Search, Widgets, or Task View was mentioned.

```text
python S/taskbar_style.py install translucenttb --yes
```

Pass `--launch` on `install translucenttb --yes` only if launching TranslucentTB after extraction was agreed. Windhawk setup (`install windhawk --yes`) opens the official setup window with no silent flag; the Windows 11 Taskbar Styler mod must still be installed from the Windhawk catalog.

3. Write `plan.json` without touching Windows or host files, then render the offline preview (`index.html`) showing both **Desktop** and **Maximized** states.

```text
python S/taskbar_style.py plan --path two-layers --preset tinted-acrylic --theme Design/theme.json --output Study/Taskbar
python S/taskbar_style.py preview --plan Study/Taskbar/plan.json --output Study/Taskbar
```

Show the preview file and summarize the plan before asking to apply:
- Path, host, preset, and decision rule line (when `agent` ran).
- Every Windows registry change, stating clearly that changing the Windows accent color is system-wide, not taskbar-only.
- The TranslucentTB `settings.json` diff, noting that TranslucentTB loads `ExplorerTAP.dll` inside `explorer.exe` (with known crash risk in the field) and that the material shows while TranslucentTB is running.
- Whether Windhawk is included, kept unchanged, or skipped (when the catalog mod is absent). Never write custom XAML `controlStyles`.
- Whether `EnableTransparency` is off (owned by `explorer-styler`, never modified here).

4. Apply only after an explicit yes, storing the state file in the chosen study folder.

```text
python S/taskbar_style.py apply --plan Study/Taskbar/plan.json --yes --state Study/taskbar-style.json
```

`apply` refuses without `--yes` and refuses when an unresolved host conflict exists.

5. Restore previous registry values, TranslucentTB `settings.json`, and Windhawk settings from the state file. `restore` is always allowed, even while a host conflict exists.

```text
python S/taskbar_style.py restore --state Study/taskbar-style.json
```

Use `status` to inspect current taskbar settings and installed hosts without writing anything.

```text
python S/taskbar_style.py status
```
