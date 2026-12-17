# Logo sources and connectors

`scripts/logo_fetch.py` finds brand and application logos on the web and downloads only the files
it needs: no repository is cloned. Each source is a **connector**, a small JSON file. Searching
reads listings and search APIs; downloading needs the user's consent (see "Consent").

## Commands

With `S=<skill>/scripts`:

| Goal | Command |
|---|---|
| List the connectors (built-in and the user's) | `python $S/logo_fetch.py connectors` |
| Find a logo in every source | `python $S/logo_fetch.py search firefox` (`--connector simpleicons,iconify`, `--limit 5` per connector, `--json`, `--refresh` ignores the cached listings) |
| Ask a website for its own icon | `python $S/logo_fetch.py search mozilla.org` (a domain or URL adds the `website` connector; the other connectors search its name) |
| See what a download would do (nothing is written; exit code 3) | `python $S/logo_fetch.py get simpleicons:firefoxbrowser --name Firefox --art captivaink` |
| Download, after the user agreed to that plan | the same command with `--yes` |
| Several logos, one plan, one consent | `python $S/logo_fetch.py get --batch plan.json` then `… --yes` |
| Turn the logo into an emblem as well | `… get simpleicons:docker --emblem docker --yes` (SVG only) |
| Add a source for the next sessions | `python $S/logo_fetch.py add-connector --name devicon --type jsdelivr-npm --package devicon --dir icons --license MIT --homepage https://devicon.dev --kinds brand` |

A **ref** is `<connector>:<id>`, as `search` prints it: `simpleicons:firefoxbrowser`,
`gilbarbara:firefox-icon`, `selfhst:visual-studio-code-dark`, `iconify:logos/firefox` (Iconify's
own `logos:firefox` is accepted too), `website:github.com` (best icon of the page) or
`website:github.com@2` (its second candidate, in the order `search` lists them).

`plan.json` is a list of `{"ref": ..., "name": ..., "art": "style1,style2" or [...], "emblem": ...}`
(only `ref` is required; a bare string is a ref).

## What `get` writes

- `<root>/_source/third-party/<connector>/<id>.<ext>`: the file as downloaded (an Iconify id
  `logos/firefox` becomes `iconify/logos/firefox.svg`; a website's file is named after its host).
  The extension follows the bytes received (a site may serve a PNG under another name).
- `<connector>/sources.json`: `connector`, `title`, `source`, and in `files`, per file name: `id`,
  `ref`, `url`, `license`, `license_url`, `version` (npm) or `commit` and `branch` (GitHub),
  `collection` (Iconify set), `page` (website), `retrieved` (date), `sha256`, `name` (the icon) and
  `credit` when the license asks for one.
- `<connector>/LICENSE.txt`: one section per license (`== <set>: <SPDX> ==`) with the source, the
  license URL, the credit line and the license text itself when the URL serves raw text (GitHub
  `blob` pages are read from raw.githubusercontent.com).
- `--art <styles>` (needs `--name`): `imports.<style>.art[<Name>] = "<kind>:<id>"` in series.json,
  and `imports.<style>.art_sources[<kind>] = {"dir": "_source/third-party/<connector>", "file":
  "{name}.<ext>", "license", "source"}` when missing. The kind is the connector's name (plus
  `-png` and the like for raster files); when that kind already points elsewhere (a hand-made
  folder), `-dl` is appended so that nothing is redirected.
- `--emblem <name>` (SVG only): `_source/emblems/<name>/` through `import_glyph.emblem_from_svg`,
  with the license, URL, connector and sha256 in `emblem.json`. Then `folder_icons.py --sketch`.
- A file already downloaded and recorded is not fetched again: the plan marks it and the art and
  emblem steps still run.

## Consent

`get` downloads only when `--yes` is given or `%APPDATA%/icon-creator/settings.json` holds
`"downloads": "allow"` (`paths.save_settings({"downloads": "allow"})`, only when the user asks for
it). Otherwise it prints the plan (each file, its URL, license, pinned version, the license texts
it will fetch, what it will map) and exits with code 3. Show that plan to the user, ask once for
the whole batch, then run the same command with `--yes`. Resolving a ref may read listings, the
Iconify API or the website's page; it never stores a logo.

## Built-in connectors

| Name | Type | Source | License | Color | Notes |
|---|---|---|---|---|---|
| `simpleicons` | jsdelivr-npm | npm `simple-icons`, `icons/` (3,400+) | CC0-1.0 | mono | titles and aliases from `data/simple-icons.json`; the logos stay trademarks; Microsoft's own logos were removed from the set |
| `gilbarbara` | jsdelivr-gh | `gilbarbara/logos@main`, `logos/` (1,800+) | CC0-1.0 | color | `-icon` variants are the symbol without the wordmark |
| `selfhst` | jsdelivr-gh (GitHub listing) | `selfhst/icons@main`, `svg/` (7,500+) | CC-BY-4.0 | color | credit "selfh.st/icons"; `-dark`/`-light` variants; titles and tags from `index.json` |
| `dashboard-icons` | jsdelivr-gh (GitHub listing) | `homarr-labs/dashboard-icons@main`, `svg/` (3,900+) | Apache-2.0 | color | aliases from `metadata.json` |
| `iconify` | iconify | api.iconify.design, every set | per set | per set | ids `<set>/<icon>`; logo sets (SVG Logos, Simple Icons, brands) rank first among equal matches |
| `website` | website | the site's `<link rel=icon / apple-touch-icon / mask-icon>`, web manifest, `/favicon.ico` | NOASSERTION | per icon | the owner's trademark, for this PC only |

selfhst and dashboard-icons exceed jsDelivr's 50 MB package limit, so their listing comes from the
GitHub API (`git/trees`, about three requests, 60 an hour without a token); their files still come
from cdn.jsdelivr.net. Listings are cached for 7 days in
`%LOCALAPPDATA%/icon-creator/cache/connectors/<name>.json`; when a refresh fails, the old listing is
used with a warning.

Which to pick:
- **One-color styles** (captivaink, emblems): `simpleicons` first, then an Iconify mono
  set (`iconify:simple-icons/…`, `cib/…`, `fa7-brands/…`), then a website's `mask-icon`.
- **Colored SVG sources** (shared `captivacolor` mappings): `gilbarbara` (`-icon` for the symbol alone), `selfhst`,
  `dashboard-icons`, `iconify:logos/…`.
- **A brand nobody covers**: `website:<domain>`. It prefers an SVG, then a `mask-icon` (one color),
  then the largest PNG, then the ICO. A PNG or ICO needs `mono_logo.py` (vtracer) to become a
  one-color logo; prefer an SVG from another connector when one exists.

## Connector format

A JSON file named `<name>.json`, built-in in `<skill>/connectors/`, the user's in
`%APPDATA%/icon-creator/connectors/` (a user connector replaces a built-in one of the same name;
they survive updates of the skill).

Common fields:

| Field | Meaning |
|---|---|
| `name` | lowercase letters, digits, hyphens: the ref prefix and the folder name |
| `title` | display name |
| `type` | `iconify`, `jsdelivr-npm`, `jsdelivr-gh` or `website` |
| `license` | SPDX identifier (`NOASSERTION` when it varies or is unknown) |
| `license_url` | the license text or page; `{version}`, `{pin}` (commit or ref), `{commit}`, `{ref}` are filled in |
| `homepage` | where a person can browse the set |
| `kinds` | what it holds: `brand`, `app`, `pictogram`, `emoji` |
| `mono` | true when every icon is single-color by design |
| `credit` | attribution line the license asks for (recorded in LICENSE.txt and sources.json) |
| `note` | free text for the agent |
| `priority` | search order, lower first (built-ins 10 to 90; default 50) |

Per type:

- `jsdelivr-npm`: `package`, `version` (tag or version, default `latest`; resolved through
  `data.jsdelivr.com/v1/packages/npm/<pkg>/resolved`), `dir` (folder of the icons), `ext` (`svg`, or
  a list). Listing: `data.jsdelivr.com/v1/packages/npm/<pkg>@<version>?structure=flat`; files:
  `cdn.jsdelivr.net/npm/<pkg>@<version>/<path>`.
- `jsdelivr-gh`: `repo` (`owner/name`), `ref` (branch, tag or commit, default `main`), `dir`, `ext`,
  `listing` (`jsdelivr` by default, falling back to `github` when jsDelivr refuses a large
  repository; `github` lists through the GitHub API directly). The branch is pinned to its commit
  (GitHub API) so that files and records match; files: `cdn.jsdelivr.net/gh/<repo>@<commit>/<path>`.
- Both may have `metadata`: an index file of the package giving titles and aliases to the ids:
  `{"path": "data/simple-icons.json", "id": "slug", "title": "title", "aliases": "aliases"}`; `id`
  `"@key"` when the file is an object keyed by id; `aliases` may be a list, a comma-separated string
  or an object of lists. Ids found there match the file name without its extension.
- `iconify`: `prefixes` (list of set prefixes; empty for every set). Search
  `api.iconify.design/search?query=…&prefixes=…`, check `/<prefix>.json?icons=<name>`, license from
  `/collections?prefixes=<prefix>`, file `/<prefix>/<name>.svg?height=none`.
- `website`: no field. The page is fetched with a browser-like User-Agent; some sites refuse
  scripts (HTTP 403) and then need another connector.

Example of a user connector (what `add-connector` writes):

```json
{
  "name": "devicon",
  "title": "Devicon",
  "type": "jsdelivr-npm",
  "license": "MIT",
  "license_url": "https://cdn.jsdelivr.net/npm/devicon@{version}/LICENSE",
  "homepage": "https://devicon.dev",
  "kinds": ["brand"],
  "mono": false,
  "package": "devicon",
  "version": "latest",
  "dir": "icons",
  "ext": "svg"
}
```

Devicon keeps one folder per logo, so its ids are `firefox/firefox-original`,
`firefox/firefox-plain`… (the file lands in `devicon/firefox/firefox-original.svg`).

## Adding a source

When a logo is only found in a set no connector covers, and the set is free (check its license
first), add it as a connector instead of downloading by hand, so that the next session finds it:
an npm package of SVG files → `jsdelivr-npm`; a GitHub repository → `jsdelivr-gh` (add
`--listing github` when it is over 50 MB); one Iconify set searched alone → `iconify --prefixes`.
Check it with `logo_fetch.py search <name> --connector <new>` before downloading.

## Licenses and trademarks

CC0, MIT, Apache-2.0 and CC-BY cover the drawings; the logos stay their owners' trademarks
(Simple Icons and selfh.st say so). CC-BY-4.0 (selfh.st, Font Awesome brands) requires the credit
line wherever the icons are shared. Icons taken from a website carry no license: use them on this
PC only. Credit every source in the style family's `NOTICE.txt` when icons leave this PC.
