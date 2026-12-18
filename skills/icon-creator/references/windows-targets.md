# Applying icons to programs, file types, drives and system objects

## Desktop series

Run `python scripts/desktop_series.py --root <collection>` from this skill with Pillow,
Tk and PowerShell 7 installed. Select a built style, check the simulated grid over
the primary wallpaper and use the dropdowns to change or skip individual matches.
Review runs a dry batch before confirmation. Restore targets only desktop series
assignments and uses the original values known to the engine. Existing assignments
may already have an earlier original. Public items, reparse points, Internet links
and regular files are read-only. Virtual shell objects are omitted.

Optional sync runs with pythonw until stopped or signed out. The style is fixed
at activation. Two scans four seconds apart must see a stable new personal shortcut.
Only unique matches without previous assignments qualify. Inspect
`_source/desktop_sync.log` for results. Reopen the window to stop sync.

## Individual targets and batches

`scripts/apply_icons.ps1` applies a series icon to any of six kinds of target, records each change
with the value it replaced, and undoes it. Folders go through `apply_folder_icon.ps1`
(see `windows-folders.md`); everything else is written per user, in HKCU or in shortcuts.

```powershell
$S = 'skills/icon-creator/scripts'  # from the Windows Theme Creator checkout
pwsh -NoProfile -File $S/apply_icons.ps1 icons                                  # the series, with shapes
pwsh -NoProfile -File $S/apply_icons.ps1 targets -Kind program                  # candidates + suggested icon
pwsh -NoProfile -File $S/apply_icons.ps1 apply -Kind filetype -Target .pdf -Icon FilePdf -WhatIf
pwsh -NoProfile -File $S/apply_icons.ps1 apply -Kind filetype -Target .pdf -Icon FilePdf
pwsh -NoProfile -File $S/apply_icons.ps1 status                                 # applied / partial / drifted / missing
pwsh -NoProfile -File $S/apply_icons.ps1 reapply                                # after app updates
pwsh -NoProfile -File $S/apply_icons.ps1 remove -Kind filetype -Target .pdf     # or remove -All
pwsh -NoProfile -File $S/apply_icons.ps1 styles                                 # style folders and their icon counts
pwsh -NoProfile -File $S/apply_icons.ps1 apply -Kind folder -Target D:/Games -Icon Games -Style flat
pwsh -NoProfile -File $S/apply_icons.ps1 apply -Batch items.json                # [{kind, target, icon, force}], one run
```
- **Icon names** resolve to `Icones/<style>/<Name>.ico`: the style is `-Style`, else the main style of
  `series.json`; the root is a fallback for the main style only. A path to an `.ico` is taken as it is.
- **`-Json`** gives machine output (a JSON array, UTF-8; errors as `{"error": "...", "code": ...}` with exit
  code 1, `code` = `refused` for a type that draws each file's own icon). Notes come twice: `notes` (English
  text) and `noteItems` (`{code, …}`: `taskbar`, `admin` + `count`, `packaged`, `unknown`, `shared` + `progId`,
  `count`, `extensions`, `store`, `thumbnails`, `offline` + `drive`) for a front end to translate.
- **`-Batch`**: one item failing gets `status: failed` and an `error`; the others go on. Results come in the order of
  the items.
- **`serve`**: one PowerShell answers many requests, read from standard input one JSON object per line
  (`{"action": "targets", "kind": "program", "style": "flat"}`: the parameters in camelCase, `items` for a
  batch, `refresh: true` to read the file-type tables again); each answer is one JSON line, as `-Json` gives
  it; the loop ends when the input closes. Starting PowerShell and the script costs about 2 s; in a running
  one, a request costs 10 ms (status, icons, drives, system objects) to 1.5 s (programs: every shortcut is
  read). The record is written to a temporary file then renamed, so that two PowerShell can share it.
- `status` also gives `iconPath` and `style` (the style folder the applied .ico belongs to).
- The front end is the WinUI app `Icones/_app/IconApplier` (its README tells how it calls the script).

## The mechanisms

| Kind | Target | What is written |
|---|---|---|
| folder | path, `%VAR%\…`, `shell:Downloads` | `desktop.ini` of the folder (`apply_folder_icon.ps1`) |
| program | shortcut name, `chrome.exe`, exe path, `.lnk` path | `IconLocation` of every matching shortcut: Start menu (user and all users), desktop (user and public), pinned taskbar |
| filetype | `.pdf`, or `unknown` | `HKCU\Software\Classes\<ProgId>\DefaultIcon` for the ProgId File Explorer uses; `HKCU\Software\Classes\.ext\DefaultIcon` when the type has no program |
| drive | `C` | `HKCU\Software\Classes\Applications\Explorer.exe\Drives\C\DefaultIcon` |
| system | `ThisPC`, `User`, `Network`, `ControlPanel`, `RecycleBinEmpty`, `RecycleBinFull` | `HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\CLSID\{…}\DefaultIcon`, what *Desktop icon settings → Change Icon* writes |

Known behavior (Windows 11, build 26300):
- **Folders**: on a known folder (Pictures, Music, Videos…) `desktop.ini` changes the icon where
  File Explorer lists the folder as a plain folder, not in the navigation pane, which goes through
  the known folder's CLSID: see "Special folders in the navigation pane" in `windows-folders.md`.
- **The ProgId comes from the shell, not from the registry**: `AssocQueryString(ASSOCSTR_PROGID)`.
  Windows 11 has `UserChoiceLatest` next to `UserChoice`, and treats some extensions that have a
  ProgId in `HKCR\.ext` as unassociated (`.py`, `.js`, `.css` here: `OpenWithProgids` and no user
  choice). Those show the generic icon and resolve to `Unknown`; for them only `.ext\DefaultIcon`
  works (`SystemFileAssociations\.ext\DefaultIcon` is ignored).
- **HKCU overrides one value at a time**: creating `HKCU\Software\Classes\<ProgId>\DefaultIcon`
  for a ProgId registered in HKLM keeps its name and its commands.
- **A ProgId is often shared**: the Media Player ProgId covers 50 audio and video extensions, Photos
  13 image types, 7-Zip `.zip` and `.7z`. The icon changes for all of them; `apply` lists them in a
  note, `targets -Kind filetype` gives the count (`shared`).
- **Store apps** (`AppX…` ProgIds) rewrite their `DefaultIcon` when they update: `status` then says
  `drifted` and `reapply` puts the icon back (and takes the new value as the one to restore).
- **Types that draw each file's own icon** (`.exe`: `%1`; `.lnk`, `.url`: icon handler) are refused
  without `-Force`: every file would get the same icon.
- **Images and videos** show thumbnails in the large views; the icon shows in the small ones.
- **Drives**: the per-user key changes the icon (checked pixel by pixel on a `subst` drive). A drive
  that is not connected gets its icon when it is.
- **Recycle Bin**: Windows copies the `empty` or `full` value into the default value as the bin
  changes; the script updates the default value too when it mirrors the value it changes.
- **Shortcuts**: `IconLocation = ",0"` gives the shortcut its target's icon back, byte for byte.
  Shortcuts under `ProgramData` and the public desktop need administrator rights (Chrome, Office,
  Steam… install there): without them the script changes the user's own copies and reports the
  others. A shortcut to a packaged (Store) app has no target path; Windows may keep the app's icon.
  Pinned taskbar icons refresh when File Explorer restarts. The program's .exe itself is never
  modified.

## The record: `_source/assignments.json`

```json
{"version": 1, "createdKeys": ["Software\\Classes\\.rs"],
 "assignments": [{"kind": "filetype", "target": ".pdf", "icon": "FilePdf", "iconPath": "D:\\…\\FilePdf.ico",
   "copy": false, "appliedAt": "2026-12-05T10:40:00",
   "changes": [{"type": "registry", "key": "Software\\Classes\\ChromePDF\\DefaultIcon", "name": "",
                "data": "D:\\…\\FilePdf.ico,0", "previous": null, "adopted": false}]}]}
```
- `previous` is the value the change replaced (`null`: there was none, the value is deleted on
  remove). Changing the icon of an assignment keeps the first `previous`.
- `adopted`: the location already showed the icon before this script recorded it; remove leaves a
  registry value alone (its original is unknown) and gives a shortcut its target's icon back.
- `createdKeys`: keys the script created; deleted once empty again.
- remove restores a location only if it still shows the icon: a value changed since (app update,
  user) is left as is (`left`). A location another assignment still uses with the same icon (two
  extensions of one ProgId) is kept (`kept`) until the last one is removed, which restores the original.
- `status`: `applied`, `partial` (some locations), `drifted` (none: an app update, another default
  program), `moved` (the .ico is gone but an icon of that name is in its style's folder: the icons
  moved to `<style>/`), `missing`. `reapply` applies `partial` and `drifted` again and points `moved`
  ones at the icon's new file, keeping the recorded original.
- Do not edit it by hand while the script runs; delete an entry to forget an assignment.

## Refresh
The script notifies File Explorer (`SHChangeNotify`: association change, item update). If an icon
stays old: F5, then `ie4uinit.exe -show`, then restart File Explorer (see `windows-folders.md`).
