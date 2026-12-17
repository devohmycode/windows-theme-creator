# Session and gallery controls

The session, gallery and preview helpers work offline. For direct API routes add the fields in [API setup](api.md) before initialization. Only the optional API client contacts a provider. Replace S with the scripts directory, RUN with a new session directory and ICON_FOLDER with the icon folder.

## Prepare a session

Write a local UTF-8 brief after the [questionnaire](questionnaire.md) and [quote](budget.md). The following fictitious example compares three outputs in a 2 + 1 split. Replace every route and price with current data. Store no secrets, signed URLs, private paths or account information.

```json
{
  "mode": "comparative",
  "subject": "Heron at dusk",
  "prompt": "Landscape 16:10. A luminous stained-glass heron among reeds on the right, dark seams, amber reflections, a calm dark teal left fifth, quiet lower edge, no text or logos.",
  "fidelity": "harmonized",
  "mood": "dusk",
  "palette": ["teal", "amber"],
  "size": "2560x1600",
  "side": "left",
  "total": 3,
  "vary": "same",
  "strategy": "finals",
  "routes": [
    {"provider": "Service A", "model": "Model X", "resolution": "4K", "price": "2.50", "unit": "credits"},
    {"provider": "Service B", "model": "Model Y", "resolution": "4K", "price": "8", "unit": "credits"}
  ]
}
```

- Modes are `express`, `guided` and `comparative`. Use the full common artistic prompt. Preserve selected options and safe technical settings, e.g. seed, in the brief. Size is the final display size. Use one display size per gallery. Export any extra display copies locally from the same originals.
- Routes are ordered. To override even distribution, give every route a positive `count`. Job IDs follow round-robin order. For variations set `vary` to the chosen axis and supply a `prompts` array of complete prompts in job order. For identical prompts omit the array. Only adapt technical tool parameters when possible.
- Use decimal strings for a single image's `price`, or null for unknown pricing. Use a zero price and unit `local` for local code. For verified included routes add `"included": true`. For capped runs add e.g. `"caps": [{"provider":"Service A","unit":"credits","limit":"5"},{"provider":"Service B","unit":"credits","limit":"8"}]`. Use consistent provider names and units.
- To compare drafts, set `strategy` to `drafts` and quote the draft settings only. Keep the requested final quality as a separate field. Record approved reference labels per route when applicable. Default to text only.

```bash
python S/session.py init RUN STUDY/brief.json
python S/session.py show RUN
```

Review the ordered jobs and totals in RUN/session.json. The displayed scope identifies this session and its choices. After the required permissions, or for authorized free local work, replace SCOPE with that exact code. Use a fresh directory after a change of scope. Never edit the job list in place.

## Submit through the host

Approve the session once for all authorized routes. For jobs with an explicit `api` field, use [direct submission](api.md) instead of the manual start and job-ID commands below. Return to the common done step after retrieving each image.

```bash
python S/session.py approve RUN SCOPE
python S/session.py start RUN 01
```

For each pending ID in order, mark it started immediately before making **one** call to the chosen tool with the corresponding prompt, model and settings. For local code execute the project-specific scene instead. If a tracking command fails, stop and inspect before submitting. Use one writer per session. Save an opaque provider job ID immediately if available. Follow the tool's authorized status and retrieval mechanism. Skip the job-ID command for synchronous tools.

```bash
python S/session.py job RUN 01 JOB_ID
python S/session.py done RUN 01 clean/01.png --original-size 4096x2560 --cost 2.50
```

Keep originals inside RUN. Prepare clean copies per [export instructions](generation.md). Image paths are relative to RUN. Record measured original dimensions and use `--cost` only for confirmed charges. Omit unknown values. Repeat for the other pending IDs. Never copy a first result to fill other slots.

- On a timeout use `python S/session.py uncertain RUN 01`. On confirmed failure use `python S/session.py failed RUN 01`, with the actual cost when known. Continue independent approved jobs only when within budget.
- To resume, run `show`. Skip done and failed jobs. Reconcile started or uncertain IDs with the provider before recording a result. If no ID exists, check the submission history or tell the user what remains unresolved. Never assume a missing result authorizes a retry. Handle replacements as new approved work.

## Compare and refine

```bash
python S/gallery.py RUN ICON_FOLDER --output RUN/gallery
python S/session.py selection RUN PATH_TO_EXPORTED_JSON
```

Use a new gallery directory on every build. The gallery includes completed images, local overlays from real icons, source sizes, estimates or actual costs, and the number completed. Use `--samples Name1 Name2` to choose icon stems. Link index.html and keep its PNG files alongside it. Identify any missing IDs, resizes and failures separately. When no output is ready, report status instead of building an empty gallery.

Pick A and B, open the split view and drag the divider or use the keyboard slider. Open any image for a single view. Toggle icons, shading and low-contrast highlights. Check labels at 1:1. The minimum contrast is a conservative white-text check over the chosen area. Shading previews the optional adjustment. Clean downloads always exclude overlays. To deliver a shaded version, explicitly export it using the preview helper.

Offer clickable next steps in the user's language: **Keep all**, **Finalize favorites**, **Create variations**, **Change subject or model**. Favorites stay in the browser when storage is available. The agent cannot read browser state directly. Accept IDs in chat, offer clickable numbered proposals, or read the JSON from **Export favorites** using the selection command. It validates session membership and returns the selected jobs. Selection never authorizes spending. Carry chosen prompts and settings into a new session for any new generation. Keep the existing gallery intact.
