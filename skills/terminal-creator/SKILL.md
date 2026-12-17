---
name: terminal-creator
description: Create and preview Windows Terminal palettes, PowerShell prompts and new Oh My Posh themes. Apply, switch or restore a generated Oh My Posh theme in PowerShell on explicit request. Prepare Windows Terminal settings candidates.
---

# Terminal Creator

Use Python 3.10+ and the standard library. Replace S with the installed scripts
directory. Start from a theme.json or specify an accent and a short scheme name.
If the user requests a preview, build both variants and show the preferred one first.

## Choose the output

Skip questions already answered. For an open prompt request, use clickable
multiple choice when available. Offer native PowerShell, Oh My Posh or both.
For Oh My Posh, offer a two-line frame or a compact single line, then portable
labels or Nerd Font icons. Use a supplied screenshot to suggest defaults.
Use portable labels if the terminal font is unknown. Never change fonts silently.
Keep palette-only requests on the original build path. For a request to apply
or restore an existing build, go directly to the activation section.

```text
python S/terminal.py build --theme Design/theme.json --output Study/Terminal
python S/terminal.py check Study/Terminal
```

Without a profile, use `--name Harbor --accent "#58B5D9"`. The profile supplies
canvas, text, accent and preferred mode. Status hues stay recognizable for
monochrome profiles. Review the offline index.html on both backgrounds.
Check text, selection, cursor and both ANSI rows. These ratios describe solid
swatches. Translucency and terminal-specific rendering can change the result.

The schemes array belongs in the Windows Terminal settings root. Each
profile fragment contains only the colorScheme field. The independent
prompt files define a prompt function when dot-sourced. They do not edit
PowerShell startup files. A terminal without virtual terminal support uses
the plain prompt. Preview scripts only in a clean disposable session.

When specifically asked for a merged candidate, use an explicit local copy
of strict JSON, a unique profile name or GUID, and a fresh destination.

```text
python S/terminal.py candidate Study/Terminal --settings Input.json --profile PowerShell --mode dark --output Study/Candidate.json
```

Inspect the semantic diff. The only changes should be a new scheme when
needed and the target profile's colorScheme. JSON formatting may change.
Use standalone fragments for JSON with comments or duplicate keys.
Keep candidate files private because they contain the supplied settings.
For paired colorScheme values the candidate preserves the opposite mode.
Do not apply schemes or edit active profiles as part of generation.

## Create an Oh My Posh theme

Generate a new local theme from the design or a named accent. The frame places
the system and directory on the left, status and time on the right, and input
below. Compact keeps the directory and exit status. Both use a visible error
code. Each build needs a new folder. Use --prompt both to include the native
scripts as separate alternatives. Never load both prompts together.

```text
python S/terminal.py build --theme Design/theme.json --prompt oh-my-posh --layout frame --glyphs nerd --output Study/Prompt
python S/terminal.py build --name Harbor --accent "#458AC2" --prompt both --layout compact --glyphs portable --output Study/Harbor
python S/terminal.py check Study/Prompt
oh-my-posh print primary --shell pwsh --config Study/Prompt/dark.omp.json --terminal-width 100 --status 7 --plain
```

Share index.html and dark.omp.json / light.omp.json. The HTML simulates the
symbols and values. Check the real prompt with the installed executable when
available, for status 0 and a nonzero exit, in a trusted working directory.
Use only files just generated and verified. If Oh My Posh is unavailable,
provide the files and explain the missing runtime. Do not install it implicitly.

## Activate, switch or restore

Only act on an explicit application or restoration request. Resolve which
bundle, light or dark mode and host the user means. Offer clickable choices for
missing details. The mode stays fixed until switched. For a temporary trial,
start a clean disposable PowerShell and run the following inside it using the
verified local theme. Close that session to revert.

```powershell
oh-my-posh init pwsh --config (Resolve-Path Study/Prompt/dark.omp.json).Path | Invoke-Expression
```

For persistent activation, use scripts/manage_prompt.ps1 with the selected
host in a fresh process. Use powershell.exe instead of pwsh for Windows
PowerShell 5.1. Preview the action first. Check the displayed target against
the intended current user's console profile. Repeat with -Write only for an
authorized change. Never point -ProfilePath at another user's profile.

```powershell
pwsh -NoProfile -File S/manage_prompt.ps1 -Action Apply -Bundle Study/Prompt -Mode dark
pwsh -NoProfile -File S/manage_prompt.ps1 -Action Apply -Bundle Study/Prompt -Mode dark -Write
pwsh -NoProfile -File S/manage_prompt.ps1 -Action Restore
pwsh -NoProfile -File S/manage_prompt.ps1 -Action Restore -Write
```

Use Apply again to switch. A validated theme copy and private backups live in
terminal-creator beside the profile. Keep them out of shared bundles. The helper
parses the profile without running it, updates a single standard initialization
or adds one, and checks the installed renderer before writing the profile.
Restore returns to the original before switching, removing a profile only if
the helper created it and it remains unchanged. Stop on ambiguous initialization,
invalid syntax, missing backup or later edits. Never force a restore. Report
the affected host and path. Changes take effect in new sessions. Never reload
the user's profile to test it. Windows Terminal settings remain separate.
