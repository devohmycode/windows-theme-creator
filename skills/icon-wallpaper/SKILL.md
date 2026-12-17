---
name: icon-wallpaper
description: Create wallpapers inspired by local ICO or PNG icons. Use for desktop previews, guided design, comparing image providers or models, direct image APIs without connectors, and selecting favorites in an offline gallery. Supports Express, Guided and Comparative modes.
---

# Icon Wallpaper

Design a new scene from the user's artwork. Use the user's language in conversation. Keep project files, original images and local drawing code with the artwork, outside the skill. Keep this workflow independent of specific icon collections and providers.

## Identify the request

- For advice, inspection or a preview of an existing image, skip the creation questionnaire. For an existing session, read [session and gallery controls](references/comparison.md) and resume at the requested step.
- For creation or revision, retain explicit choices, including the subject, method, count and budget. Inspect the folder and discover the host's image tools, connected services, configured [direct APIs](references/api.md) and local execution using [provider checks](references/providers.md). Never infer capabilities from the agent's name or run a test generation.
- When Python is available, run `python S/api.py list` offline, including on hosts without connectors. On first creation or when a requested key is missing, show the user the absolute private configuration path reported by the command and name the variables to fill in locally. The default is `~/.config/icon-wallpaper/.env`, shared across installations for this user. Never read the private file into chat or ask for secrets. Leave the [.env.example](.env.example) template empty.
- Use the [adaptive questionnaire](references/questionnaire.md) before generating. Offer **Express**, **Guided** and **Comparative** when the mode is unresolved. Use the host's clickable choice tool, preferably `functions.request_user_input_async` in Codex. Ask only unresolved questions. Wait for submitted answers. Never interpret silence or a default as consent.

## Study the icons

Use Python 3.10+ and current Pillow. In examples, replace S with the installed skill's scripts directory. Use a fresh project folder and paths outside the icon collection's PNG gallery.

```bash
python S/wallpaper.py inspect ICON_FOLDER --output STUDY/samples.png
```

Look at the sheet and several originals. Identify repeated materials, edges, silhouettes, lighting and palette. Separate common features from individual app symbols. Use `--samples Name1 Name2` for specific stems. Check past wallpaper subjects locally to suggest fresh ideas. The helper reports the primary display's physical size on Windows when available. Resolve the actual screen and dimensions before finishing.

## Create and compare

1. Turn the answers into a brief following [scene design](references/generation.md). Follow [session and gallery controls](references/comparison.md) for all batches, even one image. Use a new session directory for each distinct scope. One output counts once across the entire selection.
2. Follow [budget and permissions](references/budget.md). Present the allocation, provider-specific estimates and reference policy before any billable operation. Never upload local files or incur a charge without the applicable permission.
3. Use the selected host tool, [direct API commands](references/api.md) or local drawing code for each authorized output. Direct API submission manages its own start and job ID. Save originals, record status and prepare clean display-sized copies. Keep unresolved jobs separate. Do not retry or switch services on failure.
4. For multiple proposals or a comparison, build the local HTML gallery, including available results after partial failure. Offer selection and follow-up actions from [comparison](references/comparison.md). For individual deliveries, show the desktop preview and link the clean file.

```bash
python S/wallpaper.py preview ICON_FOLDER RUN/clean.png --size 2560x1600 --side left --output RUN/desktop.png
```

Choose `left`, `right`, `both`, `top`, `balanced` or `none`. Omit the size check only when inspecting an intermediate image. Review actual labels when minimum white contrast falls below 4.5:1. Use `--shade RUN/adjusted.png` to save a separate adjusted copy if needed. Report actual methods, resizing, costs when known and any missing results. Preserve existing files and Windows settings. Applying a wallpaper requires a separate request.
