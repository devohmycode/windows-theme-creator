# Scopes, Matching and Safety

## Supported scopes (combinable)

| Scope ID | Windows directories | Formats | Elevation |
|---|---|---|---|
| `desktop` | `%USERPROFILE%\Desktop`, `%PUBLIC%\Desktop` | `.lnk`, `.url` | User desktop needs no elevation; Public Desktop needs administrator rights |
| `start-menu` | `%APPDATA%\Microsoft\Windows\Start Menu\Programs`, `%ProgramData%\Microsoft\Windows\Start Menu\Programs` | `.lnk`, `.url` | User Start Menu needs no elevation; `ProgramData` needs administrator rights |

Reparse points and uninstaller shortcuts are skipped automatically.

## Why executable (.exe) patching is not supported

Patching `RT_GROUP_ICON` / `RT_ICON` resources inside Win32 `.exe` binaries breaks
Authenticode digital signatures (triggering SmartScreen, Defender or WDAC warnings and
breaking integrity checks), is impossible on MSIX/Store packages (`WindowsApps`), fails
while the executable is running, and is overwritten on every application update.

Because of those risks, `icon-applier` only updates shortcut metadata (`.lnk` `IconLocation`
and `.url` `[InternetShortcut]` `IconFile`/`IconIndex`) and leaves application binaries
untouched.

## Collection layout and state

- Root resolution matches `icon-creator`: `--root`, `ICON_CREATOR_ROOT`, current folder
  with `_source/series.json`, `<cwd>/Icons` with `_source/series.json`, or `<Pictures>/Icons`.
  A plain folder containing `.ico` files also works directly.
- When `_source/series.json` defines icon shapes, application `tile` icons (and untyped
  `.ico` files) are matched automatically so folder or file-type icons are not assigned by
  mistake. Use `--match "AppName=IconName"` to override any mapping or `--match "AppName=skip"`
  to exclude a shortcut.
- Every applied shortcut is recorded in `<root>/_source/assignments.json` using the same
  schema as `icon-creator`, tagged with `"iconApplier": true`, `"scope"`, and `"place"`.
  Switching to another style preserves the first original `previous` icon value.
- `restore` only reverts shortcuts whose current icon still matches the icon applied by
  this tool; shortcuts modified later by the user or an installer are left untouched
  (`status: "left"`).
