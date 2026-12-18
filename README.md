# ![Windows Theme Creator](assets/banner.webp)

Design a coordinated Windows desktop, lock screen, account picture and terminal.
The twelve [Agent Skills](https://agentskills.io) in `windows-theme-creator` work together or independently.

| Skill | Start with | What you get |
| --- | --- | --- |
| [`theme-designer`](skills/theme-designer/SKILL.md) | An icon collection, a reference image or a written description | A portable `theme.json` with light and dark variants and an offline interactive preview |
| [`theme-creator`](skills/theme-creator/SKILL.md) | A wallpaper, optional design profile and optional pointers | A Windows `.theme`, offline preview, checksums and a native `.themepack` on Windows |
| [`icon-creator`](skills/icon-creator/SKILL.md) | A folder, app, file type or drive and an idea for its emblem | A multi-size `.ico`, a preview sheet and an optional high-resolution PNG |
| [`icon-applier`](skills/icon-applier/SKILL.md) | A built `.ico` series and Desktop or Start Menu shortcuts | Combinable scope selection, an offline match preview, dry-run plan, and reversible apply and restore via `_source/assignments.json` |
| [`icon-wallpaper`](skills/icon-wallpaper/SKILL.md) | A local folder of ICO or PNG icons and your display dimensions | A wallpaper and desktop preview, or several proposals in an offline comparison gallery |
| [`cursor-creator`](skills/cursor-creator/SKILL.md) | Icons, a material or theme profile, or a built-in preset | A 17-role scheme with matching geometric motifs, textures, animated pointers and an offline gallery |
| [`lockscreen-creator`](skills/lockscreen-creator/SKILL.md) | A local scene and the subject to protect | Clean PNGs with separate previews of the clock and notifications |
| [`avatar-creator`](skills/avatar-creator/SKILL.md) | A portrait, illustration or icon | Account pictures and transparent circles at multiple sizes |
| [`terminal-creator`](skills/terminal-creator/SKILL.md) | A design profile or accent | Windows Terminal palettes, PowerShell prompts and new Oh My Posh themes with optional activation and restore |
| [`font-designer`](skills/font-designer/SKILL.md) | Icons, a design profile or a typographic brief | Local and web font search, an offline comparison gallery and reversible Windows Terminal and VS Code font settings |
| [`explorer-styler`](skills/explorer-styler/SKILL.md) | A design profile or a named Explorer material | A plan for blur, acrylic or mica, then an explicit apply and restore that stays outside `explorer.exe` |
| [`taskbar-styler`](skills/taskbar-styler/SKILL.md) | A design profile or plain taskbar request | A path choice (Windows settings, TranslucentTB, or two layers), an offline Desktop/Maximized preview, then explicit apply and restore |

## Install

Choose **one method per agent** to avoid duplicate skills. The plugins and
the standalone installer use the same twelve directories under [skills](skills/).
Installation does not apply a theme, change Windows settings or install fonts.

### Standalone skills with npx

Run these commands from the project where the skills should be available.
The first lists the skills. The second copies all twelve into both agents'
project directories. Remove either agent name to target just one.

```powershell
npx skills add devohmycode/windows-theme-creator --list
npx skills add devohmycode/windows-theme-creator --skill '*' --agent codex claude-code --copy -y
```

The repository is the source. Keep the wildcard quoted after `--skill` to
select all skills. For a single skill, replace `'*'` with its name, for
example `icon-wallpaper`. Omit `-y` for interactive review. Add `-g` for
user-wide installation. For a local checkout use `.` as the source from
the repository root.

### Claude Code plugin

In Claude Code, run the following command.

```text
/plugin install windows-theme-creator --marketplace devohmycode/windows-theme-creator
```

Or register the marketplace and install the plugin from a shell.

```powershell
claude plugin marketplace add devohmycode/windows-theme-creator
claude plugin install windows-theme-creator@devohmycode-themes
```

Use `/windows-theme-creator:theme-designer` in a new session to start a design.

### Codex plugin

```powershell
codex plugin marketplace add devohmycode/windows-theme-creator
codex plugin add windows-theme-creator@devohmycode-themes
```

Use `--ref v0.1.0` on the marketplace command to pin this version. Start a
new session and ask Codex to use the Windows Theme Creator plugin. Both
marketplaces also accept a local checkout path in place of the GitHub source.

### Runtime and manual installation

Use Windows, Python 3.10+ and Pillow for image workflows. Some skills use
additional dependencies such as Edge or Chrome for rendering, Blender for
3D artwork, or fonttools for typography. See each skill's instructions.
Provider credentials are optional and belong outside the installed plugin.

Copy the desired skill directories from [`skills/`](skills/) into your agent's skills directory.
For a project that uses `.agents/skills/`, keep each skill in its own folder.

```text
.agents/skills/
  theme-designer/
    SKILL.md
    ...
  theme-creator/
    SKILL.md
    ...
  icon-creator/
    SKILL.md
    ...
  icon-applier/
    SKILL.md
    ...
  icon-wallpaper/
    SKILL.md
    ...
  cursor-creator/
    SKILL.md
    ...
  lockscreen-creator/
    SKILL.md
    ...
  avatar-creator/
    SKILL.md
    ...
  terminal-creator/
    SKILL.md
    ...
  font-designer/
    SKILL.md
    ...
  explorer-styler/
    SKILL.md
    ...
  taskbar-styler/
    SKILL.md
    ...
```

Keep the scripts, assets and references alongside each manifest. You can also run the
command-line examples below directly from the repository root.

## Try the skills together

**1. Choose a design direction.** Start with artwork or describe the atmosphere you want.

> Use theme-designer with Icons/vitrail3d. Compare dark glass with amber trim and
> pale glass with silver trim. Show both light and dark variants before I choose.

Choose **Express** for an inferred design, **Guided** to refine materials, colors,
typography, movement and sound, or **Comparative** for several named alternatives.
The agent writes one [design profile](skills/theme-designer/references/profile.md)
per direction. The offline preview lets you compare variants, inspect colors and contrast,
and toggle a simulated clock and dock. It embeds local reference thumbnails.

The profile is a design brief, distinct from an installable Windows `.theme` file.
It leaves system settings unchanged. Ask the agent to read the chosen `theme.json` and
use its component descriptions when creating assets. The other skills can also start
without a profile.

**2. Design the icons.** Ask your agent to try a style on a few items before building a collection.

> Use icon-creator to preview icons for Music, Photos and Documents in the same stained-glass
> style. Give each a distinct color. Show them at desktop size before building the set.

**3. Create the wallpaper.** If you already have icons, you can start here. Point the agent to the
folder containing the icons you want to match.

> Use icon-wallpaper with the icons in Icons/vitrail3d. Create a 2560 x 1600 koi pond with
> translucent glass, dark seams and warm amber highlights. Leave the left side quiet for my
> shortcuts. Show me the clean wallpaper and a desktop preview.

**4. Compare pointers.** Express analyzes materials and repeated geometry locally.
Guided offers fidelity, shape, surface detail, motif source and ornament density.
Comparative shows alternatives together.

> Use cursor-creator in Comparative mode with my chosen theme.json. Compare modern
> and rounded pointers, show the click points and leave Windows settings unchanged.

> Use cursor-creator with Icons/vitrail3d. Compare the original palette with a
> textured surface on the same modern shape. Keep everything local.

> Use cursor-creator with Icons/artdeco3d-laque. Reconstruct the gold fans and
> diamond ornaments on the existing lacquer finish. Keep the fine pointers legible.
> Show the source icons, isolated motifs and both sets in one local preview.

> Use cursor-creator in Express mode with Icons/pcb. Detect recurring geometry
> even if the decorations move. Show the automatic result with source references
> and leave my current pointers in place.

**5. Package a theme.** Choose existing assets and a new output folder.

> Use theme-creator with my chosen theme.json, wallpaper and modern cursor folder.
> Build a portable Windows theme and verify the assets without applying it.

**6. Extend the design.** These optional exports stay separate from the Windows theme package.

> Use lockscreen-creator with my wallpaper. Keep the main subject clear of the clock
> and notification area at 16:10 and 16:9.

> Use avatar-creator to crop the subject into a square account picture. Check the
> circular mask at 32 px before delivering the whole set.

> Use terminal-creator with my design profile. Compare the light and dark palettes
> and prepare optional PowerShell prompts without editing my settings.

> Use font-designer to compare three type pairings for my icons. Include
> installed families and open web fonts. Check the symbols in my prompt.

> Use explorer-styler to plan a mica File Explorer backdrop from my theme.
> Leave the windows unchanged until I ask to apply it.

> Use taskbar-styler with my design profile to choose a taskbar path and preview
> Desktop and Maximized states before changing any settings.

> Use icon-applier with Icons/vitrail3d to preview matches and choose whether to apply
> the series to Desktop shortcuts, Start Menu shortcuts, or both.

### Choose a wallpaper mode

| Mode | What you choose | Example request |
| --- | --- | --- |
| **Express** | Pick the method. The agent fills in missing design and quality settings for one image by default. | "Use icon-wallpaper in Express mode with Icons/vitrail3d. Surprise me." |
| **Guided** | Choose a subject, fidelity to the icons, mood, palette, shortcut placement, methods, quantity and quality. | "Guide me through a nature scene for Icons/vitrail3d. I want three variations." |
| **Comparative** | Compare providers, models or creative variations. The default keeps the same artistic prompt. | "Compare Runway and Higgsfield on the same glass heron scene. Make four images in total." |

When the mode is open, the agent offers a clickable choice in your language. The
[questionnaire](skills/icon-wallpaper/references/questionnaire.md) skips details already
given and adapts subject ideas to your icons. You can combine providers in Guided or
Comparative mode, or request a specific combination directly.

### Select tools and review the budget

The agent checks the image tools, connected services and local execution available in
your session. It offers the available methods as clickable choices when the host supports
them. If local code is the only option, the agent uses it directly.

| Method | How it works |
| --- | --- |
| Built-in image tool | Choose an image generator exposed by your host, such as GPT Image or Gemini's Nano Banana. |
| External service | Choose a connected provider such as ElevenLabs, Runway or Higgsfield, then pick a compatible model or let the agent select one within that service. |
| Direct API | Use your own API key for OpenAI, Google Gemini, Runway, Higgsfield or ElevenLabs without a plugin or connector. |
| Local code | The agent creates the scene locally and keeps the source with the wallpaper. |

You can use a connected image service even when your agent has no built-in image generator.
The same model may be available through several providers with different credit costs.
The image count is the **total across all selected models**. Four images across two
models gives two each by default. For an uneven split the first selections get the extra
images. You can change this allocation before generation. Choose finished images,
drafts followed by selected finals, verified included usage or a spending cap per service.

The agent starts with a text description. It asks before sharing references or spending
credits. Estimates stay separate by provider and unit. Unknown prices are flagged.
The [budget rules](skills/icon-wallpaper/references/budget.md) and
[provider checks](skills/icon-wallpaper/references/providers.md) apply to each submission.
The agent never silently switches providers or retries an uncertain job.

### Use an API key without a connector

The optional [direct API client](skills/icon-wallpaper/references/api.md) needs Python
3.10+ and Pillow. On first provider discovery the skill creates a private configuration
from [`.env.example`](skills/icon-wallpaper/.env.example) and prints its location.
All projects and agents running under the same user account share this file. It stays
outside the installed skill so reinstalling or updating the skill preserves your keys.

| Platform | Private configuration |
| --- | --- |
| Windows | `%USERPROFILE%\.config\icon-wallpaper\.env` |
| macOS and Linux | `~/.config/icon-wallpaper/.env` |

To initialize it manually or check which keys are present from a repository checkout, run

```powershell
python skills/icon-wallpaper/scripts/api.py list
```

For a project installation, run `python .agents/skills/icon-wallpaper/scripts/api.py list`.
Edit only the private file shown by the command. Leave unused variables blank. The script
never overwrites an existing file. Environment variables take precedence. For a separate
account, use `--env-file PATH` to select an existing private file instead of the shared one.

**Upgrading from a skill-local .env**. Before updating, transfer the desired values
privately to the shared file. The client no longer loads files inside the installation
automatically. Never paste credentials into chat or edit the distributed template.

The offline check lists supported presets and key presence. It cannot verify entitlement,
credit balance or pricing. Direct API charges may differ from connector charges.
Only text prompts are supported. The agent previews each request offline, obtains
approval and records the submission before retrieving the original image.

> Use icon-wallpaper in Comparative mode. Compare Runway API and Gemini API on the
> same sunset scene, two images total. Show me the requests and costs before submitting.

### Compare the results

For several proposals the agent creates a local HTML gallery. Open any image at 1:1 or
choose two and drag the A/B divider. Toggle your real icons, optional shading and a pink
overlay marking areas where white label contrast falls below 4.5:1. Compare model names,
source dimensions and costs. Clean PNG downloads exclude the preview layers.

Mark favorites and use **Export favorites** to give the agent a selection file, or
reply with image numbers. Keep all proposals, finalize favorites, request variations or
change the subject or model. New billable work needs its own approval.

Creating previews leaves Windows settings unchanged. To apply an icon, name the target and
review the proposed change. The skill records the original settings in
`_source/assignments.json` for restoration. Applying a wallpaper is a separate action.

## Command-line examples

Use Python 3.10+ and a current version of Pillow. The default icon workflow on Windows 10
or 11 also uses Edge or Chrome for SVG rendering. See the [icon setup guide](skills/icon-creator/references/setup.md)
for PowerShell, optional tools and 3D requirements.

### Preview a design profile

Try the [sample brief](skills/theme-designer/assets/brief.json) without external assets.
Use a new output directory for each run.

```powershell
python skills/theme-designer/scripts/design.py build skills/theme-designer/assets/brief.json --output Study/Harbor
python skills/theme-designer/scripts/design.py check Study/Harbor/theme.json
```

Open `Study/Harbor/index.html`. To base a design on your own art, copy the brief,
adapt its creative fields and pass `--source Icons` or `--source reference.png` to build.
Omit the brief's palette and accent to derive them from the image. An optional
`--wallpaper scene.png` supplies the backdrop for preview only. Multiple brief paths
produce a shared comparison and numbered folders. The [JSON schema](skills/theme-designer/assets/theme.schema.json)
is bundled with the skill for standalone installation.

### Preview and apply a desktop icon series

On Windows with Python, Tk, Pillow and PowerShell 7, open the desktop window
from the repository root. Replace `Icons` with your collection directory.

```powershell
python skills/icon-creator/scripts/desktop_series.py --root Icons
```

Compare styles on the current wallpaper in a simulated grid, adjust individual
matches, review changes and restore original icons. Optional background sync
matches new personal shortcuts until sign-out. See the
[desktop guide](skills/icon-creator/references/windows-targets.md#desktop-series).

### Build a first icon

Run this example with a fresh `Icons` folder. The bundled Text emblem needs no downloads.

```powershell
python skills/icon-creator/scripts/folder_icons.py --root Icons Text --emblem text --color "#3E63DD" --shape file --style flat --png
```

This creates `Icons/Text.ico` with sizes from 16 to 256 px, a 512 px copy at
`Icons/PNG/Text.png` and a preview at `Icons/_source/Text/preview.png`.

### Compare Windows pointers

Use the theme profile created above for color coordination.
The [cursor skill](skills/cursor-creator/SKILL.md) bundles its renderer and works
on its own with Python, Pillow and Edge or Chrome. An optional resvg-py backend
is also available. The profile supplies colors. Select the silhouette separately.

```text
python skills/cursor-creator/scripts/cursors.py plan --root Study --theme Study/Harbor/theme.json --form modern,rounded --json
python skills/cursor-creator/scripts/cursors.py build --root Study --theme Study/Harbor/theme.json --form modern,rounded
python skills/cursor-creator/scripts/cursors.py preview --root Study --theme Study/Harbor/theme.json --form modern,rounded --output Study/pointers.html
python skills/cursor-creator/scripts/cursors.py check --root Study --theme Study/Harbor/theme.json --form modern,rounded
```

Open `Study/pointers.html` to change the background, zoom, pause motion and inspect
hotspots. Each set includes 15 static `.cur` files, two animated `.ani` files and
`install.inf`. On Windows replace `check` with `verify` to test native decoding too.
These commands leave Windows settings unchanged. For activation and restoration,
follow the [Windows settings guide](skills/cursor-creator/SKILL.md#windows-settings).

### Match the material of an icon collection

With `--icons`, the default local workflow samples the collection, extracts small
texture patches and combines them with patterns, bevels, lighting and shadows.
Flat art without usable texture samples falls back to procedural shading.
One renderer adapts detail to the size and silhouette of each pointer.
The [material profile](skills/cursor-creator/assets/material.schema.json) stores
the palette, surface controls and luminance tiles for reuse without the icons.

```text
python skills/cursor-creator/scripts/cursors.py analyze --icons Icons/vitrail3d --output Study/material.json
python skills/cursor-creator/scripts/cursors.py plan --material Study/material.json --root Study --json
python skills/cursor-creator/scripts/cursors.py build --material Study/material.json --root Study
python skills/cursor-creator/scripts/cursors.py preview --material Study/material.json --root Study --output Study/materials.html
python skills/cursor-creator/scripts/cursors.py verify --material Study/material.json --root Study
```

Use an existing collection in place of `Icons/vitrail3d`. On other platforms use
`check` for offline validation. Select `--method palette` with `--icons` for the
original color-only workflow, or compare `procedural`, `extract` and `hybrid`.
Use `--detail subtle`, `balanced` or `rich` for material sets. A single texture
or a 2 x 2 atlas can come from a local file or an optional image provider.
The [material guide](skills/cursor-creator/references/materials.md) covers
visual adjustments, offline comparisons and optional image generation.

### Prepare a lock screen and account picture

The [lock screen](skills/lockscreen-creator/SKILL.md) and
[avatar](skills/avatar-creator/SKILL.md) tools use normalized subject bounds.
Measure left, top, right and bottom from the upright image's top left.
Replace the example bounds with the subject in your artwork. Optionally add
`--theme Study/Harbor/theme.json` for preview and background colors.

```text
python skills/lockscreen-creator/scripts/lockscreen.py plan --source Scene.png --subject 0.64,0.25,0.80,0.83 --output Study/Lock
python skills/lockscreen-creator/scripts/lockscreen.py build --source Scene.png --subject 0.64,0.25,0.80,0.83 --output Study/Lock
python skills/lockscreen-creator/scripts/lockscreen.py check Study/Lock
python skills/avatar-creator/scripts/avatar.py build --source Scene.png --subject 0.64,0.25,0.73,0.44 --output Study/Avatar
python skills/avatar-creator/scripts/avatar.py check Study/Avatar
```

Open each output's `index.html`. The lock screen preview can toggle simulated
overlays and safe areas. Check actual device layouts separately. The avatar
gallery shows the square and circular crops on light and dark backgrounds.
The default sizes range from 32 to 448 px. Both tools leave account settings alone.

### Preview Windows Terminal colors and create prompts

The [terminal skill](skills/terminal-creator/SKILL.md) uses Python's standard
library. Omit the design profile to start from a name and a hex accent.

```text
python skills/terminal-creator/scripts/terminal.py build --theme Study/Harbor/theme.json --output Study/Terminal
python skills/terminal-creator/scripts/terminal.py check Study/Terminal
python skills/terminal-creator/scripts/terminal.py candidate Study/Terminal --settings Input.json --profile PowerShell --mode dark --output Study/Candidate.json
```

The offline preview displays normal and bright ANSI colors, selections and
the cursor. The optional last command reads a strict JSON settings copy and
writes a separate candidate for one named profile or GUID. It preserves
other entries and refuses name conflicts. For commented JSON use the separate
scheme and profile fragments. Prompt scripts only take effect when loaded.
For paired light and dark settings, selecting one mode keeps the other.

#### Create and activate an Oh My Posh theme

> Create a new framed Oh My Posh theme from my design. Show the light and
> dark versions with Nerd Font symbols and preview a failed command.

```powershell
python skills/terminal-creator/scripts/terminal.py build --theme Study/Harbor/theme.json --prompt oh-my-posh --layout frame --glyphs nerd --output Study/Prompt
python skills/terminal-creator/scripts/terminal.py check Study/Prompt
```

Open `Study/Prompt/index.html` to compare the two themes. Use `--layout compact`
for a single line, `--glyphs portable` for text labels or `--prompt both` to
also export native PowerShell prompts. The generated `dark.omp.json` and
`light.omp.json` work independently of Windows Terminal settings.

With Oh My Posh installed, use the following commands separately. The first
previews the target. Add `-Write` only when you want to change the current
user's PowerShell console profile. Replace `pwsh` with `powershell.exe` to
target Windows PowerShell 5.1. Choose one host and one mode at a time.

```powershell
pwsh -NoProfile -File skills/terminal-creator/scripts/manage_prompt.ps1 -Action Apply -Bundle Study/Prompt -Mode dark
pwsh -NoProfile -File skills/terminal-creator/scripts/manage_prompt.ps1 -Action Apply -Bundle Study/Prompt -Mode dark -Write
```

Open a new session to see the result. Repeat Apply to switch themes. The
helper verifies the generated bundle and tests the installed renderer before
editing the profile. It keeps a local theme copy and private backups under
`terminal-creator` beside the profile. Keep that folder private. To return to
the original profile, preview Restore and then authorize the write.

```powershell
pwsh -NoProfile -File skills/terminal-creator/scripts/manage_prompt.ps1 -Action Restore
pwsh -NoProfile -File skills/terminal-creator/scripts/manage_prompt.ps1 -Action Restore -Write
```

Custom or ambiguous initializers require manual review. Restore stops if the
profile was edited after activation or the backup no longer matches.

### Compare fonts and apply a selection

The [font skill](skills/font-designer/SKILL.md) reads Windows font files to
check family names, sample character widths, French accents and the symbols
used by the framed Oh My Posh prompt. Use `uv run --script` for isolated
dependencies, or Python 3.10+ with Pillow, fonttools and brotli installed.

```powershell
uv run --script skills/font-designer/scripts/fonts.py search --category monospace --prompt
uv run --script skills/font-designer/scripts/fonts.py search --source google --query Lora
uv run --script skills/font-designer/scripts/fonts.py search --source nerd --query JetBrains
uv run --script skills/font-designer/scripts/fonts.py build --icons Icons --name Harbor --web Lora --set Editorial Lora Georgia Consolas --set Local Georgia "Segoe UI" Consolas --output Study/Typography
uv run --script skills/font-designer/scripts/fonts.py check Study/Typography
```

Each `--set` takes a label, a display family, a text family and a fixed-width
terminal family. Use the exact names returned by search. Add `--theme` for a
design profile. Omit `--web` for a fully local study. Web search uses public
Google Fonts metadata and Nerd Fonts release names without an API key.
Only explicitly selected Google Fonts with verified OFL files are downloaded
for the gallery. Nerd Fonts releases are for discovery only.

Open `index.html` to compare light and dark previews, change the sample and
scale, then select a pairing and save the choice as JSON. The full study is
in `typography.json`. Keep the thumbnails private and retain bundled licenses.
The gallery never installs fonts or edits settings.

#### Preview a change, apply it and undo it

Use the exact application settings file and a new private backup directory.
The examples below are dry runs. Repeat a command with `--write` to perform it.

```powershell
uv run --script skills/font-designer/scripts/fonts.py apply Study/Typography --family Consolas --app terminal --profile PowerShell --settings WT/settings.json --backup Private/wt
uv run --script skills/font-designer/scripts/fonts.py restore --settings WT/settings.json --backup Private/wt
```

For VS Code use `--app vscode-editor` or `--app vscode-terminal` without
`--profile`. Only installed fixed-width families can be applied. Changes
preserve JSON comments, other settings and profiles. Restore in reverse order.
The helper stops if the settings or backup changed. Oh My Posh uses the host
font. PowerShell startup files and the Windows interface font are untouched.

Separately, `install Study/Typography --family Lora` and
`uninstall Study/Typography --family Lora` preview a current-user font
registration or removal. Use the same script and `--write` rule. Installation
checks the selected file against its online source again. Removal requires
the original bundle and a matching registration and font file. Restore any
dependent settings first.

### Plan an Explorer material

The [Explorer skill](skills/explorer-styler/SKILL.md) reads open folder windows
and the current personalization settings. `plan` and `status` do not change
them. Blur, acrylic, mica, border and caption color are compositor attributes
applied to window handles from this process. Address-bar and WinUI surfaces
stay under Explorer's own painting.

```text
python skills/explorer-styler/scripts/explorer_style.py propose
python skills/explorer-styler/scripts/explorer_style.py status
python skills/explorer-styler/scripts/explorer_style.py plan --effect mica --theme Study/Harbor/theme.json
python skills/explorer-styler/scripts/explorer_style.py draft-ini --effect acrylic --theme Study/Harbor/theme.json --output Study/config.ini
```

`propose` finds ExplorerBlurMica and Windhawk even when their folders are not
the default ones, then returns install and preset choices. A download is
limited to the official GitHub release, and its published sha256 is checked
before install. `propose --preview` writes an offline comparison, with the installed look first and the theme recommendation marked.
`plan-preset` shows the change, including colors taken from a design profile.
`apply-preset` writes that plan only after an explicit choice. If the install
directory is not writable, it stops before changing Windhawk.

Apply and restore are separate explicit commands. They stop when ExplorerBlurMica
or an enabled Windhawk mod already owns the same pixels, unless `--force` is
requested. The state file remembers only the values this tool changed.
`draft-ini` writes a configuration file and does not register a DLL.

### Plan and preview taskbar styling

The [taskbar skill](skills/taskbar-styler/SKILL.md) detects TranslucentTB (Microsoft Store
or portable) and Windhawk (`windows-11-taskbar-styler`), then offers Windows settings only,
TranslucentTB only, two layers (Windows settings plus one material host), or an agent
decision rule. `propose`, `plan`, and `preview` run without Windows and write no settings.

```text
python skills/taskbar-styler/scripts/taskbar_style.py propose --theme Study/Harbor/theme.json
python skills/taskbar-styler/scripts/taskbar_style.py plan --path two-layers --preset tinted-acrylic --theme Study/Harbor/theme.json --output Study/Taskbar
python skills/taskbar-styler/scripts/taskbar_style.py preview --plan Study/Taskbar/plan.json --output Study/Taskbar
python skills/taskbar-styler/scripts/taskbar_style.py status
```

Open `Study/Taskbar/index.html` to compare the Desktop and Maximized taskbar states before
applying with `apply --plan Study/Taskbar/plan.json --yes --state Study/taskbar-style.json`.
`restore --state Study/taskbar-style.json` puts back every recorded registry value,
`settings.json`, and Windhawk setting without restarting `explorer.exe`.

### Apply an icon series to app shortcuts

The [icon applier skill](skills/icon-applier/SKILL.md) matches a built `.ico` series
against Desktop and Start Menu shortcuts (`.lnk` and `.url`), lets the user combine
scopes before writing, previews matches offline, and records every change in
`_source/assignments.json` for rollback. Executable (`.exe`) binaries are never modified.

```text
python skills/icon-applier/scripts/apply_app_icons.py propose --root Icons --preview Study/icon-applier-preview.html
python skills/icon-applier/scripts/apply_app_icons.py plan --root Icons --style vitrail3d --targets desktop,start-menu
python skills/icon-applier/scripts/apply_app_icons.py apply --root Icons --style vitrail3d --targets desktop,start-menu --yes
python skills/icon-applier/scripts/apply_app_icons.py status --root Icons
python skills/icon-applier/scripts/apply_app_icons.py restore --root Icons --targets desktop --yes
```

Shared shortcuts under Public Desktop or `ProgramData` require administrator rights:
`plan` and `apply` leave them untouched when not elevated and print the elevated command
for the user to run if desired.

### Package a Windows theme

The [theme builder](skills/theme-creator/SKILL.md) accepts an existing PNG, JPEG
or BMP wallpaper. Supply a profile for the name, variant and accent, or pass
`--name`, `--mode` and `--accent`. Omit `--cursors` for a wallpaper-only theme.

```text
python skills/theme-creator/scripts/theme.py plan --theme Study/Harbor/theme.json --wallpaper Scene.png --cursors Pointers --output Study/Bundle
python skills/theme-creator/scripts/theme.py build --theme Study/Harbor/theme.json --wallpaper Scene.png --cursors Pointers --output Study/Bundle
python skills/theme-creator/scripts/theme.py check Study/Bundle
```

On Windows, MakeCab builds the package and Expand verifies its contents in a
fresh directory. For a loose folder only, including on other systems, add
`--folder-only` to plan and build. Open `index.html` to inspect the wallpaper and
settings safely. Opening `Desktop.themepack` or `Desktop.theme` may change Windows
settings. The builder never opens them. Keep relative files together.

### Reconstruct geometric motifs

The local detector looks for two-dimensional point arrays across up to 16 icons.
It measures two independent directions, spacing, cell shape and coverage, and
distinguishes bright and dim cells when the contrast supports two groups.
For example, run `python skills/cursor-creator/scripts/cursors.py patterns --icons Icons/dotmatrix`.
Inspect `evidence.lattice` and the reference panel in the gallery. The editable
`pointLattice` primitive fits the active pattern to the pointer silhouette,
reducing density at small sizes. Estimated dimensions describe the source.
Partly hidden cells or heavy blur can cause missed or doubled periods.

When no point array qualifies, the detector looks for shared edges, converging
rays and ruled grids across up to eight icons. Otherwise it compares local
geometry in up to 16 icons. The graph pass recognizes bent strokes, connections
to rings or discs, and equally spaced groups of rectangles or round marks. It
matches shapes across changes of position, orientation and color using Pillow
and Python. All collections share the same detector and
[JSON vocabulary](skills/cursor-creator/references/patterns.md).
The renderer fits lines, curves, polygons and repeated shapes to each silhouette.
It simplifies small details and preserves the original click points. The optional
`motifs` and `ornament` fields travel with the saved material.

For an existing collection and an earlier material, inspect the evidence first.
The example assumes the collection has a recurring radial or grid pattern.

```text
python skills/cursor-creator/scripts/cursors.py patterns --icons Icons/artdeco3d-laque --output Study/rays.json
python skills/cursor-creator/scripts/cursors.py plan --material Study/material.json --motifs Study/rays.json --root Study --json
python skills/cursor-creator/scripts/cursors.py build --material Study/material.json --motifs Study/rays.json --root Study
python skills/cursor-creator/scripts/cursors.py preview --material Study/material.json --motifs Study/rays.json --root Study --references Icons/artdeco3d-laque --output Study/patterns.html
python skills/cursor-creator/scripts/cursors.py verify --material Study/material.json --motifs Study/rays.json --root Study
```

Use the collection's own `material.json` in place of `Study/material.json`.
With `--icons`, motif detection is automatic for material builds. Use
`--motifs none` for the previous surface alone, `--motifs extract` for a shared
contour stencil or `--motifs FILE` for a [custom composition](skills/cursor-creator/assets/pattern.schema.json).
If detection is inconclusive, automatic mode keeps the surface alone.
Patterned sets have a separate folder. Compare actual set paths with
`preview --folders ORIGINAL NEW --references Icons/artdeco3d-laque --output Study/compare.html`.
The optional reference strip embeds thumbnails in the HTML.

#### Test moving decorations

Use a fresh output root to keep earlier sets. This example starts with the icon
files alone. The saved material preserves the inferred colors, textures and
vector layers so the remaining commands can reuse it without reanalysis.

```text
python skills/cursor-creator/scripts/cursors.py patterns --icons Icons/pcb
python skills/cursor-creator/scripts/cursors.py analyze --icons Icons/pcb --output Study/auto.json
python skills/cursor-creator/scripts/cursors.py plan --material Study/auto.json --form modern --root Study/Auto
python skills/cursor-creator/scripts/cursors.py build --material Study/auto.json --form modern --root Study/Auto
python skills/cursor-creator/scripts/cursors.py preview --material Study/auto.json --form modern --root Study/Auto --references Icons/pcb --output Study/auto.html
python skills/cursor-creator/scripts/cursors.py verify --material Study/auto.json --form modern --root Study/Auto
```

In the graph results, support counts matching images once per candidate.
Only high confidence candidates can generate layers automatically. Medium
confidence suggests a visual review. With no strong match, the surface stays
plain. Scores are heuristic and partial or blurred shapes may be missed.
The offline gallery recomputes reference geometry and shows example shapes,
support and confidence separately from the rendered cursors. Use `check`
instead of `verify` outside Windows.

### Inspect icons and preview a wallpaper

The [wallpaper helper](skills/icon-wallpaper/scripts/wallpaper.py) samples artwork and
checks a finished image. The agent handles the creative step between these commands.

```powershell
python skills/icon-wallpaper/scripts/wallpaper.py inspect Icons --output Study/samples.png
```

Open `Study/samples.png` to see the icons and their most frequent colors. Once you have a
wallpaper, substitute its path and actual display dimensions in the next command.

```powershell
python skills/icon-wallpaper/scripts/wallpaper.py preview Icons Study/background.png --size 2560x1600 --output Study/desktop.png
```

The preview checks the image dimensions and reports white-label contrast on the icon side.
Use `--side left`, `right`, `both`, `top`, `balanced` or `none` for shortcut placement.
Use `--shade Study/adjusted.png` to save a separate copy darkened if needed.
Choose fresh output filenames for each run.

### Resume a session or rebuild the gallery

The agent uses your host's generation tools, direct APIs or local scene code. The session
and gallery helpers track allocation, prompts, job IDs, files and costs in a local
`session.json`. These two helpers work offline without API keys. For a session in `Study/Run`,
use a fresh gallery directory and keep the exported HTML and PNGs together.

```powershell
python skills/icon-wallpaper/scripts/session.py show Study/Run
python skills/icon-wallpaper/scripts/gallery.py Study/Run Icons --output Study/Review
```

Open `Study/Review/index.html`. See the [brief and command examples](skills/icon-wallpaper/references/comparison.md)
and [scene design guide](skills/icon-wallpaper/references/generation.md) for the full workflow.

## Icon style gallery

The catalog contains 50 renderers and seven presets. The first gallery shows the five new glass panels with and without lacquer. Each label is a `--style` key.
Explore [Atelier](skills/icon-creator/references/atelier.md),
[Material Lab](skills/icon-creator/references/material-lab.md),
[Eclat glass panels](skills/icon-creator/references/eclat.md) and
[optical finishes](skills/icon-creator/references/finishes.md).

```powershell
python skills/icon-creator/scripts/folder_icons.py --styles --json
python skills/icon-creator/scripts/folder_icons.py --effects --json
```

[![Text in ten glass and lacquer variants](skills/icon-creator/assets/previews/glass-text.png)](skills/icon-creator/assets/previews/glass-text.png)

[![Text emblem in the other 47 icon styles and presets](skills/icon-creator/assets/previews/styles-text.png)](skills/icon-creator/assets/previews/styles-text.png)

## License

[MIT](LICENSE). The icon skill asks before downloading third-party logos or themes.
Those assets retain their own licenses and credits.
