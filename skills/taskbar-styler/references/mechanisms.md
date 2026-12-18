# Taskbar styling mechanisms

On Windows 11, the taskbar (`Shell_TrayWnd`, `Shell_SecondaryTrayWnd`) paints its background with XAML. External Desktop Window Manager calls from another process are painted over by the shell, which is why `explorer-styler` deliberately skips those classes. This skill never calls DWM attributes on the taskbar and never restarts `explorer.exe`.

## Three paths

1. **Windows settings (`windows-settings`)**: Uses documented user-hive registry settings for alignment, accent prevalence, and system accent color. No third-party program is required; blur, acrylic, and clear transparency stay as Windows provides them.
2. **TranslucentTB (`translucenttb`)**: Merges owned desktop and maximized appearance keys in TranslucentTB's `settings.json`, leaving Windows alignment and accent toggle unchanged.
3. **Two layers (`two-layers`)**: Combines the Windows settings layer with exactly one material host (TranslucentTB or Windhawk). The two hosts are never combined.

## Windows registry values

All writes are recorded in the state file before first modification, including exact original types and bytes, so `restore` returns previous values or removes newly created ones.

| Setting | Key (`HKCU`) | Value | Type and format |
| --- | --- | --- | --- |
| Alignment | `Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced` | `TaskbarAl` | `REG_DWORD`: `0` left, `1` center |
| Accent toggle | `Software\Microsoft\Windows\CurrentVersion\Themes\Personalize` | `ColorPrevalence` | `REG_DWORD`: `0` off, `1` on |
| Accent color (DWM) | `Software\Microsoft\Windows\DWM` | `AccentColor` | `REG_DWORD`: `0xAABBGGRR` (alpha `0xFF`, BGR byte order) |
| Colorization | `Software\Microsoft\Windows\DWM` | `ColorizationColor`, `ColorizationAfterglow` | `REG_DWORD`: `0xAARRGGBB` (`0xC4` alpha) |
| Accent menu | `Software\Microsoft\Windows\CurrentVersion\Explorer\Accent` | `AccentColorMenu`, `StartColorMenu` | `REG_DWORD`: `0xAABBGGRR` (`StartColorMenu` uses Dark1 shade) |
| Accent palette | `Software\Microsoft\Windows\CurrentVersion\Explorer\Accent` | `AccentPalette` | `REG_BINARY`: 32 bytes (8 x `RR GG BB 00` shades from Light3 to Dark3) |
| Search button (optional) | `Software\Microsoft\Windows\CurrentVersion\Search` | `SearchboxTaskbarMode` | `REG_DWORD`: `0` hide, `1` icon, `2` box, `3` icon and label |
| Widgets button (optional) | `Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced` | `TaskbarDa` | `REG_DWORD`: `0` hide, `1` show |
| Task View button (optional) | `Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced` | `ShowTaskViewButton` | `REG_DWORD`: `0` hide, `1` show |

`EnableTransparency` under `Themes\Personalize` is read-only here; `explorer-styler` owns that setting. Changing the Windows accent color affects the whole system, not only the taskbar.

After writing HKCU values on Windows, the script broadcasts `WM_SETTINGCHANGE` (`ImmersiveColorSet`, `TraySettings`) with `SendMessageTimeoutW` so Explorer refreshes without a shell restart.

## TranslucentTB

- **Host mechanism**: On current Windows 11, TranslucentTB loads `ExplorerTAP.dll` into `explorer.exe` via XAML diagnostics (`InitializeXamlDiagnosticsEx`). Explorer has crashed in the field with `ExplorerTAP.dll` loaded; `restore`, quitting TranslucentTB, or applying `windows-default` returns the taskbar to Windows.
- **Settings location**:
  - Microsoft Store package: `%LOCALAPPDATA%\Packages\28017CharlesMilette.TranslucentTB_*\RoamingState\settings.json`.
  - Portable installation: `settings.json` in the same folder as `TranslucentTB.exe`.
- **Color format**: Confirmed from TranslucentTB `Common/util/color.hpp` (`ToRGBA`) and `settings.schema.json`: `#RRGGBBAA` with alpha last (for example `#10141F40` for 25% alpha, `#10141FFF` for opaque, `#10141F00` for clear).
- **Owned keys**:
  - `desktop_appearance`: `accent`, `color`, `show_line`
  - `maximized_window_appearance`: `enabled`, `accent`, `color`, `show_line`
  - All other keys (`visible_window_appearance`, `start_opened_appearance`, `search_opened_appearance`, `task_view_opened_appearance`, `battery_saver_appearance`, `ignored_windows`, `hide_tray`, `language`, `verbosity`, and any `rules` or unknown keys) are preserved unchanged.
- **Blur limit**: TranslucentTB documents `blur` for Windows 10 and Windows 11 build 22000 only. `blur` is excluded from presets and only written when explicitly requested, with that limit repeated in the plan.
- **Active vs. idle**: TranslucentTB is **installed** when its program or an editable `settings.json` is found. It is **active** when `TranslucentTB.exe` is running or an installed `settings.json` has `desktop_appearance.accent` set to a value other than `"normal"`. An installed copy that is stopped with accent `"normal"` (or unset) is **idle**.

## Windhawk (Windows 11 Taskbar Styler)

- **Detection**: `HKLM\SOFTWARE\Windhawk`, uninstall entries, `--root`, and `HKLM\SOFTWARE\Windhawk\Engine\Mods`. The expected catalog mod id is `windows-11-taskbar-styler`.
- **Mod state**: Installed when its mod registry key exists; enabled when `Disabled` is missing or `0`.
- **Theme enum**: Read from the installed mod's source (`ModsSource\<mod_id>.wh.cpp`, `==WindhawkModSettings==` block). Only theme names read from that list may be written to `Settings\theme`. Otherwise the plan keeps the current theme. Custom XAML `controlStyles` and `styleConstants` are never written.
- **Catalog step**: Installing Windhawk does not install the mod. Until Windows 11 Taskbar Styler is installed from the Windhawk catalog, a Windhawk material plan reports the mod as skipped.

## XAML diagnostics single-consumer conflict

TranslucentTB and Windhawk's Windows 11 Taskbar Styler both attach to `explorer.exe` through XAML diagnostics. Only one consumer can attach at a time. When both are active, neither the agent nor `--yes` picks automatically: the `host` question asks which host keeps the background, and only that host is written. `restore` is always allowed even during a conflict.

## Official downloads

Downloads are restricted to HTTPS on GitHub, pinned to exact repository and asset names, with sha256 verification against the digest published by the GitHub release API:

| Product | Repository | Asset | Extraction / launch |
| --- | --- | --- | --- |
| `translucenttb` | `TranslucentTB/TranslucentTB` | `TranslucentTB-portable-x64.zip` | Extracts only pinned release files (`TranslucentTB.exe`, `ExplorerTAP.dll`, `ExplorerHooks.dll`, `ProgramLog.dll`, `Xaml.dll`, `resources.pri`, `Assets/SplashScreen*.jpeg`). Rejects extra executables and path traversal. Verifies 64-bit PE headers. Does not launch unless `--launch` is agreed. |
| `windhawk` | `ramensoftware/windhawk` | `windhawk_setup.exe` | Launches the official setup window visibly, with no silent switch. |
