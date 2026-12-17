# -*- coding: utf-8 -*-
"""Finds brand and application logos on the web and downloads only the files needed (no clone).

    python logo_fetch.py connectors [--json]
    python logo_fetch.py search firefox [--connector simpleicons,iconify] [--limit 5] [--json] [--refresh]
    python logo_fetch.py search mozilla.org        (a domain or URL also asks the site for its own icon)
    python logo_fetch.py get simpleicons:firefoxbrowser --name Firefox --art captivaink [--yes]
    python logo_fetch.py get iconify:logos/firefox --emblem firefox [--yes]
    python logo_fetch.py get website:mozilla.org [--yes]       (website:<domain>@2: the 2nd candidate)
    python logo_fetch.py get --batch plan.json [--yes]   (plan.json: [{"ref", "name", "art", "emblem"}, ...])
    python logo_fetch.py add-connector --name devicon --type jsdelivr-gh --repo devicons/devicon
        --ref master --dir icons --ext svg --license MIT --homepage https://devicon.dev --kinds brand

A ref is <connector>:<id>, as `search` prints it. A connector is a JSON file describing one source:
the built-in ones in the skill's connectors/ folder, the user's own in
%APPDATA%/icon-creator/connectors/ (same format; a user connector overrides a built-in one of the
same name; add-connector writes one). Types: iconify, jsdelivr-npm, jsdelivr-gh, website. Format,
sources and licenses: references/logo-sources.md.

Consent: `get` downloads only with --yes, or when %APPDATA%/icon-creator/settings.json says
"downloads": "allow". Otherwise it prints the plan (every file, its URL and license) and exits with
code 3: show the plan to the user, ask once for the whole batch, then run it again with --yes.
`search` reads listings and search APIs (listings cached 7 days in
%LOCALAPPDATA%/icon-creator/cache/connectors) but stores no logo.

Files land in <root>/_source/third-party/<connector>/<id>.<ext>, next to a sources.json (url,
license, version or commit, retrieval date, sha256 of each file) and a LICENSE.txt. --art maps the
icon in imports.<style>.art of series.json (and adds the connector to art_sources); --emblem turns
the SVG into an emblem (import_glyph.emblem_from_svg).
"""
from __future__ import annotations

import argparse
import datetime
import difflib
import hashlib
import json
import re
import socket
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ inside the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Some sites refuse requests without a browser-like User-Agent.
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) icon-creator/1.0 (logo_fetch.py)"
TIMEOUT = 30
MAX_DOWNLOAD = 20 * 1024 * 1024
CACHE_DAYS = 7
EXIT_PLAN = 3
TYPES = ("iconify", "jsdelivr-npm", "jsdelivr-gh", "website")
BUILTIN_DIR = paths.SKILL_DIR / "connectors"
JSDELIVR_DATA = "https://data.jsdelivr.com/v1/packages"
JSDELIVR_CDN = "https://cdn.jsdelivr.net"
GITHUB_API = "https://api.github.com"
ICONIFY_API = "https://api.iconify.design"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
# Logo-like Iconify sets rank first among equally good matches.
LOGO_CATEGORIES = ("Logos", "Brands / Social")
SUFFIX_WORDS = ("app", "desktop", "browser", "client", "icon", "logo", "official", "windows", "for")
SUFFIX_TAILS = ("desktop", "browser", "client", "icon", "logo", "official", "windows")
MIME_EXT = {"image/svg+xml": "svg", "image/png": "png", "image/x-icon": "ico", "image/vnd.microsoft.icon": "ico",
            "image/webp": "webp", "image/jpeg": "jpg", "image/gif": "gif"}
RASTER = ("png", "webp", "jpg", "gif")


class FetchError(Exception):
    def __init__(self, message: str, code: int | None = None):
        super().__init__(message)
        self.code = code


# ── HTTP ──────────────────────────────────────────────────────────────────────────────────────

def http(url: str, accept: str | None = None) -> tuple[bytes, str, str]:
    """(body, content type, final URL) of a GET request."""
    scheme = urllib.parse.urlsplit(url).scheme.lower()
    if scheme not in ("http", "https"):
        raise FetchError(f"unsupported URL scheme {scheme!r} ({url})")
    headers = {"User-Agent": USER_AGENT}
    if accept:
        headers["Accept"] = accept
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=TIMEOUT) as r:
            final = r.geturl()
            if urllib.parse.urlsplit(final).scheme.lower() not in ("http", "https"):
                raise FetchError(f"redirected to unsupported URL scheme ({final})")
            data = r.read(MAX_DOWNLOAD + 1)
            if len(data) > MAX_DOWNLOAD:
                raise FetchError(f"response exceeds {MAX_DOWNLOAD // (1024 * 1024)} MB ({url})")
            return data, r.headers.get("Content-Type", ""), final
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = json.loads(e.read().decode("utf-8", "replace")).get("message", "")
        except (ValueError, AttributeError):
            pass
        raise FetchError(f"HTTP {e.code} {e.reason}{': ' + detail if detail else ''} ({url})", e.code) from None
    except urllib.error.URLError as e:
        raise FetchError(f"cannot reach {urllib.parse.urlsplit(url).netloc}: {e.reason} ({url})") from None
    except (TimeoutError, socket.timeout):
        raise FetchError(f"no answer within {TIMEOUT} s ({url})") from None


def http_json(url: str, accept: str | None = None):
    body = http(url, accept)[0]
    try:
        return json.loads(body.decode("utf-8-sig"))
    except ValueError:
        raise FetchError(f"not JSON: {url}") from None


def warn(message: str) -> None:
    print(f"warning: {message}", file=sys.stderr)


# ── Connectors ────────────────────────────────────────────────────────────────────────────────

def user_connector_dir(create: bool = False) -> Path:
    folder = paths.user_dir(create=create) / "connectors"
    if create:
        folder.mkdir(parents=True, exist_ok=True)
    return folder


def problems(c: dict) -> list[str]:
    out = []
    if not NAME_RE.match(str(c.get("name", ""))):
        out.append("name: lowercase letters, digits and hyphens")
    if c.get("type") not in TYPES:
        out.append(f"type: one of {', '.join(TYPES)}")
    if not c.get("license"):
        out.append("license: an SPDX identifier (NOASSERTION when unknown)")
    if c.get("type") == "jsdelivr-npm" and not (c.get("package") and c.get("dir") is not None):
        out.append("jsdelivr-npm needs package and dir")
    if c.get("type") == "jsdelivr-gh" and not (re.match(r"^[\w.-]+/[\w.-]+$", str(c.get("repo", "")))
                                              and c.get("dir") is not None):
        out.append("jsdelivr-gh needs repo (owner/name) and dir")
    if c.get("listing") not in (None, "jsdelivr", "github"):
        out.append("listing: jsdelivr or github")
    return out


def load_connectors() -> dict[str, dict]:
    found: dict[str, dict] = {}
    for origin, folder in (("built-in", BUILTIN_DIR), ("user", user_connector_dir())):
        if not folder.is_dir():
            continue
        for f in sorted(folder.glob("*.json")):
            try:
                c = json.loads(f.read_text(encoding="utf-8-sig"))
            except ValueError as e:
                warn(f"{f}: not valid JSON ({e}); skipped")
                continue
            c.setdefault("name", f.stem)
            bad = problems(c)
            if bad:
                warn(f"{f}: {'; '.join(bad)}; skipped")
                continue
            c["_origin"], c["_file"] = origin, str(f)
            found[c["name"]] = c
    return dict(sorted(found.items(), key=lambda kv: (kv[1].get("priority", 50), kv[0])))


def exts(c: dict) -> tuple[str, ...]:
    e = c.get("ext", "svg")
    return tuple(x.lower().lstrip(".") for x in ([e] if isinstance(e, str) else e))


def source_of(c: dict) -> str:
    t = c["type"]
    if t == "jsdelivr-npm":
        return f"npm {c['package']}@{c.get('version', 'latest')}/{c['dir']}"
    if t == "jsdelivr-gh":
        return f"github {c['repo']}@{c.get('ref', 'main')}/{c['dir']}"
    if t == "iconify":
        return "iconify " + (",".join(c.get("prefixes") or []) or "all sets")
    return "the site's own icon"


# ── Listings (jsDelivr, GitHub) ───────────────────────────────────────────────────────────────

def github_commit(repo: str, ref: str) -> str | None:
    if re.fullmatch(r"[0-9a-f]{40}", ref):
        return ref
    try:
        sha = http(f"{GITHUB_API}/repos/{repo}/commits/{urllib.parse.quote(ref)}",
                   "application/vnd.github.sha")[0].decode("ascii", "replace").strip()
        return sha if re.fullmatch(r"[0-9a-f]{40}", sha) else None
    except FetchError as e:
        warn(f"commit of {repo}@{ref} unknown ({e}); the branch is recorded instead")
        return None


def github_tree(repo: str, ref: str, folder: str) -> list[str]:
    """Paths of the files under folder, through the GitHub API (one request per path segment)."""
    sha, parts = ref, [p for p in folder.strip("/").split("/") if p]
    for part in parts:
        tree = http_json(f"{GITHUB_API}/repos/{repo}/git/trees/{sha}")
        entry = next((e for e in tree.get("tree", []) if e["path"] == part and e["type"] == "tree"), None)
        if not entry:
            raise FetchError(f"{repo}@{ref} has no folder {folder}")
        sha = entry["sha"]
    tree = http_json(f"{GITHUB_API}/repos/{repo}/git/trees/{sha}?recursive=1")
    if tree.get("truncated"):
        warn(f"{repo}/{folder}: the GitHub listing is truncated")
    prefix = "/".join(parts) + "/" if parts else ""
    return [prefix + e["path"] for e in tree.get("tree", []) if e["type"] == "blob"]


def strings(value) -> list[str]:
    if isinstance(value, str):
        return [s.strip() for s in value.split(",") if s.strip()]
    if isinstance(value, list):
        return [s for v in value for s in strings(v)]
    if isinstance(value, dict):
        return strings(value["title"]) if "title" in value else [s for v in value.values() for s in strings(v)]
    return []


def apply_metadata(c: dict, base: str, items: dict) -> None:
    """Titles and aliases from an index file of the package (metadata: path, id, title, aliases)."""
    meta = c.get("metadata")
    if not meta:
        return
    try:
        data = http_json(f"{base}/{meta['path'].lstrip('/')}")
    except FetchError as e:
        warn(f"{c['name']}: no titles ({e})")
        return
    if isinstance(data, dict) and meta.get("id") != "@key":
        data = data.get(meta.get("items", "icons"), [])
    rows = data.items() if isinstance(data, dict) else ((None, r) for r in data)
    for key, row in rows:
        if not isinstance(row, dict):
            continue
        ident = key if meta.get("id") == "@key" else row.get(meta.get("id", "slug"))
        if not isinstance(ident, str) or ident not in items:
            continue
        if meta.get("title") and isinstance(row.get(meta["title"]), str):
            items[ident]["t"] = row[meta["title"]]
        if meta.get("aliases"):
            items[ident]["a"] = sorted(set(strings(row.get(meta["aliases"]))))[:20]
    for ident, item in items.items():
        if "t" not in item:
            m = re.fullmatch(r"(.+)-(dark|light)", ident)
            if m and "t" in items.get(m.group(1), {}):
                item["t"] = f"{items[m.group(1)]['t']} ({m.group(2)})"


def fetch_listing(c: dict) -> dict:
    folder = str(c.get("dir", "")).strip("/")
    if c["type"] == "jsdelivr-npm":
        pkg = c["package"]
        spec = c.get("version", "latest")
        version = http_json(f"{JSDELIVR_DATA}/npm/{pkg}/resolved?specifier={urllib.parse.quote(spec)}").get("version")
        if not version:
            raise FetchError(f"npm package {pkg}@{spec} not found on jsDelivr")
        files = [f["name"].lstrip("/") for f in
                 http_json(f"{JSDELIVR_DATA}/npm/{pkg}@{version}?structure=flat").get("files", [])]
        info = {"version": version, "commit": None, "ref": None, "pin": version,
                "base": f"{JSDELIVR_CDN}/npm/{pkg}@{version}"}
    else:
        repo, ref = c["repo"], c.get("ref", "main")
        commit = github_commit(repo, ref)
        mode, files = c.get("listing", "jsdelivr"), None
        if mode == "jsdelivr":
            try:
                files = [f["name"].lstrip("/") for f in
                         http_json(f"{JSDELIVR_DATA}/gh/{repo}@{commit or ref}?structure=flat").get("files", [])]
            except FetchError as e:
                if e.code != 403:
                    raise
                warn(f"{c['name']}: jsDelivr refuses to list {repo} ({e}); listing through the GitHub API")
        if files is None:
            files = github_tree(repo, commit or ref, folder)
        pin = commit or ref
        info = {"version": None, "commit": commit, "ref": ref, "pin": pin, "base": f"{JSDELIVR_CDN}/gh/{repo}@{pin}"}
    wanted = exts(c)
    prefix = folder + "/" if folder else ""
    items: dict[str, dict] = {}
    for p in files:
        if not p.startswith(prefix) or "." not in p.rsplit("/", 1)[-1]:
            continue
        stem, ext = p[len(prefix):].rsplit(".", 1)
        if ext.lower() in wanted and stem not in items:
            items[stem] = {"p": p}
    if not items:
        raise FetchError(f"{c['name']}: no .{'/.'.join(wanted)} file under {folder or 'the root'} ({source_of(c)})")
    apply_metadata(c, info["base"], items)
    return {**info, "items": items}


def listing_key(c: dict) -> str:
    keys = ("type", "package", "version", "repo", "ref", "dir", "ext", "listing", "metadata")
    return json.dumps({k: c.get(k) for k in keys}, sort_keys=True)


def listing(c: dict, refresh: bool = False) -> dict:
    f = paths.cache_dir() / "connectors" / f"{c['name']}.json"
    cached = None
    if f.is_file():
        try:
            cached = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            cached = None
    if cached and cached.get("key") != listing_key(c):
        cached = None
    if cached and not refresh and time.time() - cached.get("fetched", 0) < CACHE_DAYS * 86400:
        return cached
    try:
        data = fetch_listing(c)
    except FetchError as e:
        if cached:
            warn(f"{c['name']}: listing not refreshed ({e}); using the one from "
                 f"{datetime.date.fromtimestamp(cached['fetched'])}")
            return cached
        raise
    data.update(key=listing_key(c), fetched=time.time())
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return data


def cache_age(c: dict) -> str:
    f = paths.cache_dir(create=False) / "connectors" / f"{c['name']}.json"
    if c["type"] not in ("jsdelivr-npm", "jsdelivr-gh"):
        return "live"
    if not f.is_file():
        return "not listed yet"
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return "unreadable cache"
    days = (time.time() - data.get("fetched", 0)) / 86400
    pin = data.get("version") or (data.get("commit") or data.get("ref") or "")[:12]
    return f"{len(data.get('items', {}))} files @{pin}, listed {days:.1f} days ago"


# ── Matching ──────────────────────────────────────────────────────────────────────────────────

def fold(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch)).lower()


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", fold(s))


def spelled(s: str) -> str:
    """Symbols spelled as Simple Icons slugs spell them (notepad++ -> notepadplusplus, .net -> dotnet)."""
    s = fold(s).replace("+", "plus").replace("&", "and").replace("#", "sharp")
    return re.sub(r"(^|(?<=[a-z0-9]))\.(?=[a-z0-9])", "dot", s)


def tokens(s: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", fold(s)) if t]


def strip_words(s: str) -> str:
    words = tokens(s)
    while len(words) > 1 and words[-1] in SUFFIX_WORDS:
        words.pop()
    return "".join(words)


def strip_tail(n: str) -> str:
    for tail in SUFFIX_TAILS:
        if n.endswith(tail) and len(n) - len(tail) >= 3:
            return n[:-len(tail)]
    return n


def query_forms(query: str) -> list[tuple[str, str, list[str]]]:
    forms = []
    for q in dict.fromkeys((query, spelled(query))):
        forms.append((norm(q), strip_words(q), tokens(q)))
    return [f for f in forms if f[0]]


def score(forms, candidate: str) -> int:
    cn = norm(candidate)
    if not cn:
        return 0
    cs = strip_tail(norm(strip_words(candidate)) or cn)
    best = 0
    for q, qs, words in forms:
        if cn == q:
            s = 100
        elif cn in (qs,) or cs in (q, qs):
            s = 90
        elif cn.startswith(q):
            s = 70 + round(10 * len(q) / len(cn))
        elif len(qs) >= 3 and cn.startswith(qs):
            s = 65 + round(10 * len(qs) / len(cn))
        elif q in cn:
            s = 50 + round(10 * len(q) / len(cn))
        elif len(cn) >= 3 and q.startswith(cn):
            s = 40 + round(10 * len(cn) / len(q))
        elif len(words) > 1 and all(w in cn for w in words):
            s = 35
        else:
            s = 0
        best = max(best, s)
    return best


def item_score(forms, ident: str, item: dict) -> int:
    best = max(score(forms, ident), score(forms, item.get("t", "")))
    for alias in item.get("a", []):
        best = max(best, score(forms, alias) - 5)
    return best


# ── Search ────────────────────────────────────────────────────────────────────────────────────

def looks_like_site(query: str) -> bool:
    return bool(re.match(r"^(https?://)?[\w-]+(\.[\w-]+)+(:\d+)?(/\S*)?$", query.strip(), re.I))


def host_of(target: str) -> str:
    target = target.strip()
    url = target if "://" in target else "https://" + target
    host = (urllib.parse.urlsplit(url).hostname or target).lower()
    return host[4:] if host.startswith("www.") and host.count(".") > 1 else host


def label(text, limit: int = 80) -> str:
    """A title, alias or name read from a public registry or web page, made safe to print: it is
    third-party data, shown as a label only. Control and format characters go (no terminal escapes,
    no hidden text), whitespace is folded, and the length is capped."""
    s = "".join(ch if ch.isprintable() else " " for ch in str(text or ""))
    s = " ".join(s.split())
    return s if len(s) <= limit else s[:limit - 1] + "…"


def hit(c: dict, ident: str, title: str, s: int, license_: str, mono: bool, **extra) -> dict:
    return {"ref": f"{c['name']}:{ident}", "connector": c["name"], "id": ident, "title": label(title), "score": s,
            "license": license_, "mono": mono, **extra}


def close_ids(query: str, items: dict, n: int) -> list[str]:
    """Ids spelled like the query (typos), best first."""
    by_norm: dict[str, str] = {}
    for i in items:
        by_norm.setdefault(norm(i), i)
    return [by_norm[k] for k in difflib.get_close_matches(norm(query), list(by_norm), n=n, cutoff=0.6)]


def ranked(query: str, items: dict, limit: int) -> list[tuple[int, str]]:
    forms = query_forms(query)
    scored = sorted(((item_score(forms, i, it), i) for i, it in items.items()), key=lambda x: (-x[0], len(x[1]), x[1]))
    found = [x for x in scored if x[0] > 0][:limit]
    return found or [(20, i) for i in close_ids(query, items, limit)]


def search_listing(c: dict, query: str, limit: int, refresh: bool) -> list[dict]:
    items = listing(c, refresh)["items"]
    return [hit(c, i, items[i].get("t", i), s, c["license"], bool(c.get("mono"))) for s, i in ranked(query, items, limit)]


def iconify_collections(prefixes) -> dict:
    return http_json(f"{ICONIFY_API}/collections?prefixes={urllib.parse.quote(','.join(prefixes))}")


def search_iconify(c: dict, query: str, forms, limit: int) -> list[dict]:
    words = tokens(spelled(query))
    while len(words) > 1 and words[-1] in SUFFIX_WORDS:
        words.pop()
    params = {"query": " ".join(words) or query, "limit": 64}
    if c.get("prefixes"):
        params["prefixes"] = ",".join(c["prefixes"])
    res = http_json(f"{ICONIFY_API}/search?{urllib.parse.urlencode(params)}")
    collections = res.get("collections", {})
    found = []
    for order, full in enumerate(res.get("icons", [])):
        prefix, name = full.split(":", 1)
        coll = collections.get(prefix, {})
        s = score(forms, name)
        if s <= 0:
            continue
        logo = coll.get("category") in LOGO_CATEGORIES
        lic = coll.get("license", {})
        found.append((-(s + (5 if logo else 0)), order, hit(
            c, f"{prefix}/{name}", f"{name} ({coll.get('name', prefix)})", s,
            lic.get("spdx") or lic.get("title") or "NOASSERTION", not coll.get("palette", False))))
    return [h for *_, h in sorted(found, key=lambda x: x[:2])][:limit]


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[dict] = []
        self.base: str | None = None

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "base" and a.get("href") and self.base is None:
            self.base = a["href"]
        elif tag == "link":
            self.links.append(a)
        elif tag == "meta" and a.get("name", "").lower() == "msapplication-tileimage" and a.get("content"):
            self.links.append({"rel": "msapplication-tileimage", "href": a["content"]})


def ext_of(url: str, mime: str = "") -> str:
    mime = mime.split(";")[0].strip().lower()
    if mime in MIME_EXT:
        return MIME_EXT[mime]
    suffix = Path(urllib.parse.urlsplit(url).path).suffix.lower().lstrip(".")
    return {"jpeg": "jpg"}.get(suffix, suffix) if suffix in ("svg", "png", "ico", "webp", "jpg", "jpeg", "gif") else ""


def largest(sizes: str) -> int:
    nums = [int(w) for w, _ in re.findall(r"(\d+)\s*[xX]\s*(\d+)", sizes or "")]
    return max(nums, default=0)


def site_candidates(target: str) -> tuple[str, str, list[dict]]:
    """(host, page URL, icons the page declares, best first)."""
    url = target.strip() if "://" in target else f"https://{target.strip()}/"
    body, ctype, final = http(url, "text/html,application/xhtml+xml")
    m = re.search(r"charset=([\w-]+)", ctype or "")
    html = body.decode(m.group(1) if m else "utf-8", "replace")
    parser = LinkParser()
    parser.feed(html)
    base = urllib.parse.urljoin(final, parser.base) if parser.base else final
    cands: dict[str, dict] = {}

    def add(href, kind, sizes="", mime="", mono=False, purpose=""):
        if not href or href.startswith("data:"):
            return
        u = urllib.parse.urljoin(base, href)
        e = ext_of(u, mime)
        size = largest(sizes) or (180 if kind == "apple-touch-icon" else 0)
        old = cands.get(u)
        if not old or size > old["size"]:
            cands[u] = {"url": u, "kind": kind, "ext": e, "size": size, "mono": mono, "purpose": purpose}

    manifest = None
    for link in parser.links:
        rels = set(link.get("rel", "").lower().split())
        if "manifest" in rels:
            manifest = urllib.parse.urljoin(base, link.get("href", ""))
        elif "mask-icon" in rels:
            add(link.get("href"), "mask-icon", mime="image/svg+xml", mono=True)
        elif rels & {"apple-touch-icon", "apple-touch-icon-precomposed"}:
            add(link.get("href"), "apple-touch-icon", link.get("sizes", ""), link.get("type", ""))
        elif rels & {"icon", "fluid-icon", "msapplication-tileimage"}:
            add(link.get("href"), "icon", link.get("sizes", ""), link.get("type", ""))
    if manifest:
        try:
            data = http_json(manifest)
            for icon in data.get("icons", []) if isinstance(data, dict) else []:
                purpose = str(icon.get("purpose", ""))
                href = urllib.parse.urljoin(manifest, icon.get("src", ""))
                add(href, "manifest", str(icon.get("sizes", "")), str(icon.get("type", "")),
                    "monochrome" in purpose, purpose)
        except FetchError as e:
            warn(f"web manifest skipped ({e})")
    fallback = urllib.parse.urljoin(final, "/favicon.ico")
    if fallback not in cands:
        cands[fallback] = {"url": fallback, "kind": "favicon", "ext": "ico", "size": 0, "mono": False, "purpose": ""}

    def rank(cd):
        e = cd["ext"]
        tier = (0 if e == "svg" and not cd["mono"] else 1 if e == "svg" else 2 if e in RASTER else 3 if e == "ico"
                else 4)
        return tier, "maskable" in cd["purpose"], -cd["size"]

    return host_of(final), final, sorted(cands.values(), key=rank)


def search_site(c: dict, query: str, limit: int) -> list[dict]:
    host, page, cands = site_candidates(query)
    out = []
    for i, cd in enumerate(cands[:limit], 1):
        ident = host if i == 1 else f"{host}@{i}"
        desc = f"{cd['kind']} {cd['ext'] or '?'}{' ' + str(cd['size']) + ' px' if cd['size'] else ''}"
        out.append(hit(c, ident, f"{host}: {desc}", 100 - i, c["license"], cd["mono"], url=cd["url"]))
    return out


def run_search(a) -> None:
    connectors = load_connectors()
    site = looks_like_site(a.query)
    if a.connector:
        names = [n.strip() for n in a.connector.split(",") if n.strip()]
        missing = [n for n in names if n not in connectors]
        if missing:
            sys.exit(f"Unknown connector(s): {', '.join(missing)}. Known: {', '.join(connectors)}")
        chosen = [connectors[n] for n in names]
    else:
        chosen = [c for c in connectors.values() if c["type"] != "website" or site]
    words = host_of(a.query).split(".")[-2] if site else a.query
    forms = query_forms(words)
    def _query_one(c: dict) -> tuple[list[dict], str | None]:
        try:
            if c["type"] == "website":
                return search_site(c, a.query, a.limit), None
            if c["type"] == "iconify":
                return search_iconify(c, words, forms, a.limit), None
            return search_listing(c, words, a.limit, a.refresh), None
        except FetchError as e:
            return [], f"{c['name']}: {e}"

    hits, errors = [], []
    if len(chosen) > 1:
        with ThreadPoolExecutor(max_workers=min(6, len(chosen))) as pool:
            results = list(pool.map(_query_one, chosen))
    else:
        results = [_query_one(c) for c in chosen]
    for c_hits, err in results:
        hits += c_hits
        if err:
            errors.append(err)
    if a.json:
        print(json.dumps({"query": a.query, "hits": hits, "errors": errors}, ensure_ascii=False, indent=2))
        return
    if hits:
        w = min(48, max(len(h["ref"]) for h in hits))
        t = min(40, max(len(h["title"]) for h in hits))
        print(f"{'ref':<{w}}  {'title':<{t}}  {'license':<16} color")
        for h in hits:
            print(f"{h['ref']:<{w}}  {h['title'][:t]:<{t}}  {h['license']:<16} {'mono' if h['mono'] else 'color'}"
                  + (f"  {h['url']}" if h.get("url") else ""))
    else:
        print(f"No match for {a.query!r}.")
    for e in errors:
        print(f"error: {e}", file=sys.stderr)


# ── Resolving a ref into a plan item ──────────────────────────────────────────────────────────

def safe_part(s: str) -> str:
    s = re.sub(r'[<>:"\\|?*\x00-\x1f]+', "-", s).strip(" .")
    return s or "_"


def file_id(c: dict, ident: str) -> str:
    """The id as a relative file path (no extension) inside the connector's folder."""
    if c["type"] == "website":
        return safe_part(ident.split("@")[0])
    return "/".join(safe_part(p) for p in ident.split("/") if p not in ("", ".", ".."))


def parse_ref(ref: str, connectors: dict) -> tuple[dict, str]:
    if ":" not in ref:
        raise FetchError(f"{ref!r}: a ref is <connector>:<id>, as search prints it")
    name, ident = ref.split(":", 1)
    if name not in connectors:
        raise FetchError(f"{ref!r}: unknown connector {name!r} (known: {', '.join(connectors)})")
    c = connectors[name]
    ident = ident.strip()
    if c["type"] == "iconify":
        ident = ident.replace(":", "/", 1) if "/" not in ident else ident
        if not re.fullmatch(r"[a-z0-9-]+/[a-z0-9-]+", ident):
            raise FetchError(f"{ref!r}: an Iconify id is <set>/<icon>, e.g. iconify:logos/firefox")
    if not ident:
        raise FetchError(f"{ref!r}: empty id")
    return c, ident


def fill(template: str, info: dict) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: str(info.get(m.group(1)) or m.group(0)), template or "")


def resolve(c: dict, ident: str, refresh: bool = False) -> dict:
    """Where an item comes from: url, ext, license, version/commit, mono."""
    if c["type"] in ("jsdelivr-npm", "jsdelivr-gh"):
        data = listing(c, refresh)
        items = data["items"]
        for e in exts(c):
            if ident.lower().endswith("." + e) and ident[:-len(e) - 1] in items:
                ident = ident[:-len(e) - 1]
        if ident not in items:
            lower = {k.lower(): k for k in items}
            if ident.lower() in lower:
                ident = lower[ident.lower()]
            else:
                close = [i for _, i in ranked(ident, items, 5)]
                raise FetchError(f"{c['name']}:{ident} not found."
                                 + (" Closest: " + ", ".join(f"{c['name']}:{k}" for k in close) if close else ""))
        p = items[ident]["p"]
        return {"id": ident, "url": f"{data['base']}/{urllib.parse.quote(p)}", "ext": p.rsplit(".", 1)[1].lower(),
                "title": label(items[ident].get("t", ident)), "license": c["license"],
                "license_url": fill(c.get("license_url", ""), data), "version": data.get("version"),
                "commit": data.get("commit"), "branch": data.get("ref") if c["type"] == "jsdelivr-gh" else None,
                "mono": bool(c.get("mono"))}
    if c["type"] == "iconify":
        prefix, name = ident.split("/", 1)
        coll = iconify_collections([prefix]).get(prefix)
        if not coll:
            raise FetchError(f"iconify: no icon set {prefix!r} (browse https://icon-sets.iconify.design)")
        data = http_json(f"{ICONIFY_API}/{prefix}.json?icons={urllib.parse.quote(name)}")
        if name not in data.get("icons", {}) and name not in data.get("aliases", {}):
            raise FetchError(f"iconify:{ident} not found (search it: logo_fetch.py search {name} --connector iconify)")
        lic = coll.get("license", {})
        return {"id": ident, "url": f"{ICONIFY_API}/{prefix}/{name}.svg?height=none", "ext": "svg",
                "title": label(f"{name} ({coll.get('name', prefix)})"), "collection": label(coll.get("name", prefix)),
                "license": lic.get("spdx") or lic.get("title") or "NOASSERTION", "license_url": lic.get("url", ""),
                "author": label(coll.get("author", {}).get("name")) or None, "author_url": coll.get("author", {}).get("url"),
                "version": coll.get("version"), "commit": None,
                "branch": None, "mono": not coll.get("palette", False)}
    target, _, pick = ident.partition("@")
    host, page, cands = site_candidates(target)
    index = int(pick) if pick.isdigit() else 1
    if not 1 <= index <= len(cands):
        raise FetchError(f"website:{ident}: {len(cands)} candidates only (see search {target})")
    cd = cands[index - 1]
    return {"id": host if index == 1 else f"{host}@{index}", "url": cd["url"], "ext": cd["ext"] or "png",
            "title": f"{host} ({cd['kind']})", "page": page, "license": c["license"],
            "license_url": c.get("license_url", ""), "version": None, "commit": None, "branch": None,
            "mono": cd["mono"]}


def third_party(root: Path) -> Path:
    return root / "_source" / "third-party"


def load_sources(folder: Path) -> dict:
    f = folder / "sources.json"
    if f.is_file():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            warn(f"{f} is not valid JSON; it will be rewritten")
    return {}


def plan_entries(entries: list[dict], connectors: dict, root: Path, refresh: bool) -> tuple[list[dict], list[str]]:
    plan, errors = [], []
    for e in entries:
        try:
            c, ident = parse_ref(e["ref"], connectors)
            info = resolve(c, ident, refresh)
            fid = file_id(c, info["id"])
            if c["type"] == "website" and "@" in info["id"]:
                fid = f"{fid}-{info['id'].split('@')[1]}"
            folder = third_party(root) / c["name"]
            dest = folder / f"{fid}.{info['ext']}"
            known = load_sources(folder).get("files", {}).get(f"{fid}.{info['ext']}")
            arts = e.get("art") or []
            arts = [s.strip() for s in (arts.split(",") if isinstance(arts, str) else arts) if s.strip()]
            if arts and not e.get("name"):
                raise FetchError(f"{e['ref']}: --art needs --name (the icon's name in series.json)")
            if e.get("emblem") and info["ext"] != "svg":
                raise FetchError(f"{e['ref']}: an emblem needs an SVG, this is a .{info['ext']}; vectorize it first "
                                 "(mono_logo.py), then import_glyph.py file <svg> --emblem ...")
            plan.append({**info, "connector": c["name"], "conn": c, "ref": f"{c['name']}:{info['id']}",
                         "file_id": fid, "dest": dest, "present": dest.is_file() and bool(known),
                         "name": e.get("name"), "art": arts, "emblem": e.get("emblem")})
        except FetchError as ex:
            errors.append(str(ex))
    return plan, errors


def license_targets(plan: list[dict], root: Path) -> list[tuple[Path, str, dict]]:
    """(LICENSE.txt, section heading, plan item) for every license not yet recorded."""
    seen, out = set(), []
    for p in plan:
        if p["present"]:
            continue
        f = third_party(root) / p["connector"] / "LICENSE.txt"
        heading = license_heading(p)
        if (f, heading) in seen:
            continue
        seen.add((f, heading))
        if not (f.is_file() and heading in f.read_text(encoding="utf-8", errors="replace")):
            out.append((f, heading, p))
    return out


def license_heading(p: dict) -> str:
    c = p["conn"]
    what = p.get("collection") or c.get("title", c["name"])
    return f"== {what}: {p['license']} =="


def print_plan(plan: list[dict], licenses, root: Path) -> None:
    todo = [p for p in plan if not p["present"]]
    print(f"Icons folder: {paths.describe_root(root)}")
    print(f"Plan: {len(todo)} file(s) to download, {len(plan) - len(todo)} already there.")
    for p in plan:
        rel = p["dest"].relative_to(root).as_posix()
        print(f"  {p['ref']}  ->  {rel}{'  (already downloaded)' if p['present'] else ''}")
        if not p["present"]:
            print(f"      from    {p['url']}")
        print(f"      license {p['license']}{'  ' + p['license_url'] if p['license_url'] else ''}")
        pin = [f"version {p['version']}"] if p.get("version") else []
        pin += [f"commit {p['commit'][:12]}"] if p.get("commit") else [f"branch {p['branch']}"] if p.get("branch") else []
        if pin and p["conn"]["type"] != "iconify":
            print(f"      pinned  {', '.join(pin)}")
        credit = p["conn"].get("credit")
        if credit:
            print(f"      credit  {credit}")
        then = [f"art {s}[{p['name']}]" for s in p["art"]] + ([f"emblem {p['emblem']}"] if p["emblem"] else [])
        if then:
            print(f"      then    {', '.join(then)}")
        if p["ext"] != "svg":
            print(f"      note    a .{p['ext']}: one-color styles need it vectorized (mono_logo.py)")
    for f, heading, p in licenses:
        src = p["license_url"] if p["license_url"] else "(name only)"
        print(f"  license text {src}  ->  {f.relative_to(root).as_posix()}")


# ── Downloading ───────────────────────────────────────────────────────────────────────────────

def sniff(data: bytes) -> str:
    head = data[:4096]
    if head.startswith(b"\x89PNG"):
        return "png"
    if head.startswith(b"\x00\x00\x01\x00"):
        return "ico"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head.startswith(b"\xff\xd8"):
        return "jpg"
    if head.startswith(b"GIF8"):
        return "gif"
    text = head.decode("utf-8", "replace").lower()
    if "<svg" in text:
        return "svg"
    return ""


def raw_license_url(url: str) -> str:
    m = re.match(r"https://github\.com/([^/]+)/([^/]+)/blob/(.+)$", url or "")
    return f"https://raw.githubusercontent.com/{m.group(1)}/{m.group(2)}/{m.group(3)}" if m else url


def license_body(p: dict) -> str:
    c = p["conn"]
    lines = []
    if p.get("collection"):
        lines.append(f"Icon set: {p['collection']}{' by ' + p['author'] if p.get('author') else ''}")
    if p.get("author_url") or c.get("homepage"):
        lines.append(f"Source: {p.get('author_url') or c['homepage']}")
    if c["type"] == "website":
        lines.append("Icons taken from the websites themselves (see sources.json): each is its owner's trademark, "
                     "for use on this PC only.")
    lines.append(f"License: {p['license']}" + (f" ({p['license_url']})" if p["license_url"] else ""))
    if c.get("credit"):
        lines.append(f"Credit: {c['credit']}")
    text = ""
    if p["license_url"]:
        try:
            body, ctype, _ = http(raw_license_url(p["license_url"]))
            if "html" not in ctype.lower():
                text = body.decode("utf-8", "replace").strip()
        except FetchError as e:
            warn(f"license text not downloaded ({e}); its URL is recorded")
    return "\n".join(lines) + ("\n\n" + text if text else "") + "\n"


def art_kind(sources: dict, connector: str, ext: str) -> str:
    want_dir, want_file = f"_source/third-party/{connector}", "{name}." + ext
    for k, v in sources.items():
        if v.get("dir") == want_dir and v.get("file") == want_file:
            return k
    base = connector if ext == "svg" else f"{connector}-{ext}"
    kind, n = base, 1
    while kind in sources:
        n += 1
        kind = f"{base}-dl" if n == 2 else f"{base}-dl{n}"
    return kind


def download(plan: list[dict], licenses, root: Path) -> int:
    today = datetime.date.today().isoformat()
    failures = 0
    for p in plan:
        if p["present"]:
            continue
        try:
            data, ctype, final = http(p["url"])
        except FetchError as e:
            print(f"error: {p['ref']}: {e}", file=sys.stderr)
            p["failed"] = True
            failures += 1
            continue
        kind = sniff(data)
        if not kind:
            print(f"error: {p['ref']}: {p['url']} is not an image ({ctype or 'unknown type'})", file=sys.stderr)
            p["failed"] = True
            failures += 1
            continue
        if kind != p["ext"]:
            p["ext"] = kind
            p["dest"] = p["dest"].with_name(f"{p['dest'].name.rsplit('.', 1)[0]}.{kind}")
        p["dest"].parent.mkdir(parents=True, exist_ok=True)
        p["dest"].write_bytes(data)
        folder = third_party(root) / p["connector"]
        record = load_sources(folder)
        c = p["conn"]
        record.setdefault("connector", c["name"])
        record.setdefault("title", c.get("title", c["name"]))
        record.setdefault("source", c.get("homepage") or source_of(c))
        record.setdefault("files", {})
        entry = {"id": p["id"], "ref": p["ref"], "url": p["url"], "license": p["license"],
                 "license_url": p["license_url"] or None, "version": p.get("version"), "commit": p.get("commit"),
                 "branch": p.get("branch"), "collection": p.get("collection"),
                 "page": p.get("page"), "retrieved": today, "sha256": hashlib.sha256(data).hexdigest(),
                 "name": p.get("name"), "credit": c.get("credit")}
        record["files"][f"{p['file_id']}.{p['ext']}"] = {k: v for k, v in entry.items() if v is not None}
        (folder / "sources.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        p["data"] = data
        print(f"Downloaded {p['ref']} -> {p['dest'].relative_to(root).as_posix()} ({len(data)} bytes)")
    for f, heading, p in licenses:
        if p.get("failed"):
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        old = f.read_text(encoding="utf-8", errors="replace") if f.is_file() else ""
        f.write_text(old + ("\n" if old else "") + heading + "\n" + license_body(p), encoding="utf-8")
        print(f"License recorded in {f.relative_to(root).as_posix()}")
    return failures


def apply_art(plan: list[dict], root: Path) -> None:
    jobs = [p for p in plan if p["art"] and p.get("name") and not p.get("failed")]
    if not jobs:
        return
    f = root / "_source" / "series.json"
    if not f.is_file():
        print(f"error: {f} not found: --art needs a series (folder_icons.py creates it)", file=sys.stderr)
        return
    series = json.loads(f.read_text(encoding="utf-8"))
    for p in jobs:
        for style in p["art"]:
            imp = series.setdefault("imports", {}).setdefault(style, {})
            sources = imp.setdefault("art_sources", {})
            kind = art_kind(sources, p["connector"], p["ext"])
            if kind not in sources:
                c = p["conn"]
                sources[kind] = {"dir": f"_source/third-party/{p['connector']}", "file": "{name}." + p["ext"],
                                 "license": c["license"] if c["type"] != "iconify" else
                                 "per icon set (see sources.json)", "source": c.get("homepage") or source_of(c)}
            imp.setdefault("art", {})[p["name"]] = f"{kind}:{p['file_id']}"
            print(f"series.json: imports.{style}.art[{p['name']}] = {kind}:{p['file_id']}")
    f.write_text(json.dumps(series, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    names = sorted({p["name"] for p in jobs})
    styles = sorted({s for p in jobs for s in p["art"]})
    print(f"Next: folder_icons.py {' '.join(names)} --style {styles[0]}"
          + (f" (and {', '.join(styles[1:])})" if len(styles) > 1 else ""))


def make_emblems(plan: list[dict], root: Path) -> None:
    jobs = [p for p in plan if p["emblem"] and not p.get("failed")]
    if not jobs:
        return
    import import_glyph
    for p in jobs:
        data = p.get("data") or p["dest"].read_bytes()
        try:
            import_glyph.emblem_from_svg(
                data.decode("utf-8", "replace"), p["emblem"], root, f"{p['title']} ({p['ref']})",
                p["license"], p["url"], {"license_url": p["license_url"] or None, "connector": p["connector"],
                                         "sha256": hashlib.sha256(data).hexdigest()})
        except (FileExistsError, ValueError) as e:
            print(f"error: emblem {p['emblem']}: {e}", file=sys.stderr)


def read_batch(path: str) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if isinstance(data, dict):
        data = data.get("items", [])
    out = []
    for i, e in enumerate(data):
        if isinstance(e, str):
            e = {"ref": e}
        if not isinstance(e, dict) or not e.get("ref"):
            sys.exit(f"{path}: item {i + 1} needs a ref")
        out.append(e)
    return out


def run_get(a) -> None:
    entries = []
    if a.batch:
        entries += read_batch(a.batch)
    if a.refs:
        if len(a.refs) > 1 and a.name:
            sys.exit("--name names one icon: give one ref, or use --batch")
        entries += [{"ref": r, "name": a.name, "art": a.art, "emblem": a.emblem} for r in a.refs]
    if not entries:
        sys.exit("Nothing to get: give refs (see search) or --batch plan.json")
    root = paths.resolve_root(a.root, a.scope)
    connectors = load_connectors()
    plan, errors = plan_entries(entries, connectors, root, a.refresh)
    for e in errors:
        print(f"error: {e}", file=sys.stderr)
    if not plan:
        sys.exit(1)
    licenses = license_targets(plan, root)
    print_plan(plan, licenses, root)
    needs = any(not p["present"] for p in plan)
    allowed = a.yes or paths.settings().get("downloads") == "allow"
    if needs and not allowed:
        print("\nNothing downloaded. Show this plan to the user; with their consent, run the same command "
              "again with --yes.")
        sys.exit(EXIT_PLAN)
    failures = download(plan, licenses, root) if needs else 0
    apply_art(plan, root)
    make_emblems(plan, root)
    if failures or errors:
        sys.exit(1)


# ── Connectors: list, add ─────────────────────────────────────────────────────────────────────

def run_connectors(a) -> None:
    connectors = load_connectors()
    if a.json:
        print(json.dumps([{k: v for k, v in c.items()} for c in connectors.values()], ensure_ascii=False, indent=2))
        return
    for c in connectors.values():
        print(f"{c['name']:<16} {c['type']:<13} {c['_origin']:<9} {c['license']:<12} "
              f"{'mono' if c.get('mono') else 'color':<5} {','.join(c.get('kinds', [])):<24} {source_of(c)}")
        print(f"{'':<16} {c.get('title', '')}; {cache_age(c)}")
    print(f"\nUser connectors: {user_connector_dir()}")


def run_add(a) -> None:
    c = {"name": a.name, "title": a.title or a.name, "type": a.type, "license": a.license,
         "license_url": a.license_url or "", "homepage": a.homepage or "",
         "kinds": [k.strip() for k in (a.kinds or "brand").split(",") if k.strip()], "mono": a.mono}
    if a.type == "jsdelivr-npm":
        c.update(package=a.package, version=a.version or "latest", dir=a.dir, ext=a.ext)
    elif a.type == "jsdelivr-gh":
        c.update(repo=a.repo, ref=a.ref or "main", dir=a.dir, ext=a.ext)
        if a.listing:
            c["listing"] = a.listing
    elif a.type == "iconify":
        c["prefixes"] = [p.strip() for p in (a.prefixes or "").split(",") if p.strip()]
    for key in ("credit", "note"):
        if getattr(a, key):
            c[key] = getattr(a, key)
    if a.priority is not None:
        c["priority"] = a.priority
    if a.metadata:
        try:
            c["metadata"] = json.loads(a.metadata)
        except ValueError as e:
            sys.exit(f"--metadata: not JSON ({e})")
    c = {k: v for k, v in c.items() if v is not None}
    bad = problems(c)
    if bad:
        sys.exit("Connector not written: " + "; ".join(bad))
    f = user_connector_dir(create=True) / f"{a.name}.json"
    if f.exists() and not a.force:
        sys.exit(f"{f} exists: --force replaces it")
    f.write_text(json.dumps(c, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    shadow = (BUILTIN_DIR / f"{a.name}.json").is_file()
    print(f"Connector written: {f}{' (it overrides the built-in one)' if shadow else ''}")
    print(f"Try it: logo_fetch.py search <name> --connector {a.name}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Finds and downloads brand and application logos.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("connectors", help="list the connectors")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("search", help="search logos across connectors")
    p.add_argument("query")
    p.add_argument("--connector", help="comma-separated connector names (default: all but website, "
                                       "plus website when the query is a domain)")
    p.add_argument("--limit", type=int, default=5, help="hits per connector (default 5)")
    p.add_argument("--json", action="store_true")
    p.add_argument("--refresh", action="store_true", help="list the sources again, ignoring the cache")
    p = sub.add_parser("get", help="download logos (plan only, exit 3, without consent)")
    p.add_argument("refs", nargs="*", help="<connector>:<id>, as search prints them")
    p.add_argument("--batch", help="JSON file: a list of {ref, name, art, emblem}")
    p.add_argument("--name", help="the icon's name in series.json (for --art)")
    p.add_argument("--art", help="styles whose imports.<style>.art maps the icon to this logo (comma-separated)")
    p.add_argument("--emblem", help="also turn the SVG into this new emblem")
    p.add_argument("--root", help="icons folder (default: the one paths.py finds)")
    p.add_argument("--scope", choices=("project", "global"))
    p.add_argument("--yes", action="store_true", help="the user agreed to the plan: download")
    p.add_argument("--refresh", action="store_true", help="list the sources again, ignoring the cache")
    p = sub.add_parser("add-connector", help="write a user connector")
    p.add_argument("--name", required=True)
    p.add_argument("--type", required=True, choices=TYPES)
    p.add_argument("--license", required=True, help="SPDX identifier")
    p.add_argument("--title")
    p.add_argument("--license-url")
    p.add_argument("--homepage")
    p.add_argument("--kinds", help="comma-separated: brand, app, pictogram, emoji")
    p.add_argument("--mono", action="store_true", help="single-color by design")
    p.add_argument("--package", help="jsdelivr-npm: package name")
    p.add_argument("--version", help="jsdelivr-npm: version or tag (default latest)")
    p.add_argument("--repo", help="jsdelivr-gh: owner/name")
    p.add_argument("--ref", help="jsdelivr-gh: branch, tag or commit (default main)")
    p.add_argument("--listing", choices=("jsdelivr", "github"), help="jsdelivr-gh: how to list the files")
    p.add_argument("--dir", help="folder holding the icons in the package or repository")
    p.add_argument("--ext", default="svg", help="file extension of the icons (default svg)")
    p.add_argument("--prefixes", help="iconify: comma-separated icon sets (default: all)")
    p.add_argument("--metadata", help='JSON: {"path": ..., "id": ..., "title": ..., "aliases": ...}')
    p.add_argument("--credit")
    p.add_argument("--note")
    p.add_argument("--priority", type=int, help="search order (lower first; built-ins 10 to 90)")
    p.add_argument("--force", action="store_true", help="replace an existing user connector")
    a = ap.parse_args()
    try:
        {"connectors": run_connectors, "search": run_search, "get": run_get, "add-connector": run_add}[a.cmd](a)
    except FetchError as e:
        sys.exit(f"error: {e}")


if __name__ == "__main__":
    main()
