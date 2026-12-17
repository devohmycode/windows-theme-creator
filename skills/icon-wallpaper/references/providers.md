# Discover image tools and handle external services

## Build the menu from the current session

Use the host's tool inventory and discovery mechanism, including deferred tools and MCP servers. In Codex, search `ALL_TOOLS` by description as well as name. Also consider built-in tools declared separately. A Python process cannot enumerate the agent's tool inventory.

- Check the live description and input schema for still-image creation from text or an authorized reference. Exclude tools that only search, analyze, upscale, animate or display images. An edit-only tool is useful only for an edit with a suitable source.
- Group first-party image tools integrated into the host under their actual display names. An image model accessed through a connector belongs to that service. Offer offline generation tools under their own names only when local execution is confirmed. Treat remote endpoints as external even if invoked from a local client.
- Discover [direct APIs](api.md) separately with the offline list command. Offer configured routes as external options labeled by provider and access method. Distinguish connector and API billing even for the same provider. Prefer an equivalent working connector when no access method was specified. If the user asks for an unavailable connector, offer a configured API as an explicit alternative. Never switch silently. When no external generator is configured, indicate the shared private file location once.
- Include local code when the session can run code and write the result. Check that the selected approach has usable dependencies. Do not install packages or configure accounts during discovery.
- Deduplicate tool aliases by service, workspace and model. Keep the actual tool identifier associated with each choice. Use read-only connection and capability checks when available. Skip known unavailable routes. If access can only be verified after selection, mark it as unverified and check before submission. Never infer availability from an app name, a model family, an installed skill or a public catalog.

Use the [questionnaire](questionnaire.md) to choose one or several methods. Skip resolved choices and omit a selector with only one compatible option. An Express session with a built-in generator, a connected service and local execution might present this method question.

```json
{
  "questions": [{
    "title": "How would you like to create the wallpaper?",
    "options": ["GPT Image", "External service", "Generate with local code"]
  }]
}
```

Replace the example options with the discovered methods. If a widget limits option count, group or paginate the available choices. With a single external service, show its name in the first menu and skip the redundant provider question. With only external routes, go straight to provider selection. If the user names a model offered by multiple services, ask which service to use. If a requested service is unavailable, explain why and let the user choose an alternative, even when only local code remains.

## Select the provider and model

For each selected service, read its current instructions and model list or schema. Check workspace access, model availability, reference support, aspect ratios, output sizes and how to retrieve the image. Filter incompatible models. Explain a required crop or upscale before quoting the job. In Guided and Comparative offer **Automatic selection** plus compatible models when there is a choice. Express uses automatic selection unless a model was requested. Automatic selection stays within the chosen provider. Use its supported default or choose a compatible model and name it. Never send a literal `auto` parameter unless the schema allows it. If the service exposes no model picker, use its documented default and label it as such.

Examples of discovery signals follow. Tool names can vary by host. Use the same checks for services absent from this table.

| Tool or provider | What to check |
| --- | --- |
| GPT Image or Gemini image generation | Offer a native route only when a callable image tool exists. Use the actual model label, such as Nano Banana, when exposed. |
| ElevenLabs | Check the image models on `creative_generate_image` and their parameters with `creative_get_model_schema`. If supported, quote with `estimate_only=true`. |
| Runway | Check `whoami` for current workspace access and deprecations. Check `generate_image` for model-specific options and credit information. |
| Higgsfield | Check `models_list` and `models_get` for image capabilities. Use `estimate_image_cost` for a quote. Reference URLs may be imported even during estimation. |

## Protect references and credits

1. Default to a text-only description derived locally. Exclude private paths, filenames, account details and irrelevant app names. Before transferring any local image, sample sheet or reference URL, identify the recipient, files and purpose. Offer **Use text only**, **Share selected references** or **Cancel** when supported. Wait for explicit approval covering those references, including any upload during a quote. Never send an entire gallery by default.
2. Use a documented non-billable estimate for the actual model, size, number of outputs and references when possible. Never run a generation as a price check. If the price is unavailable, state that it is unknown. Show the provider, model or provider default, quantity, resolution, data being sent and expected credits before a charge. Ask for explicit approval for any paid or potentially billable operation unless already approved for that scope. Include a way to cancel. A refusal stops that operation.
3. Submit only the authorized job. Preserve its job ID and use the provider's status or result mechanism. A timeout does not imply failure. Check the existing job before considering a retry. Never resubmit or change services automatically. Obtain approval for any extra charge or expanded transfer outside the authorized scope.
4. Save the original using the authorized output mechanism. If no local export is available, tell the user what remains unverified and provide the available result link. Never report a preview or a local file that was not produced.

Use the host's connected accounts for connectors. For direct APIs let the script load credentials privately. Keep secrets, private URLs and account details out of prompts, source files, session records and galleries.
