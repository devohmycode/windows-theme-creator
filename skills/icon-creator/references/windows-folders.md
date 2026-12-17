# Applying an icon in Windows: folders, special folders, drives

## The mechanism
A folder gets a custom icon through a `desktop.ini` file placed inside it:

```ini
[.ShellClassInfo]
IconResource=C:\Icons\Projects.ico,0
```

- `IconResource=<file>,<index>` is what the "Customize" tab writes; the older `IconFile` +
  `IconIndex` keys also work. A relative path follows the folder over the network.
- `desktop.ini` must be **Unicode** (UTF-16 with a byte order mark), **hidden and system**.
- The folder must be marked as a "system folder" (`PathMakeSystemFolder`, which sets the
  read-only attribute; or `attrib +s`): otherwise File Explorer does not open `desktop.ini`.
- Special folders (Documents, Music…) already have a `desktop.ini` with a localized name
  (`LocalizedResourceName`) and their icon: those lines must be kept.

## The script
```powershell
pwsh -NoProfile -File <skill>/scripts/apply_folder_icon.ps1 -Folder "D:/Projects" -Icon "C:/Icons/Projects.ico"
pwsh -NoProfile -File <skill>/scripts/apply_folder_icon.ps1 -Folder "D:/Projects" -Remove
```
- Keeps the rest of `desktop.ini`, records the previous icon (`IconResourcePrevious=`) and puts it
  back with `-Remove`; deletes `desktop.ini` when it only held the icon.
- `-Copy` copies the icon into the folder (`folder-icon.ico`, hidden) and refers to it with a
  relative path: the folder keeps its icon when it changes drive. Without `-Copy`, **do not move
  the .ico** after applying it.
- Notifies File Explorer (`SHChangeNotify`) so that it redraws the folder.
- Apply it only to folders the user named: it changes attributes and a system file in their folder.

## June 2026 hardening (KB 5103160)
Since the security updates of June 9, 2026, Windows **ignores a `desktop.ini` whose source it
cannot establish as trusted**: file marked "downloaded from the Internet" (Mark-of-the-Web),
copied from some WebDAV/HTTP locations, or located on a network path outside the intranet. A
`desktop.ini` created locally works.
- The script never removes the mark on its own: when the icon or an existing `desktop.ini` carries
  it, it stops and says so. With `-Unblock` (once the user has checked where the file comes from)
  it removes the mark from those two files only (`Unblock-File`). Icons built locally carry no mark.
- For a folder on a network share: add the source to the trusted sites, or the policy "Allow the
  use of remote paths in file shortcut icons" (less safe).

## When the icon does not change
1. Press F5 in File Explorer, or close and reopen the window.
2. `ie4uinit.exe -show`: refreshes icons without restarting.
3. Last resort: close File Explorer and delete `%localappdata%\Microsoft\Windows\Explorer\iconcache_*.db`
   (on Windows 11, deleting only `IconCache.db` often does nothing). Only with the user's consent.
4. Check that `desktop.ini` is not marked "blocked" (file properties) and that the .ico path is still valid.

## Special folders in the navigation pane
On Windows 11 (build 26300): a profile folder (Pictures, Music,
Videos…) whose `desktop.ini` names a custom icon shows it where File Explorer lists it as an
ordinary folder (inside the user's profile folder), but the navigation pane (Quick access, This PC) keeps
the Windows icon. File Explorer opens these folders as the known folder's shell object, whose icon
is the `DefaultIcon` of its CLSID (`imageres.dll`): `SHGetFileInfo` by path returns the custom
.ico, by item ID list it returns `imageres.dll`. The same `desktop.ini` in an ordinary folder works.

To try (not verified yet): a per-user `DefaultIcon` for the CLSID, default value = full path of
the .ico, `HKCU\Software\Classes\CLSID\{…}\DefaultIcon`; deleting the key undoes it. It changes the
registry: only on the user's request.

| Folder | CLSID |
|---|---|
| Desktop | `{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}` |
| Downloads | `{088e3905-0323-4b02-9826-5d99428e115f}` |
| Documents | `{d3162b92-9365-467a-956b-92703aca08af}` |
| Pictures | `{24ad3ad4-a569-4530-98e1-ab02f9417aa8}` |
| Music | `{3dfdf296-dbec-4fb4-81d1-6a3438bcf4de}` |
| Videos | `{f86fa3ab-70d2-4fc7-9c99-fcbf05467f3a}` |

## Drives, recycle bin, This PC, Network
`scripts/apply_icons.ps1` does both per user, without administrator rights
(`HKCU\Software\Classes\Applications\Explorer.exe\Drives\<letter>\DefaultIcon` for a drive, measured;
`HKCU\...\Explorer\CLSID\{…}\DefaultIcon` for the desktop objects): `windows-targets.md`.
- **A drive**, for every account: `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\DriveIcons\<letter>\DefaultIcon`,
  default value = full path of the .ico (documented by Microsoft; administrator rights, every
  account); deleting the letter's key undoes it. A removable drive whose letter changes can carry
  an `autorun.inf` with `icon=` at its root instead. The scripts never write it: on the user's
  request, give them the steps and let them make the change themselves.
- **Recycle bin, This PC, Network, the user's folder on the desktop**: Settings > Personalization >
  Themes > Desktop icon settings, "Change Icon" (the recycle bin has an empty and a full icon).

## Sizes seen in File Explorer (at 100 %)
Details, List and Small icons: 16 px; Content: 32; Medium icons and Tiles: 48; Large icons: 96;
Extra large icons: 256. At 125, 150 and 200 %, small icons become 20, 24 and 32 px. (Common
observation, not taken from a Microsoft page.)

## Sources
- [How to Customize Folders with Desktop.ini](https://learn.microsoft.com/en-us/windows/win32/shell/how-to-customize-folders-with-desktop-ini)
- [How to Assign a Custom Icon and Label to a Drive Letter](https://learn.microsoft.com/en-us/windows/win32/shell/how-to-assign-a-custom-icon-and-label-to-a-drive-letter)
- [Custom folder icons or localized folder names might not appear after installing the June 2026 Windows security update](https://support.microsoft.com/topic/f105e47a-3bfb-4e64-b757-767cfcdce07a)
- [Rebuild the icon cache in Windows 11 (ghacks)](https://www.ghacks.net/2024/12/30/how-to-rebuild-the-icon-cache-in-windows-11/) and [Microsoft Q&A — Folder icons displaying incorrectly](https://learn.microsoft.com/en-au/answers/questions/5668611/folder-icons-displaying-incorrectly)
