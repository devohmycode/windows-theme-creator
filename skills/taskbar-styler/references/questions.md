# Taskbar styling questions

Use the host's clickable single-choice control in the user's language. Ask one question at a time and wait for the reply. Keep option ids in English and localize only titles, labels, and details. Fall back to a numbered menu only when no clickable control is available. Silence or a preselected option is never an answer.

## Question order

Run `propose` and ask every question whose `ask` field is `true`, in this order:

### 1. `path` (always first unless already stated)

Skip only when the request already names a path or already asks the agent to decide.

| id | Meaning | Recommendation |
| --- | --- | --- |
| `two-layers` | Windows settings and one material host | Recommended when TranslucentTB or Windhawk is already installed |
| `translucenttb` | TranslucentTB only (material file only) | Never default |
| `windows-settings` | Windows settings only (alignment and accent toggle) | Recommended when no material host is installed |
| `agent` | Choose for me (run the 6-line decision rule; never installs software) | Available always |

### 2. `host` (conflict resolution)

Asked when TranslucentTB is active and Windhawk Taskbar Styler is enabled, or when an explicit path or host choice would start the second painter.

| id | Meaning |
| --- | --- |
| `translucenttb` | Edit TranslucentTB `settings.json`; leave Windhawk untouched |
| `windhawk` | Use Windhawk Taskbar Styler; leave TranslucentTB untouched |

### 3. `install` (missing host for the selected path)

Never asked on `agent` or `windows-settings`.

- On `two-layers` with neither program installed:
  - `install-translucenttb` (recommended) - official `TranslucentTB/TranslucentTB` portable zip
  - `install-windhawk` - official `ramensoftware/windhawk` setup
  - `already-installed` - ask for a folder and re-run `propose --root`
  - `windows-only` - continue with Windows settings only, download nothing
- On `translucenttb` when TranslucentTB is missing:
  - `install-translucenttb` (recommended)
  - `already-installed`
  - `stop` - end without producing a material plan
- On a Windhawk host choice when Windhawk is missing:
  - `install-windhawk` (recommended)
  - `already-installed`
  - `windows-only` (on `two-layers`) or `stop` (on Windhawk-only)

### 4. `copy` (multiple TranslucentTB files)

Asked when more than one TranslucentTB `settings.json` was detected and no single running process disambiguates them. Options are the detected file paths.

### 5. `color` (missing tint for a TranslucentTB material preset)

Asked when a TranslucentTB path has neither `--theme` nor `--color`.
- A typed `#RRGGBB` value supplies the tint for `tinted-acrylic`, `clear-desktop`, or `opaque-accent`.
- Option `windows-default` keeps the Windows material without a tint color.

### 6. `preset` (filtered by active path and host)

- `windows-settings`: `accent-bar` (recommended), `accent-left`, `accent-center`, `keep`.
- `translucenttb` (or `two-layers` with TranslucentTB):
  - With `--theme` or `--color`: `tinted-acrylic`, `clear-desktop`, `opaque-accent`, `windows-default`. Recommended is `clear-desktop` when the profile's `style.material` or `components.windows` mentions `clear` or `transparent`, and `tinted-acrylic` for `acrylic`, `glass`, or any other profile.
  - Without `--theme` and without `--color`: only `windows-default` is offered.
- `windhawk`: `keep` plus any theme names parsed from the installed mod's own `$options` list. If the list cannot be read, only `keep` is offered.

### 7. `buttons` (only when mentioned)

Asked only when the request mentions Search, Widgets, or Task View (`propose --buttons`). Options leave buttons unchanged by default.

## Agent decision rule (`path=agent`)

1. TranslucentTB active and Windhawk styler enabled -> stop and ask `host`.
2. TranslucentTB installed and styler not enabled -> `two-layers` with TranslucentTB.
3. TranslucentTB idle and styler enabled -> `two-layers` with Windhawk (leave idle `settings.json` untouched).
4. Styler enabled and TranslucentTB not installed -> `two-layers` with Windhawk.
5. Styler installed but disabled, and TranslucentTB not installed -> `windows-settings` (do not enable the mod).
6. Neither program installed -> `windows-settings`.
