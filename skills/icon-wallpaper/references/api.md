# Direct image APIs without connectors

Use the installed skill's scripts directory in place of S. Use Python 3.10+ and current Pillow. The REST client uses the standard library, so a provider SDK or an agent connector is optional. Only text-to-image with one output per submission is supported. Never send local icon files or reference URLs through this client.

## Local setup

Run `python S/api.py list` before proposing methods. It checks key presence locally, prints supported model and size presets, and never tests an account or displays values. The supported list is a subset of each service's catalog. Check the current API documentation and user entitlement where possible. Label unverified access accurately.

The first default credential lookup (list, submit or fetch) creates `~/.config/icon-wallpaper/.env` from the bundled empty template if absent. This path uses the current user's home directory on every platform. Show the absolute path printed by list on creation or when a requested variable is missing. If the home directory is read-only, state that initialization failed and suggest process variables or an existing private file. Never ask users to paste keys in chat or command arguments. Never print, sync or overwrite a private file.

Each process variable takes precedence, even when empty. Otherwise the script reads the shared file. For a different account use `--env-file PATH` consistently with list, submit and fetch. This selects only that file and skips shared initialization. Files contain one KEY=value per line. The script never searches the current directory or skill folder for secrets. Users with an older skill-local .env can transfer the desired entries privately before updating or explicitly use that existing file with --env-file. Never migrate credentials between accounts automatically.

| API | Variable | Request contract |
| --- | --- | --- |
| OpenAI | OPENAI_API_KEY | [Images](https://developers.openai.com/api/reference/resources/images/methods/generate), pixel size |
| Google Gemini | GEMINI_API_KEY | [Image generation](https://ai.google.dev/gemini-api/docs/image-generation), size and ratio |
| Runway | RUNWAYML_API_SECRET | [Text to image](https://docs.dev.runwayml.com/api/), pixel size |
| Higgsfield | HIGGSFIELD_API_KEY | [Authentication](https://open.higgsfield.ai/quick-start) and [Seedream](https://open.higgsfield.ai/models/bytedance/seedream/v5.0/pro/text-to-image/api-reference), size and ratio. Paste the entire credential without the Key prefix. |
| ElevenLabs | ELEVENLABS_API_KEY | [Image and video](https://elevenlabs.io/docs/eleven-api/guides/cookbooks/image-and-video), size and ratio. Check plan and workspace permissions. |

## Add a direct route

Use exact api, provider, model and resolution values from list in the [session brief](comparison.md). A connector, a native tool and an API key can use different accounts and rates. Give each separate billing route a distinct label. Keep normal connector jobs free of the api field. Example routes follow. Use real current API estimates in place of null when available.

```json
[
  {"api":"runway","provider":"Runway API","model":"gen4_image","resolution":"1920x1080","price":null,"unit":"credits"},
  {"api":"gemini","provider":"Gemini API","model":"gemini-nano-banana-3","resolution":"2K","ratio":"16:9","price":null,"unit":"USD"}
]
```

Include ratio only for Gemini, Higgsfield and ElevenLabs. Choose 16:9, 3:2, 4:3, 1:1, 3:4, 2:3 or 9:16. Use the closest supported ratio to the display and explain any crop. OpenAI and Runway use explicit pixel dimensions. Additional arbitrary model settings are unsupported.

## Review and submit

Run init as described in [session controls](comparison.md). Preview each API job before approval. Preview validates the request locally without a key or network access. Check the prompt and payload for sensitive data. Follow the [budget and permission rules](budget.md) for all modes. State the actual API being charged and obtain explicit agreement for unknown costs. Never assume a connector subscription or an included allowance covers API use.

```bash
python S/api.py preview RUN 01
python S/session.py approve RUN SCOPE
python S/api.py submit RUN 01 --scope SCOPE
```

Run the last two commands only within approved scope. The code identifies the reviewed session and is not user consent. Approve once per session. Submit one approved ID at a time. Do not run session.py start or job for these calls. The client records start before the POST and saves an asynchronous ID before returning. OpenAI and Gemini return image data directly. For Runway, Higgsfield and ElevenLabs, check the existing job as follows.

```bash
python S/api.py fetch RUN 01 --wait 120
```

Omit --wait for a single status check. If still pending, fetch again later. The session ID 01 remains the same. Never submit to poll. If the submission timed out without an ID, check provider history before doing anything else. Use a single writer. A lock after a crash requires checking the process and account status before removing it. Never replay a POST automatically or change accounts while polling.

Inspect the returned original in RUN. Keep it intact. Prepare a clean display-sized PNG using the [export guidance](generation.md). Record the clean file with `python S/session.py done RUN 01 clean/01.png`, adding --cost only for a confirmed charge. Measured original dimensions are already saved. Continue with the normal gallery and favorites workflow. Signed URLs and credentials never belong in the session or gallery.
