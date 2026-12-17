# Design and export a wallpaper

## Translate the artwork into a scene

Start with the user's subject, target dimensions, icon placement and taskbar position. Study the common shapes and proportions, light direction, edge treatment, transparency and texture scale. Use the palette as a guide. Choose a subject and composition that express those qualities at desktop scale. When the user requests a different style, reconsider the subject and composition along with the colors.

Place the focal area away from desktop shortcuts and keep the taskbar edge quiet. Design a continuous edge-to-edge scene. Omit labels, desktop overlays, borders and app logos unless requested. Save work in a fresh project directory such as a named folder under `_source/prototypes`.

## Preserve the comparison

Compose a single artistic prompt from the chosen subject, degree of material fidelity, palette, mood and layout. Reserve both margins for two columns, the upper strip for a top row or quiet areas across the canvas for a balanced layout. Without shortcuts allow a full-width subject. For a provider comparison use identical artistic wording for every route. Keep model parameters separate. Record variations, seeds and unavoidable deviations in the [session](comparison.md). Preserve the same framing on each display export.

## Use the selected method for each output

**Image generation tool.** Prepare a prompt describing the subject, materials, lighting, palette, composition, quiet areas, aspect ratio and target pixels. Start with text only. Follow [provider checks](providers.md) for any reference transfer or charge. Map the brief to the selected tool's current schema. Inspect the result and use the same method for creative revisions within the approved scope.

**Local code.** Create the scene with suitable local drawing or rendering tools. Keep the source, seed if relevant and project-specific assets with the artwork so it can be reproduced. Do not call an image model or remote API on this path. A user-selected local image model follows the image tool path.

## Prepare the desktop files

Preserve the original and inspect the actual pixel dimensions. For a different aspect ratio, protect the focal area and the quiet side when reframing. Export a separate display-sized PNG without stretching. Disclose any upscaling. Check each requested screen separately. For local code, render at the native dimensions when possible.

Run the desktop preview from the main skill on the clean file. Look for reflections or texture behind white labels, cropped subjects, visible seams and banding. A low contrast reading anywhere on the checked side warrants looking at the actual label positions. Keep the final artwork and the preview separate.
