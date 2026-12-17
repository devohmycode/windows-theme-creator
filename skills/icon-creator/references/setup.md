# Setup

What the icon, cursor and wallpaper skills need, how `doctor.ps1` checks it, and the steps only
the user can take. With `S` the skill's `scripts` folder:

```
powershell -NoProfile -ExecutionPolicy Bypass -File $S/doctor.ps1 [-Feature build|mono|3d|apply|cursors|wallpapers|all] [-Json]
powershell -NoProfile -ExecutionPolicy Bypass -File $S/doctor.ps1 -Feature mono -Install vtracer
```

`doctor.ps1` runs on Windows PowerShell 5.1 (always present) and PowerShell 7, since Python may be
the thing that is missing. It installs nothing unless `-Install` names the components (or
`missing`: every required component that is not OK): ask the user first, and say what will be
installed and from where. After installing it checks again. Exit code 0 when every component
required for `-Feature` is OK, 1 otherwise.

## Requirements per feature

| Component | build | mono | 3d | apply | cursors | wallpapers |
|---|---|---|---|---|---|---|
| Python 3.10+ (`py` or `python`) | required | required | required | | required | required |
| Pillow | required | required | required | | required | required |
| resvg (`resvg-py`) | optional | optional | optional | | optional | optional |
| vtracer | | required | | | | |
| Microsoft Edge or Google Chrome | required | required | required | | required | required |
| PowerShell 7 (`pwsh`) | | | | required | required | required |
| Blender 4.2+ | | | required | | | |

`-Feature all` requires every row. winget, Node.js and the execution policy are never required:
they are reported so that the fixes can be run.

## What doctor checks

| Name | Check | Fix it proposes |
|---|---|---|
| `winget` | `winget --version` | Manual: install App Installer from the Microsoft Store (`ms-windows-store://pdp/?productid=9NBLGGH4NNS1`) or https://aka.ms/getwinget, then open a new terminal |
| `python` | runs `py` (also `%LOCALAPPDATA%\Programs\Python\Launcher\py.exe`), then `python` from PATH; version, `sys.executable` | `winget install -e --id Python.Python.3.13 --scope user`; then a new terminal |
| `python-alias` (WARN) | `python` resolves to `%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe` and does not run: the App Execution Alias that opens the Store; or `python` is not on PATH while `py` works | Use `py`, or Settings > Apps > Advanced app settings > App execution aliases: turn off "App Installer python.exe" and "python3.exe" |
| `pillow` | `import PIL` in the interpreter above (the one `py` starts) | `py -m pip install --user pillow` |
| `resvg` | `import resvg_py` in the same interpreter (optional Rust SVG renderer, used only with `ICON_CREATOR_RENDERER=resvg` or `--renderer resvg`) | `py -m pip install --user resvg-py` (MIT/Apache-2.0, ~1.2 MB, prebuilt wheels) |
| `vtracer` | `import vtracer` in the same interpreter | `py -m pip install --user vtracer` (MIT/Apache-2.0, about 1 MB, prebuilt wheels) |
| `browser` | `ICON_CREATOR_BROWSER`, else Edge (`Program Files (x86)` then `Program Files`), else Chrome (machine, then per user), else `msedge`/`chrome` on PATH | `winget install -e --id Microsoft.Edge`; Edge ships with Windows |
| `pwsh` | `pwsh` on PATH or `Program Files\PowerShell\7`; version asked from pwsh itself (the Store edition has no file version) | `winget install -e --id Microsoft.PowerShell`; then a new terminal |
| `blender` | `BLENDER`, else the newest `C:\Program Files\Blender Foundation\*\blender.exe` (the order `emblem_3d.py` uses); file version, else the folder name | `winget install -e --id BlenderFoundation.Blender` (about 400 MB) |
| `node` | `node -v` >= 22.20; only for `npx skills add` / `npx skills update` | `winget install -e --id OpenJS.NodeJS.LTS` |
| `execution-policy` (WARN) | effective policy of `powershell` and `pwsh` (scopes MachinePolicy, UserPolicy, CurrentUser, LocalMachine; the Process scope is ignored); the Internet mark (`Zone.Identifier`) on the skills' `.ps1` files | Start scripts with `-ExecutionPolicy Bypass`, or `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once in each host; marked files: `Get-ChildItem -LiteralPath <skills folder> -Recurse \| Unblock-File` |

`-Json` prints an array of `{name, status, required, version, detail, fix, manual}`; `status` is
`OK`, `MISSING` (required and absent or too old), `OPTIONAL-MISSING` or `WARN` (present, but in
the way; never required). `detail` says which interpreter the scripts should use
(`run scripts with 'py' (...python.exe)`): use that command wherever the skill writes `python`.

## Manual steps

- **New terminal after an install.** winget and the Python installer change PATH for new
  processes only. `doctor.ps1 -Install` refreshes PATH in its own session to check again, but the
  agent's shell may still not see `py`, `pwsh` or `node`: open a new terminal (or restart the
  agent's session) if a command is still "not recognized".
- **The Python Store alias.** On a fresh Windows, `python` opens the Microsoft Store instead of
  running anything. Use `py`, or turn the alias off (Settings > Apps > Advanced app settings >
  App execution aliases).
- **No winget.** Windows 10 before 1809, some LTSC editions and some managed PCs lack App
  Installer. Install it from the Store or https://aka.ms/getwinget, or download each program from
  its own site: python.org (keep "py launcher" checked), blender.org, the PowerShell MSI on GitHub
  (https://aka.ms/powershell-release?tag=stable), nodejs.org.
- **Execution policy.** `Restricted` (the Windows PowerShell default on Windows client editions)
  and `AllSigned` block `-File` scripts; start them with `-ExecutionPolicy Bypass`, which changes
  nothing on the PC. A policy set by Group Policy wins over `Set-ExecutionPolicy`: only
  `-ExecutionPolicy Bypass` works then, if the policy allows it at all.
- **Downloaded ZIP.** Scripts extracted from a ZIP downloaded with a browser carry the Internet
  mark, which `RemoteSigned` blocks. `Unblock-File` (the command doctor prints) removes it.
- **Pillow or vtracer in another Python.** pip installs into the interpreter that runs it. If the
  scripts are run with `python` but doctor checked `py` (or the reverse) and they differ, install
  with the command the scripts use, or always use the one doctor names.
- **Blender elsewhere.** A portable or Steam Blender is not found automatically: set the `BLENDER`
  environment variable to its `blender.exe`.
- **Another Chromium browser.** Set `ICON_CREATOR_BROWSER` to its executable (Brave, Vivaldi,
  Chromium) when neither Edge nor Chrome is installed.

## The user's environment

`environment.py` reads what icons will be judged against: theme, accent color, wallpaper of each
screen, displays and scale, desktop icon and pointer sizes. It runs `env_probe.ps1` (read-only;
`pwsh`, else `powershell`) and analyzes each wallpaper with Pillow.

```
python $S/environment.py [--root <icons folder>] [--json] [--no-save]
```

It writes `<root>/_source/environment.json` (unless `--no-save`) and prints a summary such as:

```
Theme: apps dark, system dark; accent #5A361B (automatic); transparency on
Background: picture, position fill, solid color #000000
Screen 1 (primary): 2560x1440 at 0,0, 100 %; wallpaper C:\...\wallpaper.jpg
  dominant: #EAB588 52 %, #CE9783 18 %, #D7C7B9 17 %, #A68474 13 %
  icon area (76 px wide column): #E0B18F, luminance 0.493 (light; 10-90 % 0.409-0.588)
Desktop icons 48 px, pointer 32 px
Backgrounds to judge icons on: #E0B18F, #191919
```

Other scripts call `environment.backgrounds()` (the `--bg` list of `ico_tool.py board` and the
preview sheets) and `environment.accent()`. Run it again after the user changes wallpaper, theme
or screens: the saved file is not refreshed on its own. A slideshow or Windows Spotlight changes
the picture often; the analysis describes the current one only, so judge icons on its colors and
on the theme's File Explorer background, and say so.
