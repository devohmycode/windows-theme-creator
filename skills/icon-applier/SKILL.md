---
name: icon-applier
description: >-
  Apply a built Windows .ico icon series to desktop and Start Menu application shortcuts
  (.lnk and .url) with combinable scope selection, offline HTML preview, dry-run planning,
  and reversible restore via _source/assignments.json. Use for applying icônes to installed
  apps, desktop shortcuts, or Start Menu shortcuts. Never modifies .exe binaries.
---

# Icon Applier

Use Python 3.10+ (standard library only) and PowerShell on Windows. Replace `S` with this
skill's `scripts/` directory. Reply in the user's language.

This skill updates application shortcuts only (Desktop and Start Menu `.lnk` and `.url`
files) and records every original value in `_source/assignments.json`. It never modifies
application `.exe` binaries, never launches shortcuts, and never restarts File Explorer
unless explicitly asked. Read [scopes and safety](references/scopes.md) for Windows path
details and limitations.

## Procedure

1. **Discover and preview (read-only).** Run `propose` first to locate the icon series,
   match available `.ico` files against Desktop and Start Menu shortcuts, and build the
   questions payload. Pass `--root <folder>` when the collection is not in the default
   location, and `--preview <file.html>` to generate an offline preview page.

```powershell
python S/apply_app_icons.py propose --root <icons-folder> --preview Study/icon-applier-preview.html
```

Show the preview path and summarize matched counts per scope (`desktop`, `start-menu`),
including any shared shortcuts that require elevation.

2. **Ask combinable multiple-choice questions.** Inspect `questions` in the JSON output
   and ask every question whose `ask` field is `true`, in order, and wait for the answer:
   - `style` (single choice, asked only when multiple built styles exist and `--style` was
     omitted): map the answer to `--style <id>`.
   - `targets` (**multi-select, combinable**): use a multiple-choice question allowing the
     user to select one or both options:
     - `desktop`: Desktop shortcuts (`Desktop` and `PublicDesktop`)
     - `start-menu`: Start Menu shortcuts (`StartMenu` and `StartMenuAll`)
   Map the selected option IDs to `--targets desktop`, `--targets start-menu`, or
   `--targets desktop,start-menu`.

3. **Dry-run plan before any write.** Run `plan` with the chosen `--style` and `--targets`.
   Pass `--match "AppName=IconName"` (or `--match "AppName=skip"`) for any manual overrides
   requested by the user.

```powershell
python S/apply_app_icons.py plan --root <icons-folder> --style <style> --targets desktop,start-menu
```

`plan` writes nothing. Present the exact shortcuts that will change, those already up to
date, any unmatched shortcuts, and any shared shortcuts (`PublicDesktop` or `StartMenuAll`)
that require administrator rights. Wait for explicit confirmation before applying.

4. **Apply after confirmation.** Run `apply` with `--yes` once the user confirms the plan.

```powershell
python S/apply_app_icons.py apply --root <icons-folder> --style <style> --targets desktop,start-menu --yes
```

`apply` updates personal shortcuts through `scripts/shortcuts.ps1`, writes atomic state to
`_source/assignments.json`, and notifies File Explorer (`SHChangeNotify` and `ie4uinit -show`).
If `elevatedCommand` is returned for shared shortcuts under `PublicDesktop` or `ProgramData`,
display that command for the user to run themselves; do not run elevated commands yourself.

5. **Inspect or restore.** Check current state or roll back one scope or all recorded
   `icon-applier` shortcut changes at any time. Without `--yes`, `restore` runs as a dry-run.

```powershell
python S/apply_app_icons.py status --root <icons-folder>
python S/apply_app_icons.py restore --root <icons-folder> --targets desktop --yes
```

## Safety rules

- Never patch or modify `.exe` binaries.
- Never apply or restore without showing the plan and receiving explicit confirmation (`--yes`).
- Never overwrite a previously recorded original icon when switching icon styles: the first
  original value is preserved in `_source/assignments.json` so `restore` returns the true
  original shortcut icon.
- Never delete or touch assignments owned by other tools or scopes outside the requested
  `--targets`.
