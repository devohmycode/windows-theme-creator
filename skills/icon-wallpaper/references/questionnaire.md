# Adaptive creation questionnaire

Ask in the user's language. Map choices to the internal English keys below. Reuse answers given in this request, including typed answers, and choices from an explicitly resumed session. For an unrelated new request, rediscover routes and obtain fresh permissions. Skip branches that cannot change the result.

## Interaction

Use one clickable single-choice question per decision. Group up to three independent decisions per submission. Wait for answers before asking dependent questions. In Codex call `functions.request_user_input_async` when available. The following is an example payload to translate.

```json
{
  "questions": [{
    "title": "How would you like to design your wallpaper?",
    "options": [
      "Express - automatic scene and settings",
      "Guided - choose the subject and details",
      "Comparative - compare several proposals"
    ]
  }]
}
```

Put a useful recommendation first. Keep labels short. Respect host limits by grouping or paging longer lists. Accept free text through the host's built-in input. Use a numbered menu only without a choice widget. Do not ask for a mode if one was named or clearly requested, such as a comparison of two providers. A named provider alone leaves the mode open. A request to decide everything uses Express within the user's stated scope.

| Mode | Ask about | Fill in automatically |
| --- | --- | --- |
| Express | Unresolved generation method and service, plus required permissions | A fresh subject, harmonized materials, mood, palette, composition, compatible model within the service, suitable resolution and one finished image unless specified |
| Guided | Subject, art direction, layout, routes, total images, quality and strategy | Only delegated decisions and settings with one usable value |
| Comparative | Subject, fidelity, routes, total images, variable to compare, quality and strategy | Use a shared palette, mood and composition unless the user wants to tune or vary them |

If a fully specified request already resolves every decision, go directly to the applicable checks. Detect the target display when possible. Ask for the screen or size only if ambiguous. Do not ask for model names, credits or reference transfers for local code.

## Creative choices

1. **Subject.** When missing, suggest an animal, landscape, architecture, fantasy, space, abstraction or surprise. After a category choice, suggest three concrete original scenes based on actual icon materials and previous wallpapers. For example, with stained glass and an animal choice, suggest a heron among reeds, a kingfisher above water or a moth against moonlight. Avoid repeating recent subjects by default. A concrete subject or surprise skips the follow-up.
2. **Fidelity.** Offer close material match, harmonized interpretation, loosely inspired or free reinterpretation. In Comparative mode also offer to keep the inferred art direction or customize it.
3. **Details.** When applicable, offer moods such as quiet dusk, luminous morning, dramatic night or automatic. Include the observed palette, a quieter version and one specific alternative derived from the artwork. Use meaningful color names. A user-specified palette overrides sampling.
4. **Layout.** Offer left, right, both edges, top row, balanced desktop or no shortcuts. Use the known layout if available. Otherwise default to left for automatic composition. Keep the taskbar edge quiet. Balanced distributes shortcuts over the desktop and checks the full image.

## Routes and quantity

- Follow [live provider discovery](providers.md). Offer built-in generators, connected services, configured direct APIs and local code only as available. Clearly label API access and its separate billing. In Guided and Comparative include a combination option when multiple routes exist. A route is one provider and model, including a named local method. Honor explicitly requested combinations in any mode.
- For combinations, offer useful actual pairs, all compatible selected services or a custom set. If the widget lacks multi-select, pick one service, then offer the remaining choices and **Finish selection**. Resolve each service's compatible models, including **Automatic selection** within that service. Allow multiple models from one provider. Do not silently include all models. Show the resulting pairs before proceeding. A single available route can still produce several variants.
- Ask **How many images in total across all selected models?** Offer feasible counts from 1, 2, 3, 4, 6, 8 and the minimum if missing. Minimum is one per route and at least two in Comparative. Recommend one per route for comparison, or two if only one route. If a given count is too small, offer fewer routes or an explicit increase. Never multiply a requested total by the number of providers. Default to equal shares, assigning any remainder in selection order. Show the counts and allow custom positive counts adding to the total.
- For multiple outputs ask what should vary unless already clear. Offer same brief, composition, palette, mood, subject or free variations. Recommend the same artistic prompt across models for a fair comparison. With one deterministic local method, vary a recorded seed or a chosen design parameter to avoid duplicates. Vary only the selected axis for controlled tests. Record any unavoidable provider differences.
- Offer supported generation quality choices such as economy, native display size, 2K, 4K or 8K after checking the actual models. When sizes differ, offer a compatible shared size or explicitly listed per-route sizes and framing. For a single fixed size skip the question. A final display export is separate from generated resolution.
- For paid routes offer final images directly, drafts then selected finals when supported, included allowance only or a maximum budget. Ask for caps per provider and unit as needed. Recheck compatibility and quote after changes. Follow [budget rules](budget.md).

For example, after a Guided choice and a concrete subject, group the following questions if all three decisions remain open. Localize the options and adapt them to the collection.

```json
{
  "questions": [
    {"title": "How closely should the scene match your icons?", "options": ["Harmonized", "Close material match", "Loosely inspired", "Free interpretation"]},
    {"title": "What mood would you like?", "options": ["Quiet dusk", "Luminous morning", "Dramatic night", "Automatic"]},
    {"title": "Where are your shortcuts?", "options": ["Left", "Right", "Both sides", "Top row", "Across the desktop", "None"]}
  ]
}
```

After any edit retain independent decisions and invalidate only affected choices, estimates and permissions. While waiting, only inspect local artwork or display details. Never infer the creative choice from an unsubmitted option.
