---
name: theme-designer
description: Design a coordinated Windows visual and sound identity from icons, a reference image or a written brief. Create or refine a reusable theme.json, compare art directions, preview light and dark variants and check interface contrast. Use for design choices across components. For a single icon, wallpaper or Windows settings change use the corresponding specialist.
---

# Theme Designer

Translate a reference into a portable design profile, in English on disk. Speak the user's language in chat. Stay within design and preview. No installation, OS changes, uploads or paid generation are needed. A theme.json describes intended styling. A Windows .theme file and installable assets require separate work.

## Start with the reference

1. Reuse any supplied subject, source, palette, materials and accessibility requirements. For a question about an existing profile, answer directly. For validation only, use check below.
2. Follow the [adaptive questions](references/questions.md). Offer Express, Guided or Comparative when unresolved. Use the host's clickable choice tool and wait for the user's answer. Resolve only missing decisions. Do not start a questionnaire for a fully specified request.
3. For an icon collection or image, run inspect and view several originals. In a collection compare unrelated symbols, separate shared tile colors from app branding and inspect an existing matching wallpaper if relevant. Identify edge treatment, lighting, texture and depth from artwork. The script measures colors only. For text alone propose an explicit palette and explain the interpretation. Do not invent a sampled source.

Use Python 3.10+ and Pillow. Replace S with this skill's scripts directory. Paths below are placeholders for the actual inputs and a fresh output directory.

```bash
python S/design.py inspect SOURCE
```

## Compose and preview

Write an English brief following [profile fields and handoff](references/profile.md) and [the example](assets/brief.json). Make the choices specific to the source. Keep material descriptions independent of rendering software. In Comparative mode give each direction a distinct name and brief. Use the same evidence for all directions and change one meaningful axis unless asked for wider exploration.

```bash
python S/design.py build STUDY/brief.json --source SOURCE --wallpaper SCENE.png --output STUDY/Preview
python S/design.py check STUDY/Preview/theme.json
```

Omit --source for text alone. Omit --wallpaper when there is no separate scene. Pass several brief paths after build for a shared comparison, then check each numbered profile such as STUDY/Preview/01/theme.json. Use a fresh directory for revisions. Preserve earlier files and the original brief.

Review both variants and any contrast errors. Check whether text, selected controls and imagery are visually distinct. Correct conflicts without silently changing locked colors. Link the profile and offline index.html. Name the preferred variant, any inferred choices and the main visual tradeoff. The preview embeds local thumbnails. Keep it private unless the user approves sharing them.

In a comparison ask which direction to keep, combine or refine with clickable named choices. Preserve all originals and write any requested synthesis as a new profile. For downstream requests read the selected profile, map its component guidance to the actual installed tool and retain user choices. Never assume another skill consumes JSON automatically.
