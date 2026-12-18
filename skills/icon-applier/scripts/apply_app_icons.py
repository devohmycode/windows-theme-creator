#!/usr/bin/env python3
"""Plan, preview, apply and restore icon series on Windows application shortcuts.

Supports two combinable shortcut scopes:
  - desktop: user Desktop and public Desktop (.lnk and .url shortcuts)
  - start-menu: user Start Menu and all-users Start Menu (.lnk and .url shortcuts)

Never modifies executable (.exe) binaries, never launches shortcuts, and records every
shortcut change in _source/assignments.json so restore puts original icons back.
"""
from __future__ import annotations

import argparse
import base64
import ctypes
from ctypes import wintypes
from datetime import datetime
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import uuid

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).resolve().parent
SHORTCUTS_SCRIPT = HERE / "shortcuts.ps1"
ROOT_ENV = "ICON_CREATOR_ROOT"
PROJECT_DIR = "Icons"
SERIES_MARKER = Path("_source") / "series.json"
ASSIGNMENTS_REL = Path("_source") / "assignments.json"
FOLDERID_PICTURES = "{33E28130-4E1E-4676-835A-98395C3BC3BB}"

VALID_SCOPES = ("desktop", "start-menu")
SCOPE_PLACES = {
    "desktop": ("Desktop", "PublicDesktop"),
    "start-menu": ("StartMenu", "StartMenuAll"),
}
PLACE_SCOPE = {place: scope for scope, places in SCOPE_PLACES.items() for place in places}

VENDOR_PREFIX_RE = re.compile(
    r"^(?:google|microsoft|windows|adobe|nvidia|msi|logi|logitech|mozilla|jetbrains|autodesk|oracle|valve)\s+",
    re.I,
)
VERSION_NOISE_RE = re.compile(
    r"\([^)]*\)|\[[^\]]*\]|\b(?:v?\d+(?:\.\d+)+|x64|x86|amd64|arm64|64-bit|32-bit)\b",
    re.I,
)

# Normalized ASCII token -> canonical icon name in a series.
ALIASES = {
    "googlechrome": "Chrome",
    "microsoftedge": "Edge",
    "msedge": "Edge",
    "mozillafirefox": "Firefox",
    "visualstudiocode": "VSCode",
    "code": "VSCode",
    "visualstudio": "VisualStudio",
    "devenv": "VisualStudio",
    "windowsterminal": "Terminal",
    "wt": "Terminal",
    "powershell": "PowerShell",
    "pwsh": "PowerShell",
    "notepadplusplus": "NotepadPlusPlus",
    "sublimetext": "Sublime",
    "7zip": "7Zip",
    "7zfm": "7Zip",
    "winword": "Word",
    "excel": "Excel",
    "powerpnt": "PowerPoint",
    "olk": "Outlook",
    "outlook": "Outlook",
    "msteams": "Teams",
    "msstore": "Store",
    "calc": "Calculator",
    "calculatrice": "Calculator",
    "parametres": "Settings",
    "blocnotes": "Notepad",
    "vlc": "VLC",
    "obs64": "OBS",
    "obsstudio": "OBS",
    "discord": "Discord",
    "spotify": "Spotify",
    "steam": "Steam",
    "blender": "Blender",
    "gimp": "GIMP",
    "inkscape": "Inkscape",
    "figma": "Figma",
    "gitbash": "Git",
    "githubdesktop": "GitHub",
    "dockerdesktop": "Docker",
    "postman": "Postman",
    "slack": "Slack",
    "notion": "Notion",
    "obsidian": "Obsidian",
    "telegram": "Telegram",
    "whatsapp": "WhatsApp",
    "brave": "Brave",
    "opera": "Opera",
    "vivaldi": "Vivaldi",
    "thunderbird": "Thunderbird",
    "keepassxc": "KeePassXC",
    "bitwarden": "Bitwarden",
    "1password": "1Password",
    "audacity": "Audacity",
    "handbrake": "HandBrake",
    "paintdotnet": "PaintDotNet",
    "everything": "Everything",
    "powertoys": "PowerToys",
}


def emit(document: dict) -> None:
    print(json.dumps(document, indent=2, ensure_ascii=False))


def known_folder(guid: str) -> Path | None:
    if sys.platform != "win32":
        return None

    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.DWORD),
            ("Data2", wintypes.WORD),
            ("Data3", wintypes.WORD),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    parsed = uuid.UUID(guid)
    raw = GUID(parsed.fields[0], parsed.fields[1], parsed.fields[2], (ctypes.c_ubyte * 8)(*parsed.bytes[8:]))
    out = ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(raw), 0, None, ctypes.byref(out)) != 0:
        return None
    try:
        return Path(out.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(out)


def pictures_dir() -> Path:
    return known_folder(FOLDERID_PICTURES) or Path.home() / "Pictures"


def is_series_root(path: Path) -> bool:
    return (path / SERIES_MARKER).is_file()


def has_ico_files(path: Path) -> bool:
    if not path.is_dir():
        return False
    if any(path.glob("*.ico")):
        return True
    for child in path.iterdir():
        if child.is_dir() and not child.name.startswith((".", "_")) and any(child.glob("*.ico")):
            return True
    return False


def resolve_root(explicit: str | Path | None = None, start: Path | None = None) -> Path:
    if explicit:
        path = Path(explicit).expanduser().resolve()
        if not path.is_dir():
            raise FileNotFoundError(f"Icons folder not found: {path}")
        return path
    env = os.environ.get(ROOT_ENV)
    if env:
        path = Path(env).expanduser().resolve()
        if not path.is_dir():
            raise FileNotFoundError(f"Icons folder from {ROOT_ENV} not found: {path}")
        return path
    here = Path(start or Path.cwd()).resolve()
    for candidate in (here, here / PROJECT_DIR):
        if is_series_root(candidate):
            return candidate
    global_dir = pictures_dir() / PROJECT_DIR
    if global_dir.is_dir():
        return global_dir
    raise FileNotFoundError(
        f"Icons folder not found: pass --root <folder>, set {ROOT_ENV}, "
        f"or place _source/series.json in {here} or {global_dir}."
    )


def read_json(path: Path, default):
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json_atomic(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def load_series(root: Path) -> dict:
    return read_json(root / SERIES_MARKER, {})


def discover_styles(root: Path, series: dict | None = None) -> list[dict]:
    series = series if series is not None else load_series(root)
    main_style = series.get("style")
    found: dict[str, dict] = {}
    for child in sorted(root.iterdir()):
        if not child.is_dir() or child.name.startswith((".", "_")):
            continue
        icos = sorted(p for p in child.glob("*.ico") if p.is_file())
        if icos:
            found[child.name] = {
                "name": child.name,
                "folder": str(child),
                "count": len(icos),
                "main": child.name == main_style,
            }
    root_icos = sorted(p for p in root.glob("*.ico") if p.is_file())
    if root_icos:
        if main_style and main_style not in found:
            found[main_style] = {
                "name": main_style,
                "folder": str(root),
                "count": len(root_icos),
                "main": True,
            }
        elif not found:
            found["default"] = {
                "name": "default",
                "folder": str(root),
                "count": len(root_icos),
                "main": True,
            }
    ordered = sorted(found.values(), key=lambda item: (not item["main"], item["name"].casefold()))
    return ordered


def resolve_style(root: Path, requested: str | None, series: dict | None = None) -> tuple[str, list[dict]]:
    series = series if series is not None else load_series(root)
    styles = discover_styles(root, series)
    if not styles:
        raise FileNotFoundError(f"No built .ico files found in {root}")
    names = {item["name"]: item for item in styles}
    if requested:
        if requested not in names:
            available = ", ".join(item["name"] for item in styles)
            raise ValueError(f"Unknown style {requested!r}. Available styles: {available}")
        return requested, styles
    main = series.get("style")
    if main and main in names:
        return main, styles
    return styles[0]["name"], styles


def load_catalog(root: Path, style: str, series: dict | None = None) -> dict[str, dict]:
    """Return {icon_name: {name, path, shape}} for a style, with root fallback for the main style."""
    series = series if series is not None else load_series(root)
    series_icons = series.get("icons") or {}
    main_style = series.get("style")
    dirs: list[Path] = []
    if style != "default":
        style_dir = root / style
        if style_dir.is_dir():
            dirs.append(style_dir)
    if style == "default" or not main_style or style == main_style:
        dirs.append(root)

    catalog: dict[str, dict] = {}
    seen: set[str] = set()
    for folder in dirs:
        for ico in sorted(folder.glob("*.ico")):
            if not ico.is_file():
                continue
            key = ico.stem.casefold()
            if key in seen:
                continue
            seen.add(key)
            meta = series_icons.get(ico.stem)
            shape = meta.get("shape", "folder") if isinstance(meta, dict) else None
            catalog[ico.stem] = {
                "name": ico.stem,
                "path": ico.resolve(),
                "shape": shape,
            }
    return catalog


def normalize_token(text: str) -> str:
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return "".join(ch for ch in ascii_only.casefold() if ch.isalnum())


def strip_noise(name: str) -> str:
    cleaned = VERSION_NOISE_RE.sub(" ", name or "")
    cleaned = VENDOR_PREFIX_RE.sub("", cleaned.strip())
    return " ".join(cleaned.split())


def parse_targets(raw_targets: list[str] | None) -> list[str]:
    if not raw_targets:
        return []
    result: list[str] = []
    for entry in raw_targets:
        for part in entry.split(","):
            token = part.strip().lower()
            if not token:
                continue
            if token == "all":
                for scope in VALID_SCOPES:
                    if scope not in result:
                        result.append(scope)
                continue
            if token not in VALID_SCOPES:
                raise ValueError(f"Unknown target scope {token!r}. Valid scopes: {', '.join(VALID_SCOPES)}")
            if token not in result:
                result.append(token)
    return result


def parse_overrides(raw_matches: list[str] | None) -> dict[str, str]:
    overrides: dict[str, str] = {}
    for entry in raw_matches or []:
        if "=" not in entry:
            raise ValueError(f"Invalid --match value {entry!r}; expected APP=ICON")
        left, right = entry.split("=", 1)
        left = left.strip()
        right = right.strip()
        if not left or not right:
            raise ValueError(f"Invalid --match value {entry!r}; expected APP=ICON")
        overrides[left.casefold()] = right
        norm = normalize_token(left)
        if norm:
            overrides[norm] = right
    return overrides


def load_assignments(root: Path) -> dict:
    state = read_json(root / ASSIGNMENTS_REL, None)
    if not isinstance(state, dict):
        return {"version": 1, "createdKeys": [], "assignments": []}
    state.setdefault("version", 1)
    state["createdKeys"] = list(state.get("createdKeys") or [])
    state["assignments"] = list(state.get("assignments") or [])
    return state


def prior_icon_map(state: dict) -> dict[str, dict]:
    by_path: dict[str, dict] = {}
    for entry in state.get("assignments", []):
        if entry.get("kind") != "program":
            continue
        target = entry.get("target")
        if target:
            by_path[str(target).casefold()] = entry
        for change in entry.get("changes") or []:
            path = change.get("path")
            if path:
                by_path[str(path).casefold()] = entry
    return by_path


def find_catalog_icon(token: str, catalog: dict[str, dict], *, allow_any_shape: bool = False) -> str | None:
    if not token:
        return None
    norm = normalize_token(token)
    if not norm:
        return None
    candidates = [norm]
    alias = ALIASES.get(norm)
    if alias:
        candidates.append(normalize_token(alias))

    def lookup(allowed_shapes: set[str | None]) -> str | None:
        for cand in candidates:
            for name, info in catalog.items():
                if info["shape"] in allowed_shapes and normalize_token(name) == cand:
                    return name
        return None

    # Prefer application tile icons and untyped .ico files first.
    hit = lookup({"tile", None})
    if hit:
        return hit
    if allow_any_shape:
        return lookup({"tile", "folder", "file", "drive", None})
    return None


def match_shortcut(
    shortcut: dict,
    catalog: dict[str, dict],
    overrides: dict[str, str] | None = None,
    prior: dict[str, dict] | None = None,
) -> tuple[str | None, str | None]:
    """Return (icon_name, match_reason) for one scanned shortcut."""
    if not shortcut.get("readable", True):
        return None, None

    overrides = overrides or {}
    path_key = str(shortcut.get("path") or "").casefold()
    name = str(shortcut.get("name") or "")
    name_key = name.casefold()
    norm_name = normalize_token(name)

    for key in (path_key, name_key, norm_name):
        if key and key in overrides:
            wanted = overrides[key]
            if wanted.casefold() in ("none", "skip", "-"):
                return None, "skipped-by-override"
            resolved = find_catalog_icon(wanted, catalog, allow_any_shape=True)
            if not resolved:
                raise ValueError(f"Override icon {wanted!r} for {name!r} not found in selected style")
            return resolved, "override"

    if prior and path_key in prior:
        old_icon = prior[path_key].get("icon")
        if old_icon:
            resolved = find_catalog_icon(old_icon, catalog, allow_any_shape=True)
            if resolved:
                return resolved, "existing-assignment"

    cleaned = strip_noise(name)
    exe = str(shortcut.get("exe") or "")
    first_word = cleaned.split()[0] if cleaned else ""

    checks = [
        (name, "exact-name"),
        (cleaned, "clean-name"),
        (exe, "exe-name"),
    ]
    if len(first_word) >= 4:
        checks.append((first_word, "first-word"))

    for candidate, reason in checks:
        hit = find_catalog_icon(candidate, catalog, allow_any_shape=False)
        if hit:
            return hit, reason
    return None, None


class PowerShellRunner:
    """Runs shortcuts.ps1 through pwsh or Windows PowerShell 5.1."""

    def __init__(self, script: Path = SHORTCUTS_SCRIPT, roots_file: Path | None = None):
        self.script = script
        self.roots_file = roots_file

    def _shell(self) -> str:
        for exe in ("pwsh", "powershell"):
            found = shutil.which(exe)
            if found:
                return found
        raise RuntimeError("Neither pwsh nor powershell was found on PATH.")

    def _run(self, action: str, *, batch: list[dict] | None = None, what_if: bool = False,
             restart_explorer: bool = False) -> dict:
        if sys.platform != "win32":
            raise RuntimeError("Applying Windows shortcuts requires Windows.")
        cmd = [self._shell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(self.script), action]
        if what_if:
            cmd.append("-WhatIf")
        if restart_explorer:
            cmd.append("-RestartExplorer")
        if self.roots_file:
            cmd.extend(["-RootsFile", str(self.roots_file)])

        with tempfile.TemporaryDirectory() as tmp:
            if batch is not None:
                batch_path = Path(tmp) / "batch.json"
                batch_path.write_text(json.dumps(batch, ensure_ascii=False), encoding="utf-8")
                cmd.extend(["-BatchFile", str(batch_path)])
            proc = subprocess.run(
                cmd,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()
            raise RuntimeError(f"shortcuts.ps1 {action} failed (exit {proc.returncode}): {detail}")
        text = (proc.stdout or "").strip()
        if not text:
            return {}
        return json.loads(text)

    def scan(self) -> dict:
        return self._run("scan")

    def inspect(self, items: list[dict]) -> dict:
        return self._run("inspect", batch=items)

    def apply(self, items: list[dict], *, what_if: bool = False) -> dict:
        return self._run("apply", batch=items, what_if=what_if)

    def restore(self, items: list[dict], *, what_if: bool = False) -> dict:
        return self._run("restore", batch=items, what_if=what_if)

    def refresh(self, *, what_if: bool = False, restart_explorer: bool = False) -> dict:
        return self._run("refresh", what_if=what_if, restart_explorer=restart_explorer)


def build_matches(
    scan_data: dict,
    catalog: dict[str, dict],
    overrides: dict[str, str] | None = None,
    prior: dict[str, dict] | None = None,
) -> tuple[list[dict], list[dict]]:
    matched: list[dict] = []
    unmatched: list[dict] = []
    for item in scan_data.get("items") or []:
        icon_name, reason = match_shortcut(item, catalog, overrides=overrides, prior=prior)
        if icon_name:
            ico_path = str(catalog[icon_name]["path"])
            matched.append({
                **item,
                "matchedIcon": icon_name,
                "iconPath": ico_path,
                "matchReason": reason,
                "alreadyApplied": str(item.get("icon") or "").casefold() == f"{ico_path},0".casefold(),
            })
        else:
            unmatched.append({
                "name": item.get("name"),
                "path": item.get("path"),
                "place": item.get("place"),
                "scope": item.get("scope"),
                "format": item.get("format"),
                "exe": item.get("exe"),
                "shared": bool(item.get("shared")),
                "packaged": bool(item.get("packaged")),
                "reason": reason or ("unreadable" if not item.get("readable", True) else "no-matching-icon"),
            })
    matched.sort(key=lambda row: (row["scope"], row["place"], row["name"].casefold(), row["path"].casefold()))
    unmatched.sort(key=lambda row: (row["scope"], row["place"], str(row["name"] or "").casefold()))
    return matched, unmatched


def summarize_scopes(scan_data: dict, matched: list[dict], unmatched: list[dict]) -> dict[str, dict]:
    summary: dict[str, dict] = {}
    all_items = scan_data.get("items") or []
    for scope in VALID_SCOPES:
        sc_all = [x for x in all_items if x.get("scope") == scope]
        sc_match = [x for x in matched if x.get("scope") == scope]
        sc_unmatched = [x for x in unmatched if x.get("scope") == scope]
        personal = [x for x in sc_match if not x.get("shared")]
        shared = [x for x in sc_match if x.get("shared")]
        needs_admin = [x for x in shared if x.get("requiresAdmin")]
        already = [x for x in sc_match if x.get("alreadyApplied")]
        summary[scope] = {
            "totalShortcuts": len(sc_all),
            "matched": len(sc_match),
            "personalMatched": len(personal),
            "sharedMatched": len(shared),
            "needsAdmin": len(needs_admin),
            "alreadyApplied": len(already),
            "unmatched": len(sc_unmatched),
        }
    return summary


def elevated_apply_command(root: Path, style: str, targets: list[str], overrides: list[str] | None = None) -> str:
    py = Path(sys.executable).name or "python"
    args = [
        f'"{Path(__file__).resolve()}"',
        "apply",
        "--root", f'"{root}"',
        "--style", f'"{style}"',
        "--targets", ",".join(targets),
        "--include-shared",
        "--yes",
    ]
    for item in overrides or []:
        args.extend(["--match", f'"{item}"'])
    joined = " ".join(args).replace("'", "''")
    return f"Start-Process {py} -Verb RunAs -Wait -ArgumentList '{joined}'"


def _ico_data_uri(ico_path: Path) -> str | None:
    try:
        raw = ico_path.read_bytes()
    except OSError:
        return None
    encoded = base64.b64encode(raw).decode("ascii")
    return f"data:image/x-icon;base64,{encoded}"


def render_preview_html(
    root: Path,
    style: str,
    styles: list[dict],
    summary: dict[str, dict],
    matched: list[dict],
    unmatched: list[dict],
) -> str:
    icon_uris: dict[str, str] = {}
    for row in matched:
        p = Path(row["iconPath"])
        if row["iconPath"] not in icon_uris:
            uri = _ico_data_uri(p)
            if uri:
                icon_uris[row["iconPath"]] = uri

    scope_titles = {
        "desktop": "Desktop shortcuts",
        "start-menu": "Start Menu shortcuts",
    }
    sections: list[str] = []
    for scope in VALID_SCOPES:
        stats = summary[scope]
        rows = [r for r in matched if r["scope"] == scope]
        cards = []
        for row in rows:
            uri = icon_uris.get(row["iconPath"], "")
            img = f'<img src="{uri}" alt="" width="36" height="36">' if uri else '<div class="placeholder">ICO</div>'
            badges = [f'<span class="badge">{html.escape(row["place"])}</span>']
            if row.get("requiresAdmin"):
                badges.append('<span class="badge warn">admin needed</span>')
            if row.get("alreadyApplied"):
                badges.append('<span class="badge ok">applied</span>')
            if row.get("packaged"):
                badges.append('<span class="badge warn">packaged</span>')
            cards.append(
                "<div class=\"card\">"
                f"{img}"
                "<div class=\"meta\">"
                f"<div class=\"name\">{html.escape(row['name'])}</div>"
                f"<div class=\"sub\">{html.escape(row['matchedIcon'])}.ico &middot; {html.escape(row['format'])}</div>"
                f"<div class=\"badges\">{''.join(badges)}</div>"
                "</div></div>"
            )
        body = "".join(cards) if cards else '<p class="empty">No matching shortcuts in this scope.</p>'
        sections.append(
            f"<section><h2>{scope_titles[scope]}</h2>"
            f"<p class=\"stats\">{stats['matched']} matched of {stats['totalShortcuts']} shortcuts "
            f"({stats['personalMatched']} personal, {stats['sharedMatched']} shared)</p>"
            f"<div class=\"grid\">{body}</div></section>"
        )

    style_pills = " ".join(
        f'<span class="pill{" active" if s["name"] == style else ""}">'
        f'{html.escape(s["name"])} ({s["count"]})</span>'
        for s in styles
    )
    unmatched_count = len(unmatched)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Icon Applier Preview - {html.escape(style)}</title>
<style>
  :root {{ color-scheme: dark light; font-family: "Segoe UI", system-ui, sans-serif; }}
  body {{ margin: 0; padding: 28px 32px; background: #14171c; color: #eef2f6; }}
  h1 {{ margin: 0 0 6px; font-size: 22px; font-weight: 600; }}
  .lead {{ margin: 0 0 18px; color: #9aa6b8; font-size: 13px; }}
  .pills {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 24px; }}
  .pill {{ padding: 4px 10px; border-radius: 999px; background: #1e242d; color: #c4cfde; font-size: 12px; }}
  .pill.active {{ background: #2b6cb0; color: #fff; font-weight: 600; }}
  section {{ margin-bottom: 28px; }}
  h2 {{ margin: 0 0 4px; font-size: 17px; }}
  .stats {{ margin: 0 0 12px; color: #9aa6b8; font-size: 13px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 12px; }}
  .card {{ display: flex; gap: 12px; align-items: center; padding: 12px; border-radius: 10px;
           background: #1c2129; border: 1px solid #2b323e; }}
  .card img {{ border-radius: 6px; flex: 0 0 auto; }}
  .placeholder {{ width: 36px; height: 36px; display: grid; place-items: center; background: #2b323e;
                  border-radius: 6px; font-size: 11px; }}
  .meta {{ min-width: 0; }}
  .name {{ font-size: 14px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .sub {{ font-size: 12px; color: #9aa6b8; margin-top: 2px; }}
  .badges {{ display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; }}
  .badge {{ font-size: 11px; padding: 2px 6px; border-radius: 5px; background: #293241; color: #d5dfec; }}
  .badge.ok {{ background: #1e4620; color: #a7f3a0; }}
  .badge.warn {{ background: #4a3415; color: #fcd34d; }}
  .empty {{ color: #9aa6b8; font-size: 13px; }}
  footer {{ margin-top: 16px; color: #7f8b9c; font-size: 12px; }}
</style>
</head>
<body>
  <h1>Icon Applier Preview</h1>
  <p class="lead">Collection: {html.escape(str(root))} &middot; Active style: {html.escape(style)} &middot; Unmatched shortcuts: {unmatched_count}</p>
  <div class="pills">{style_pills}</div>
  {''.join(sections)}
  <footer>Executable (.exe) binaries are never modified. Only selected shortcut scopes are updated and recorded for restore.</footer>
</body>
</html>
"""


def do_propose(args, runner: PowerShellRunner) -> tuple[int, dict]:
    root = resolve_root(args.root)
    series = load_series(root)
    style, styles = resolve_style(root, args.style, series)
    catalog = load_catalog(root, style, series)
    state = load_assignments(root)
    overrides = parse_overrides(args.match)

    scan_data = runner.scan()
    matched, unmatched = build_matches(scan_data, catalog, overrides=overrides, prior=prior_icon_map(state))
    summary = summarize_scopes(scan_data, matched, unmatched)

    questions: list[dict] = []
    if len(styles) > 1 and not args.style:
        questions.append({
            "id": "style",
            "ask": True,
            "multiSelect": False,
            "title": "Which icon series style should be applied?",
            "options": [
                {
                    "id": s["name"],
                    "label": s["name"],
                    "detail": f"{s['count']} icons" + (" (main style)" if s["main"] else ""),
                    "recommended": bool(s["main"]),
                }
                for s in styles
            ],
        })

    def scope_detail(scope_id: str, place_hint: str) -> str:
        s = summary[scope_id]
        base = f"{s['matched']} matched of {s['totalShortcuts']} shortcuts ({place_hint})."
        if s["needsAdmin"]:
            base += f" {s['needsAdmin']} shared shortcut(s) need elevation."
        return base

    questions.append({
        "id": "targets",
        "ask": True,
        "multiSelect": True,
        "title": "Where should the series icons be applied? (Combinable)",
        "options": [
            {
                "id": "desktop",
                "label": "Desktop shortcuts",
                "detail": scope_detail("desktop", "Desktop and Public Desktop"),
                "available": True,
                "matchedCount": summary["desktop"]["matched"],
                "recommended": summary["desktop"]["matched"] > 0,
            },
            {
                "id": "start-menu",
                "label": "Start Menu shortcuts",
                "detail": scope_detail("start-menu", "Start Menu Programs"),
                "available": True,
                "matchedCount": summary["start-menu"]["matched"],
                "recommended": summary["start-menu"]["matched"] > 0,
            },
        ],
    })

    preview_path = None
    if args.preview:
        preview = Path(args.preview).expanduser().resolve()
        preview.parent.mkdir(parents=True, exist_ok=True)
        preview.write_text(
            render_preview_html(root, style, styles, summary, matched, unmatched),
            encoding="utf-8",
        )
        preview_path = str(preview)

    return 0, {
        "ok": True,
        "action": "propose",
        "root": str(root),
        "style": style,
        "styles": styles,
        "isAdmin": bool(scan_data.get("isAdmin")),
        "summary": summary,
        "questions": questions,
        "matched": matched,
        "unmatchedCount": len(unmatched),
        "preview": preview_path,
        "notes": [
            "Only Desktop and Start Menu shortcuts (.lnk and .url) are modified.",
            "Application executable (.exe) files are never modified.",
        ],
    }


def _select_plan_items(
    matched: list[dict],
    targets: list[str],
    *,
    include_shared: bool,
    is_admin: bool,
) -> tuple[list[dict], list[dict]]:
    selected = [row for row in matched if row["scope"] in targets]
    writable: list[dict] = []
    skipped_admin: list[dict] = []
    for row in selected:
        if row.get("shared") and (not include_shared or not is_admin):
            skipped_admin.append(row)
        else:
            writable.append(row)
    return writable, skipped_admin


def do_plan(args, runner: PowerShellRunner) -> tuple[int, dict]:
    targets = parse_targets(args.targets)
    if not targets:
        raise ValueError("Specify --targets with desktop, start-menu, or desktop,start-menu.")
    root = resolve_root(args.root)
    series = load_series(root)
    style, _styles = resolve_style(root, args.style, series)
    catalog = load_catalog(root, style, series)
    state = load_assignments(root)
    overrides = parse_overrides(args.match)

    scan_data = runner.scan()
    is_admin = bool(scan_data.get("isAdmin"))
    matched, unmatched = build_matches(scan_data, catalog, overrides=overrides, prior=prior_icon_map(state))
    writable, skipped_admin = _select_plan_items(
        matched, targets, include_shared=bool(args.include_shared), is_admin=is_admin
    )

    batch = [
        {"path": row["path"], "iconPath": row["iconPath"], "format": row["format"]}
        for row in writable
    ]
    dry = runner.apply(batch, what_if=True) if batch else {"results": []}
    results_by_path = {r["path"].casefold(): r for r in dry.get("results") or []}

    planned_items = []
    for row in writable:
        res = results_by_path.get(row["path"].casefold(), {})
        planned_items.append({
            "name": row["name"],
            "path": row["path"],
            "place": row["place"],
            "scope": row["scope"],
            "format": row["format"],
            "icon": row["matchedIcon"],
            "iconPath": row["iconPath"],
            "status": res.get("status", "planned"),
            "previous": res.get("previous", row.get("icon")),
            "data": res.get("data", f"{row['iconPath']},0"),
            "packaged": bool(row.get("packaged")),
        })

    notes = []
    elevated = None
    if skipped_admin:
        elevated = elevated_apply_command(root, style, targets, args.match)
        notes.append(
            f"{len(skipped_admin)} shared shortcut(s) in Public Desktop or ProgramData require administrator rights."
        )
    if any(item["packaged"] for item in planned_items):
        notes.append(
            "Some shortcuts point to packaged Store apps without a target path; Windows may keep the package icon."
        )

    return 0, {
        "ok": True,
        "action": "plan",
        "root": str(root),
        "style": style,
        "targets": targets,
        "isAdmin": is_admin,
        "includeShared": bool(args.include_shared),
        "planned": planned_items,
        "skippedAdmin": [
            {
                "name": row["name"],
                "path": row["path"],
                "place": row["place"],
                "scope": row["scope"],
                "icon": row["matchedIcon"],
            }
            for row in skipped_admin
        ],
        "elevatedCommand": elevated,
        "unmatchedInScope": [u for u in unmatched if u["scope"] in targets],
        "notes": notes,
    }


def _record_applied_assignments(root: Path, state: dict, writable: list[dict], results: list[dict]) -> None:
    by_path = {r["path"].casefold(): r for r in results}
    existing_index: dict[tuple[str, str], dict] = {}
    for entry in state["assignments"]:
        key = (str(entry.get("kind") or ""), str(entry.get("target") or "").casefold())
        existing_index[key] = entry

    now = datetime.now().isoformat(timespec="seconds")
    updated = False
    for row in writable:
        res = by_path.get(row["path"].casefold())
        if not res or res.get("status") not in ("applied", "unchanged"):
            continue
        key = ("program", row["path"].casefold())
        old = existing_index.get(key)
        old_change = None
        if old:
            for ch in old.get("changes") or []:
                if str(ch.get("path") or "").casefold() == row["path"].casefold():
                    old_change = ch
                    break

        if res["status"] == "unchanged":
            if old_change:
                previous = old_change.get("previous")
                adopted = bool(old_change.get("adopted"))
            else:
                previous = None
                adopted = True
        else:
            if old_change and res.get("previous") == old_change.get("data"):
                previous = old_change.get("previous")
                adopted = bool(old_change.get("adopted"))
            else:
                previous = res.get("previous")
                adopted = False

        entry = {
            "kind": "program",
            "target": row["path"],
            "icon": row["matchedIcon"],
            "iconPath": row["iconPath"],
            "copy": False,
            "force": False,
            "desktop": False,
            "appliedAt": now,
            "iconApplier": True,
            "scope": row["scope"],
            "place": row["place"],
            "format": row["format"],
            "changes": [
                {
                    "type": "shortcut",
                    "path": row["path"],
                    "place": row["place"],
                    "format": row["format"],
                    "data": res.get("data", f"{row['iconPath']},0"),
                    "previous": previous,
                    "adopted": adopted,
                }
            ],
        }
        existing_index[key] = entry
        updated = True

    if updated:
        # Preserve non-matching assignments and replace updated ones cleanly.
        seen_keys: set[tuple[str, str]] = set()
        merged: list[dict] = []
        for entry in state["assignments"]:
            key = (str(entry.get("kind") or ""), str(entry.get("target") or "").casefold())
            if key in existing_index and key not in seen_keys:
                merged.append(existing_index[key])
                seen_keys.add(key)
        for key, entry in existing_index.items():
            if key not in seen_keys:
                merged.append(entry)
                seen_keys.add(key)
        state["assignments"] = merged
        write_json_atomic(root / ASSIGNMENTS_REL, state)


def do_apply(args, runner: PowerShellRunner) -> tuple[int, dict]:
    if not args.yes:
        raise ValueError("Pass --yes to apply shortcut icons after reviewing the plan.")
    targets = parse_targets(args.targets)
    if not targets:
        raise ValueError("Specify --targets with desktop, start-menu, or desktop,start-menu.")
    root = resolve_root(args.root)
    series = load_series(root)
    style, _styles = resolve_style(root, args.style, series)
    catalog = load_catalog(root, style, series)
    state = load_assignments(root)
    overrides = parse_overrides(args.match)

    scan_data = runner.scan()
    is_admin = bool(scan_data.get("isAdmin"))
    matched, _unmatched = build_matches(scan_data, catalog, overrides=overrides, prior=prior_icon_map(state))
    writable, skipped_admin = _select_plan_items(
        matched, targets, include_shared=bool(args.include_shared), is_admin=is_admin
    )

    batch = [
        {"path": row["path"], "iconPath": row["iconPath"], "format": row["format"]}
        for row in writable
    ]
    response = runner.apply(batch, what_if=False) if batch else {"results": []}
    results = response.get("results") or []
    _record_applied_assignments(root, state, writable, results)

    refreshed = None
    applied_count = sum(1 for r in results if r.get("status") == "applied")
    if applied_count > 0 and not args.no_refresh:
        refreshed = runner.refresh(what_if=False)

    elevated = elevated_apply_command(root, style, targets, args.match) if skipped_admin else None
    failed_count = sum(1 for r in results if r.get("status") == "failed")

    return (0 if failed_count == 0 else 1), {
        "ok": failed_count == 0,
        "action": "apply",
        "root": str(root),
        "style": style,
        "targets": targets,
        "applied": applied_count,
        "unchanged": sum(1 for r in results if r.get("status") == "unchanged"),
        "failed": failed_count,
        "skippedAdminCount": len(skipped_admin),
        "elevatedCommand": elevated,
        "results": results,
        "refresh": refreshed,
        "state": str(root / ASSIGNMENTS_REL),
    }


def _assignment_scope(entry: dict) -> str | None:
    if entry.get("scope") in VALID_SCOPES:
        return entry["scope"]
    place = entry.get("place")
    if place in PLACE_SCOPE:
        return PLACE_SCOPE[place]
    for change in entry.get("changes") or []:
        ch_place = change.get("place")
        if ch_place in PLACE_SCOPE:
            return PLACE_SCOPE[ch_place]
    return None


def _select_recorded_assignments(state: dict, targets: list[str]) -> list[dict]:
    selected = []
    for entry in state.get("assignments") or []:
        if not entry.get("iconApplier"):
            continue
        scope = _assignment_scope(entry)
        if targets and scope not in targets:
            continue
        selected.append(entry)
    return selected


def do_status(args, runner: PowerShellRunner) -> tuple[int, dict]:
    targets = parse_targets(args.targets)
    root = resolve_root(args.root)
    state = load_assignments(root)
    selected = _select_recorded_assignments(state, targets)

    inspect_req = []
    for entry in selected:
        for ch in entry.get("changes") or []:
            inspect_req.append({"path": ch["path"], "format": ch.get("format")})
    inspected = runner.inspect(inspect_req) if inspect_req else {"results": []}
    by_path = {r["path"].casefold(): r for r in inspected.get("results") or []}

    items = []
    for entry in selected:
        change = (entry.get("changes") or [{}])[0]
        path = change.get("path") or entry.get("target")
        live = by_path.get(str(path).casefold(), {})
        icon_exists = Path(entry.get("iconPath") or "").is_file()
        if not live.get("exists"):
            st = "missing-shortcut"
        elif not icon_exists:
            st = "missing-icon"
        elif live.get("current") == change.get("data"):
            st = "applied"
        else:
            st = "drifted"
        items.append({
            "target": path,
            "scope": _assignment_scope(entry),
            "place": entry.get("place") or change.get("place"),
            "icon": entry.get("icon"),
            "iconPath": entry.get("iconPath"),
            "status": st,
            "current": live.get("current"),
            "expected": change.get("data"),
        })

    return 0, {
        "ok": True,
        "action": "status",
        "root": str(root),
        "targets": targets or list(VALID_SCOPES),
        "count": len(items),
        "items": items,
    }


def do_restore(args, runner: PowerShellRunner) -> tuple[int, dict]:
    targets = parse_targets(args.targets)
    root = resolve_root(args.root)
    state = load_assignments(root)
    selected = _select_recorded_assignments(state, targets)

    batch = []
    for entry in selected:
        for ch in entry.get("changes") or []:
            batch.append({
                "path": ch["path"],
                "expected": ch.get("data", ""),
                "previous": ch.get("previous"),
                "adopted": bool(ch.get("adopted")),
                "format": ch.get("format") or entry.get("format"),
            })

    dry_run = not args.yes
    response = runner.restore(batch, what_if=dry_run) if batch else {"results": []}
    results = response.get("results") or []
    by_path = {r["path"].casefold(): r for r in results}

    refreshed = None
    if not dry_run and selected:
        remaining = []
        selected_ids = {id(entry) for entry in selected}
        for entry in state["assignments"]:
            if id(entry) not in selected_ids:
                remaining.append(entry)
                continue
            kept_changes = []
            for ch in entry.get("changes") or []:
                res = by_path.get(ch["path"].casefold(), {})
                if res.get("status") in ("failed", "planned"):
                    kept_changes.append(ch)
            if kept_changes:
                entry["changes"] = kept_changes
                remaining.append(entry)
        state["assignments"] = remaining
        write_json_atomic(root / ASSIGNMENTS_REL, state)
        if any(r.get("status") == "restored" for r in results) and not args.no_refresh:
            refreshed = runner.refresh(what_if=False)

    failed = sum(1 for r in results if r.get("status") == "failed")
    return (0 if failed == 0 else 1), {
        "ok": failed == 0,
        "action": "restore",
        "dryRun": dry_run,
        "root": str(root),
        "targets": targets or list(VALID_SCOPES),
        "restored": sum(1 for r in results if r.get("status") == "restored"),
        "planned": sum(1 for r in results if r.get("status") == "planned"),
        "left": sum(1 for r in results if r.get("status") == "left"),
        "gone": sum(1 for r in results if r.get("status") == "gone"),
        "failed": failed,
        "results": results,
        "refresh": refreshed,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    def add_common(sub):
        sub.add_argument("--root", help="Icon collection folder (contains _source/series.json or .ico files)")
        sub.add_argument("--roots-file", help=argparse.SUPPRESS)

    propose = commands.add_parser("propose", help="Scan shortcuts and return combinable scope questions")
    add_common(propose)
    propose.add_argument("--style", help="Built icon style to match")
    propose.add_argument("--preview", help="Write an offline HTML preview to this path")
    propose.add_argument("--match", action="append", default=[], help="Override mapping as APP=ICON (or APP=skip)")

    plan = commands.add_parser("plan", help="Dry-run shortcut icon updates for selected scopes")
    add_common(plan)
    plan.add_argument("--style", help="Built icon style to apply")
    plan.add_argument("--targets", action="append", required=True,
                      help="Combinable scopes: desktop, start-menu, or desktop,start-menu")
    plan.add_argument("--include-shared", action="store_true",
                      help="Include Public Desktop and ProgramData Start Menu shortcuts (requires elevation)")
    plan.add_argument("--match", action="append", default=[], help="Override mapping as APP=ICON (or APP=skip)")

    apply_cmd = commands.add_parser("apply", help="Apply icon series to selected shortcut scopes")
    add_common(apply_cmd)
    apply_cmd.add_argument("--style", help="Built icon style to apply")
    apply_cmd.add_argument("--targets", action="append", required=True,
                           help="Combinable scopes: desktop, start-menu, or desktop,start-menu")
    apply_cmd.add_argument("--include-shared", action="store_true",
                           help="Include Public Desktop and ProgramData Start Menu shortcuts (requires elevation)")
    apply_cmd.add_argument("--match", action="append", default=[], help="Override mapping as APP=ICON (or APP=skip)")
    apply_cmd.add_argument("--yes", action="store_true", help="Confirm writing the planned shortcut updates")
    apply_cmd.add_argument("--no-refresh", action="store_true", help="Skip Explorer icon cache notification")

    status = commands.add_parser("status", help="Inspect applied shortcut icons against recorded state")
    add_common(status)
    status.add_argument("--targets", action="append", default=[], help="Optional scope filter")

    restore = commands.add_parser("restore", help="Plan or restore original icons recorded by icon-applier")
    add_common(restore)
    restore.add_argument("--targets", action="append", default=[], help="Optional scope filter")
    restore.add_argument("--yes", action="store_true", help="Confirm restoring original icons (dry-run without --yes)")
    restore.add_argument("--no-refresh", action="store_true", help="Skip Explorer icon cache notification")

    return parser


def dispatch(argv: list[str] | None = None, runner: PowerShellRunner | None = None) -> tuple[int, dict]:
    parser = build_parser()
    args = parser.parse_args(argv)
    if runner is None:
        roots_file = Path(args.roots_file) if getattr(args, "roots_file", None) else None
        runner = PowerShellRunner(roots_file=roots_file)
    handlers = {
        "propose": do_propose,
        "plan": do_plan,
        "apply": do_apply,
        "status": do_status,
        "restore": do_restore,
    }
    return handlers[args.command](args, runner)


def main(argv: list[str] | None = None) -> int:
    try:
        code, doc = dispatch(argv)
    except Exception as exc:
        emit({"ok": False, "error": str(exc)})
        return 1
    emit(doc)
    return code


if __name__ == "__main__":
    sys.exit(main())
