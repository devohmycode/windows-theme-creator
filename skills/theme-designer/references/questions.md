# Adaptive design questions

Use the host's multiple-choice control in the user's language. In Codex prefer `functions.request_user_input_async`. Ask one question per decision and group up to three independent decisions. Offer short, concrete choices and allow typed answers. Use a numbered menu only without a clickable control. A preselected option or silence is never an answer. While waiting, only inspect the source.

## Entry

If no source is supplied, offer a local icon collection, local image, written description or existing profile. Ask for the missing path or description. Reuse an unambiguous in-context reference. An explicit request to choose everything means Express. An explicit comparison means Comparative.

```json
{
  "questions": [{
    "title": "How would you like to design the theme?",
    "options": [
      "Express - infer a coordinated design from the reference",
      "Guided - choose the details",
      "Comparative - explore several directions side by side"
    ]
  }]
}
```

## Branches

- **Express**. Infer one identity, choose light or dark as the initial view based on the request and actual backdrop, generate both variants and explain the defaults. Ask only when the reference is missing or contradictory.
- **Guided**. Use the rounds below for unresolved choices. Omit any choice the user has delegated or already made.
- **Comparative**. Offer two, three or four directions or a user-specified count. Ask which quality should vary. Suggest palette, material, contrast, geometry or free exploration. Derive named alternatives from this source, for example graphite paper versus frosted porcelain for a monochrome collection. Keep shared requirements fixed. Each design includes both variants, so two designs produce two profiles and four views. Never multiply a requested count by the number of sources.

## Guided rounds

1. **Art direction**. Ask how closely to match the reference (faithful, harmonized, reinterpretation) and which variant to show first (dark, light, automatic). For palette, offer observed colors, a quieter alternative or a specific contrasting accent. For a text brief propose named colors. Never treat a single logo color as a collection-wide choice without evidence.
2. **Form and surfaces**. Offer two material treatments drawn from the actual source plus automatic. Suggest geometric or rounded silhouettes and flat, shallow or sculpted depth. Match lighting and shadows to the selected material. Keep small controls readable at desktop scale.
3. **Use and comfort**. Ask about readability (balanced, stronger contrast, larger type), motion (none, restrained or expressive) and sound (silent, soft or distinctive). Use zero duration for no motion and explicit silent cues for no sound. Do not disable system alerts. For a requested high contrast design aim for at least 7:1 for text, including secondary labels, and verify in the output.
4. **Components**, if needed. Offer coordinated defaults or choose areas to refine. Focus questions on concrete decisions such as a quiet side for shortcuts, icon silhouettes, terminal emphasis or widget density. A design profile includes guidance for all components even when only some are being refined.

Keep the user's choices across edits. If two requested colors conflict with contrast targets, first try changing other roles. If both must change, explain the conflict and offer an adjusted foreground, a different background or another pairing. Never promise that a design preview applies an accessibility setting.
