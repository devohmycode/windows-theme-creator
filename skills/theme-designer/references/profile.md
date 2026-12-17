# Profile contract and use

Read [the example brief](../assets/brief.json) for the input shape and [the versioned schema](../assets/theme.schema.json) for complete output constraints. The schema travels inside the skill so standalone installations work. Each generated theme.json is self-contained and contains no local artwork paths. Do not put credentials, account names, machine-specific paths or executable commands into design fields.

## Inputs

- `inspect` accepts a folder of PNG or ICO icons including its PNG subfolder, or one PNG, ICO, JPEG, BMP or WebP file. It samples up to 24 evenly spaced unique stems in sorted order, preferring PNG artwork in PNG/. Colors come from opaque or mostly opaque pixels. A single ICO counts as one icon. Other single images supply the preview scene. A separate --wallpaper is for display only. Without a scene the preview uses an abstract color study.
- Use the example's field names. Replace all creative copy. Include 2 to 8 distinct #RRGGBB palette colors. Omit palette only when using measured colors with sufficient variety. The optional accent is a seed. Without one the script picks the largest channel spread. For monochrome specify an intentional tonal accent. An optional preferred field defaults to dark.
- Define style in terms of visible results. Radius and border widths are pixels at 100 percent scale. Choose a locally available font where possible. Motion duration is milliseconds. Describe cues in words. The preview illustrates type, colors, radius, border, motion and reference artwork. It does not synthesize audio or render every material.
- The script adds version, source and both variants. To lock an exact role, include a partial override such as `"variants":{"dark":{"accent":"#FFDD99","onAccent":"#101010"}}`. Explicit overrides are validated as supplied. For revisions preserve the original brief. To adapt a finished profile, omit version and source, and keep only intentional variant overrides before rebuilding from the same reference.
- Colors are solid sRGB. Each variant contains canvas, surface, text, muted, border, accent and onAccent. The checker uses relative luminance and requires text and muted against both backgrounds and onAccent against accent to reach 4.5:1. It checks accent against both backgrounds at 3:1 for filled controls. Use the text roles for normal labels. Borders are decorative. These checks do not cover transparency, real wallpapers, focus outlines, color vision or the full accessibility of an application.

## Handoff

When asked to continue with a component, read the selected variant and its brief. Pass plain instructions to the installed specialist. Inspect its actual parameters first. A theme profile carries design decisions and never authorizes rendering fees, external uploads or Windows changes.

| Target | Use from the profile |
| --- | --- |
| Icon creation | components.icons, palette, geometry, material, light, bevel and shadow cues. Check recognizability at 16, 32 and 48 px. |
| Wallpaper creation | components.wallpaper, concept, palette, texture and light. Recheck display size and shortcut placement. Let the wallpaper workflow handle generation choices. |
| Cursors | components.cursors, visible outline and silhouette. Verify the tip and hotspot against both surfaces. |
| Windows and widgets | Named color roles, typography, geometry, motion and relevant component briefs. Only use effects supported by the target. |
| Terminal | components.terminal, text and background roles. Check command readability and semantic distinctions independently. |
| Sound | sound.character, notification and warning descriptions. Retain any silence preference and distinguish alerts through more than pitch. |

Open the local index.html to switch modes, compare variants together, choose a design, hide the widget and dock, review measured colors and contrast, and inspect component guidance. A font absent from the viewing device falls back to sans-serif.
