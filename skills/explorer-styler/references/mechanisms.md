# Explorer materials, from the outside

ExplorerBlurMica and Windhawk both change Explorer by running code inside
`explorer.exe`. A large part of the visible backdrop does not need that. The
Desktop Window Manager accepts `DwmSetWindowAttribute` for any window handle,
including a handle owned by another process. The accent blur policy is the
exported `SetWindowCompositionAttribute` call and works the same way.

## ExplorerBlurMica

The public project is [ExplorerBlurMica](https://github.com/Maplespe/ExplorerBlurMica).
`register.cmd` runs `regsvr32` on `ExplorerBlurMica.dll`. The DLL exports
`DllGetClassObject`, `DllCanUnloadNow`, `DllRegisterServer` and
`DllUnregisterServer`. Registration writes the in-proc server
`{887D3A6A-502E-4AF5-9CE6-D515E12AFE89}` and a Drive folder extension at
`HKLM\SOFTWARE\Classes\Drive\shellex\FolderExtensions\{887D3A6A-502E-4AF5-9CE6-D515E12AFE89}`.
Explorer then loads the DLL into its own process when a folder view is created.

Once loaded, the DLL subclasses Explorer windows and detours DirectUI painting,
frame extension, text drawing and window creation. On Windows 11 it also
connects a XAML diagnostics watcher so the WinUI command bar and navigation
pane can be made transparent. `config.ini` selects one effect:

| effect | Meaning |
| --- | --- |
| 0 | Blur |
| 1 | Acrylic |
| 2 | Mica |
| 3 | Clear blur |
| 4 | Mica alt |

`clearAddress`, `clearBarBg` and `clearWinUIBg` are the in-process paint
overrides. Saving the ini and reopening a folder window is how that program
picks up a change. Holding Esc while Explorer starts is that project's own
escape hatch when the shell crashes. This skill does not register or remove
the DLL.

## Windhawk

[Windhawk](https://github.com/ramensoftware/windhawk/blob/main/ARCHITECTURE.md)
is a mod host. `windhawk.exe` is the interface. `windhawk.dll` is injected
into processes so a mod can install hooks before a new process runs. The
project documents that injection in
[Injection targets and critical system processes](https://github.com/ramensoftware/windhawk/wiki/injection-targets-and-critical-system-processes).
Each mod names the executables it wants. Mods are C++ compiled locally, then
loaded only in matching processes.

Some mods do not need a hook. Windhawk calls those tool mods and can run them
in their own process:
[Mods as tools](https://github.com/ramensoftware/windhawk/wiki/Mods-as-tools:-Running-mods-in-a-dedicated-process).
A call such as `DwmSetWindowAttribute` is in that group. A mod still hooks
when it has to win a race against the target, which sets the same attribute
again a moment later, or when it has to change pixels the compositor does not
own.

The mods that matter for Explorer split into three kinds:

| Kind | Examples | Without Windhawk |
| --- | --- | --- |
| Compositor attribute | Blur, acrylic, mica, border color, caption color, corners | Call the attribute on the window handle. Repeat it for new windows. |
| In-process paint | Direct2D theme recoloring, GDI text alpha, custom scrollbars | No equivalent from outside. |
| XAML visual tree | File Explorer control styles, command-bar themes, translucent WinUI parts | No equivalent from outside. `InitializeXamlDiagnosticsEx` runs in the Explorer process. |

`Translucent Windows` does both. Its backdrop rewrite is a compositor
attribute. Its theme renderer and `SetSysColors` path are in-process, and
`SetSysColors` is also system-wide. This skill does not call `SetSysColors`.
`Invisible Window Borders` sets `DWMWA_BORDER_COLOR` to none and hooks window
procedures so activation does not bring the border back. An external watcher
can repeat the attribute, and it still loses if that hook runs afterwards.
`Windows 11 File Explorer Styler` targets `explorer.exe` and edits the XAML
tree. A theme such as Translucent Explorer11 cannot be reproduced from
outside.

## What this skill changes

| Request | Attribute | Where it applies |
| --- | --- | --- |
| blur, clear-blur | Accent blur, after system backdrop is set to none on build 22000+ | Current matching windows |
| acrylic | System acrylic backdrop on build 22000+, otherwise the Windows 10 acrylic accent | Current matching windows |
| mica, mica-alt | System backdrop main window or tabbed window | Build 22000+ |
| border, caption | `DWMWA_BORDER_COLOR`, `DWMWA_CAPTION_COLOR` | Build 22000+. `none` is `0xFFFFFFFE`, `default` is `0xFFFFFFFF` |
| corners | `DWMWA_WINDOW_CORNER_PREFERENCE` | Build 22000+ |
| dark | `DWMWA_USE_IMMERSIVE_DARK_MODE` | Build 19041+ |
| hidden, extensions, checkboxes, compact, separate-process | `HKCU\...\Explorer\Advanced` | Explorer views |
| transparency | `HKCU\...\Themes\Personalize\EnableTransparency` | Every window |
| classic-menu | Empty `InprocServer32` under `{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}` | New Explorer menus |

Default scope is folder windows only. Toplevel scope adds visible windows that
have a caption or a thick frame. The desktop and taskbar classes are skipped.

System transparency has to be on, or the backdrop stays opaque. The plan says
so when that setting is off. The skill turns it on only through
`settings apply --transparency on`.

## Official releases and presets

`propose` looks for ExplorerBlurMica and Windhawk in the registry, including
uninstall entries and the registered DLL path, then in Program Files, a few
local application folders, and directories on PATH. `--root` adds another
folder. A copy in an arbitrary directory is found once it is registered or the
folder is passed in.

The download allowlist is `Maplespe/ExplorerBlurMica` asset `Release_x64.zip`
and `ramensoftware/windhawk` asset `windhawk_setup.exe`. The URL has to be
HTTPS on GitHub, the asset name has to match, and the sha256 from the GitHub
release API has to match the bytes. A zip is extracted only for
`ExplorerBlurMica.dll`, `config.ini` and `ReadMe.txt`. The DLL must be a
64-bit PE. `register.cmd` from the archive is not run. The Windhawk file is
launched as the official setup window, without a silent switch.

`plan-preset` shows the ini and the Windhawk changes without writing them.
With `--theme`, each variant canvas replaces the preset blend color and the
preset alpha stays. `apply-preset` writes that same plan. Windhawk values are
written only for a mod that is already installed. The tool does not compile a
mod and does not inject one. A mod marked all-windows, such as invisible
borders or Translucent Windows, changes more than Explorer. `restore --part hosts`
returns the previous configuration and the previous Windhawk values.

## When an external call is not enough

An in-process hook that runs after our call replaces the attribute. Status
treats these as conflicts for a new effect:

- ExplorerBlurMica registered as a folder extension, for Explorer scope.
- Translucent Windows enabled, for any backdrop.
- File Explorer Styler enabled, for Explorer scope.
- Invisible Window Borders enabled, when the plan also changes the border.

A disabled mod is not a conflict. `apply` stops until the user passes
`--force` or removes the owning extension. Restore is always allowed, because
it returns attributes to the system default. A hook can still paint over that
default on the next message.

`watch` is the external stand-in for "apply this again when a window appears".
It polls. It does not inject. It cannot see or edit the XAML tree.
