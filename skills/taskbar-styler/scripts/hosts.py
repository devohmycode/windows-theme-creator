"""Detect, decide, download, and configure official taskbar material hosts.

Supported official GitHub releases:
- TranslucentTB/TranslucentTB (TranslucentTB-portable-x64.zip)
- ramensoftware/windhawk (windhawk_setup.exe)

Every download requires HTTPS on GitHub, a pinned repository and asset name,
and a sha256 digest published by the GitHub release API. Nothing is downloaded,
extracted, written, or launched unless explicitly authorized with --yes.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import subprocess
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlparse

TTB_EXE = "TranslucentTB.exe"
TTB_SETTINGS = "settings.json"
TTB_STORE_PREFIX = "28017CharlesMilette.TranslucentTB_"
WINDHAWK_EXE = "windhawk.exe"
WINDHAWK_MODS_KEY = r"SOFTWARE\Windhawk\Engine\Mods"
WINDHAWK_STYLER_CANDIDATES = ("windows-11-taskbar-styler", "taskbar-styler")

OFFICIAL = {
    "translucenttb": {
        "owner": "TranslucentTB",
        "repo": "TranslucentTB",
        "asset": "TranslucentTB-portable-x64.zip",
        "maxBytes": 20_000_000,
    },
    "windhawk": {
        "owner": "ramensoftware",
        "repo": "windhawk",
        "asset": "windhawk_setup.exe",
        "maxBytes": 40_000_000,
    },
}

ALLOWED_HOSTS = {
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "api.github.com",
}

# Pinned file layout from TranslucentTB/TranslucentTB release 2026.4 (TranslucentTB-portable-x64.zip).
TTB_ARCHIVE_FILES = {
    "Assets/SplashScreen.jpeg",
    "Assets/SplashScreen.scale-400.jpeg",
    "ExplorerHooks.dll",
    "ExplorerTAP.dll",
    "ProgramLog.dll",
    "resources.pri",
    "TranslucentTB.exe",
    "Xaml.dll",
}
TTB_REQUIRED_FILES = {"TranslucentTB.exe", "ExplorerTAP.dll"}
FORBIDDEN_SUFFIX = {".exe", ".dll", ".bat", ".ps1", ".cmd", ".js", ".vbs", ".msi"}
SKIP_DIRS = {"node_modules", ".git", "windows", "winsxs", "assembly"}
UNINSTALL_KEYS = (
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
    r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
)
USER_AGENT = "windows-theme-creator"

TTB_ACCENTS = {"normal", "opaque", "clear", "blur", "acrylic"}
TTB_VERBOSITIES = {"trace", "debug", "info", "warn", "err", "critical", "off"}
HEX_COLOR_RE = re.compile(r"^#([A-Fa-f0-9]{3}|[A-Fa-f0-9]{4}|[A-Fa-f0-9]{6}|[A-Fa-f0-9]{8})$")
RGB_HEX_RE = re.compile(r"^#?[A-Fa-f0-9]{6}$")

WINDOWS_PRESETS = (
    {
        "id": "accent-bar",
        "label": "Accent on Start and taskbar",
        "summary": "Show the theme accent on Start and the taskbar. Leave icon alignment unchanged.",
        "colorPrevalence": 1,
        "alignment": None,
    },
    {
        "id": "accent-left",
        "label": "Accent bar, left aligned",
        "summary": "Show the theme accent on Start and the taskbar and align taskbar icons to the left.",
        "colorPrevalence": 1,
        "alignment": "left",
    },
    {
        "id": "accent-center",
        "label": "Accent bar, centered",
        "summary": "Show the theme accent on Start and the taskbar and center taskbar icons.",
        "colorPrevalence": 1,
        "alignment": "center",
    },
    {
        "id": "keep",
        "label": "Keep current Windows settings",
        "summary": "Write nothing in the Windows settings layer.",
        "colorPrevalence": None,
        "alignment": None,
    },
)

TTB_PRESETS = (
    {
        "id": "tinted-acrylic",
        "label": "Tinted acrylic",
        "summary": "Acrylic desktop bar tinted with the preferred canvas at 25% alpha; opaque when maximized. Accent line off.",
        "needsColor": True,
        "desktop": {"accent": "acrylic", "colorRole": "canvas", "alpha": 0x40, "show_line": False},
        "maximized": {"enabled": True, "accent": "opaque", "colorRole": "canvas", "alpha": 0xFF, "show_line": False},
    },
    {
        "id": "clear-desktop",
        "label": "Clear desktop bar",
        "summary": "Transparent desktop bar; opaque canvas bar when a window is maximized. Accent line off.",
        "needsColor": True,
        "desktop": {"accent": "clear", "colorRole": "canvas", "alpha": 0x00, "show_line": False},
        "maximized": {"enabled": True, "accent": "opaque", "colorRole": "canvas", "alpha": 0xFF, "show_line": False},
    },
    {
        "id": "opaque-accent",
        "label": "Opaque accent bar",
        "summary": "Solid preferred accent color on desktop and when maximized. Accent line off.",
        "needsColor": True,
        "desktop": {"accent": "opaque", "colorRole": "accent", "alpha": 0xFF, "show_line": False},
        "maximized": {"enabled": True, "accent": "opaque", "colorRole": "accent", "alpha": 0xFF, "show_line": False},
    },
    {
        "id": "windows-default",
        "label": "Windows default material",
        "summary": "Normal desktop material, maximized appearance disabled, existing accent line left unchanged.",
        "needsColor": False,
        "desktop": {"accent": "normal"},
        "maximized": {"enabled": False},
    },
)

BLUR_REQUEST_PRESET = {
    "id": "blur",
    "label": "Tinted blur (Windows 10 / build 22000 only)",
    "summary": "Blur desktop bar (documented for Windows 10 and Windows 11 build 22000 only); opaque when maximized.",
    "needsColor": True,
    "desktop": {"accent": "blur", "colorRole": "canvas", "alpha": 0x40, "show_line": False},
    "maximized": {"enabled": True, "accent": "opaque", "colorRole": "canvas", "alpha": 0xFF, "show_line": False},
}

BLUR_LIMIT_NOTE = "TranslucentTB documents blur for Windows 10 and Windows 11 build 22000 only."
XAML_CONFLICT_NOTE = (
    "On current Windows 11, TranslucentTB loads ExplorerTAP.dll into explorer.exe through XAML diagnostics, "
    "and Windhawk's Windows 11 Taskbar Styler also attaches through XAML diagnostics. Only one consumer can attach at a time."
)
EXPLORER_TAP_RISK_NOTE = (
    "TranslucentTB loads ExplorerTAP.dll inside explorer.exe; Explorer has crashed in the field with ExplorerTAP.dll loaded. "
    "Use restore, quit TranslucentTB, or apply windows-default to return to the Windows taskbar."
)


def validate_url(url: str, owner: str | None = None, repo: str | None = None) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:
        raise ValueError(f"refusing a download that is not an official GitHub URL: {url}")
    if owner and repo and parsed.hostname == "github.com":
        prefix = f"/{owner}/{repo}/"
        if not parsed.path.startswith(prefix):
            raise ValueError(f"refusing a GitHub URL outside {owner}/{repo}")


def parse_digest(value: str | None) -> str:
    if not value or not value.startswith("sha256:") or len(value) != 7 + 64:
        raise ValueError("the official release did not publish a sha256 digest")
    digest = value.split(":", 1)[1].lower()
    if any(ch not in "0123456789abcdef" for ch in digest):
        raise ValueError("the published digest is not hexadecimal")
    return digest


def select_asset(product: str, assets: list[dict]) -> dict:
    if product not in OFFICIAL:
        raise ValueError(f"unknown product {product!r}")
    spec = OFFICIAL[product]
    matches = [asset for asset in assets if asset.get("name") == spec["asset"]]
    if len(matches) != 1:
        names = ", ".join(sorted(str(asset.get("name")) for asset in assets))
        raise ValueError(f"expected one {spec['asset']} asset, found: {names}")
    asset = matches[0]
    url = str(asset.get("browser_download_url") or "")
    validate_url(url, spec["owner"], spec["repo"])
    expected = f"https://github.com/{spec['owner']}/{spec['repo']}/releases/download/"
    if not url.startswith(expected):
        raise ValueError("the asset URL is not a GitHub release download")
    return {
        "name": spec["asset"],
        "url": url,
        "digest": parse_digest(asset.get("digest")),
        "size": int(asset.get("size") or 0),
        "tag": asset.get("tag"),
    }


def normalize_rgb(text: str) -> str:
    raw = text.strip()
    if not RGB_HEX_RE.fullmatch(raw):
        raise ValueError(f"expected #RRGGBB, got {text!r}")
    if not raw.startswith("#"):
        raw = "#" + raw
    return raw.upper()


def format_rrggbbaa(rgb_hex: str, alpha: int) -> str:
    if not 0 <= int(alpha) <= 255:
        raise ValueError(f"alpha must be 0..255, got {alpha!r}")
    base = normalize_rgb(rgb_hex)
    return f"{base}{int(alpha):02X}"


def validate_ttb_settings(document: object) -> None:
    """Validate a TranslucentTB settings.json object against the release schema."""
    if not isinstance(document, dict):
        raise ValueError("TranslucentTB settings.json must be a JSON object")

    def check_appearance(node: object, label: str, optional: bool = False) -> None:
        if not isinstance(node, dict):
            raise ValueError(f"{label} must be a JSON object")
        if optional and "enabled" in node and not isinstance(node["enabled"], bool):
            raise ValueError(f"{label}.enabled must be a boolean")
        if "accent" in node and node["accent"] not in TTB_ACCENTS:
            raise ValueError(f"{label}.accent has invalid value {node['accent']!r}")
        if "color" in node:
            color = node["color"]
            if not isinstance(color, str) or not HEX_COLOR_RE.fullmatch(color):
                raise ValueError(f"{label}.color is not a valid hex color: {color!r}")
        for flag in ("show_line", "show_peek"):
            if flag in node and not isinstance(node[flag], bool):
                raise ValueError(f"{label}.{flag} must be a boolean")
        if "blur_radius" in node:
            radius = node["blur_radius"]
            if isinstance(radius, bool) or not isinstance(radius, (int, float)) or not (0 <= radius <= 750):
                raise ValueError(f"{label}.blur_radius must be a number between 0 and 750")

    if "desktop_appearance" in document:
        check_appearance(document["desktop_appearance"], "desktop_appearance", optional=False)
    for key in (
        "visible_window_appearance",
        "maximized_window_appearance",
        "start_opened_appearance",
        "search_opened_appearance",
        "task_view_opened_appearance",
        "battery_saver_appearance",
    ):
        if key in document:
            check_appearance(document[key], key, optional=True)
    for flag in ("hide_tray", "disable_saving"):
        if flag in document and not isinstance(document[flag], bool):
            raise ValueError(f"{flag} must be a boolean")
    if "verbosity" in document and document["verbosity"] not in TTB_VERBOSITIES:
        raise ValueError(f"verbosity has invalid value {document['verbosity']!r}")


def read_ttb_settings(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return data


def _read_ttb_accent_safe(path: Path) -> str | None:
    try:
        data = read_ttb_settings(path)
    except ValueError:
        return None
    if not data:
        return None
    desktop = data.get("desktop_appearance")
    if not isinstance(desktop, dict):
        return None
    accent = desktop.get("accent")
    return str(accent) if isinstance(accent, str) else None


def merge_ttb_settings(existing: dict | None, preset_id: str, canvas: str | None = None, accent: str | None = None) -> tuple[dict, list[dict]]:
    """Merge only owned desktop_appearance and maximized_window_appearance fields."""
    preset = ttb_preset_by_id(preset_id)
    if existing is None:
        merged: dict = {}
    else:
        if not isinstance(existing, dict):
            raise ValueError("existing TranslucentTB settings.json must be a JSON object")
        merged = copy.deepcopy(existing)

    if preset["needsColor"]:
        if not canvas and not accent:
            raise ValueError(f"preset {preset_id!r} requires a theme profile or --color #RRGGBB")
        resolved_canvas = normalize_rgb(canvas or accent or "")
        resolved_accent = normalize_rgb(accent or canvas or "")
    else:
        resolved_canvas = None
        resolved_accent = None

    def pick_color(role: str, alpha: int) -> str:
        base = resolved_accent if role == "accent" else resolved_canvas
        return format_rrggbbaa(base or "", alpha)

    desktop_before = copy.deepcopy(merged.get("desktop_appearance")) if isinstance(merged.get("desktop_appearance"), dict) else {}
    max_before = copy.deepcopy(merged.get("maximized_window_appearance")) if isinstance(merged.get("maximized_window_appearance"), dict) else {}

    desktop_node = copy.deepcopy(desktop_before)
    max_node = copy.deepcopy(max_before)

    d_spec = preset["desktop"]
    desktop_node["accent"] = d_spec["accent"]
    if "colorRole" in d_spec:
        desktop_node["color"] = pick_color(d_spec["colorRole"], d_spec["alpha"])
    if "show_line" in d_spec:
        desktop_node["show_line"] = bool(d_spec["show_line"])

    m_spec = preset["maximized"]
    max_node["enabled"] = bool(m_spec["enabled"])
    if "accent" in m_spec:
        max_node["accent"] = m_spec["accent"]
    if "colorRole" in m_spec:
        max_node["color"] = pick_color(m_spec["colorRole"], m_spec["alpha"])
    if "show_line" in m_spec:
        max_node["show_line"] = bool(m_spec["show_line"])

    merged["desktop_appearance"] = desktop_node
    merged["maximized_window_appearance"] = max_node
    validate_ttb_settings(merged)

    diff = []
    for section, before, after, keys in (
        ("desktop_appearance", desktop_before, desktop_node, ("accent", "color", "show_line")),
        ("maximized_window_appearance", max_before, max_node, ("enabled", "accent", "color", "show_line")),
    ):
        for key in keys:
            if key not in after:
                continue
            prev = before.get(key)
            nxt = after.get(key)
            if prev != nxt:
                diff.append({"field": f"{section}.{key}", "from": prev, "to": nxt})
    return merged, diff


def windows_preset_by_id(preset_id: str) -> dict:
    for preset in WINDOWS_PRESETS:
        if preset["id"] == preset_id:
            return preset
    known = ", ".join(item["id"] for item in WINDOWS_PRESETS)
    raise ValueError(f"unknown Windows preset {preset_id!r}. Known presets: {known}")


def ttb_preset_by_id(preset_id: str) -> dict:
    if preset_id == "blur":
        return BLUR_REQUEST_PRESET
    for preset in TTB_PRESETS:
        if preset["id"] == preset_id:
            return preset
    known = ", ".join(item["id"] for item in TTB_PRESETS)
    raise ValueError(f"unknown TranslucentTB preset {preset_id!r}. Known presets: {known}")


def default_roots() -> list[Path]:
    roots = []
    for key in ("ProgramFiles", "ProgramFiles(x86)"):
        value = os.environ.get(key)
        if value:
            roots.append(Path(value))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        base = Path(local)
        for name in ("TranslucentTB", "Programs", "windows-theme-creator"):
            candidate = base / name
            if candidate.is_dir():
                roots.append(candidate)
    return roots


def default_packages_dir() -> Path | None:
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return None
    candidate = Path(local) / "Packages"
    return candidate if candidate.is_dir() else None


def default_windhawk_mod_dirs(reg, windhawk_files: list[str]) -> list[Path]:
    dirs: list[Path] = []
    storage = reg.read_value("HKLM", r"SOFTWARE\Windhawk", "StoragePath")
    if storage:
        dirs.append(Path(str(storage)) / "ModsSource")
    program_data = os.environ.get("PROGRAMDATA")
    if program_data:
        dirs.append(Path(program_data) / "Windhawk" / "ModsSource")
    for exe in windhawk_files:
        parent = Path(exe).parent
        dirs.append(parent / "Data" / "ModsSource")
        dirs.append(parent / "ModsSource")
    unique = []
    for folder in dirs:
        try:
            resolved = folder.resolve()
        except OSError:
            continue
        if resolved.is_dir() and resolved not in unique:
            unique.append(resolved)
    return unique


def scan_roots(roots: list[Path], names: set[str], max_depth: int) -> list[Path]:
    found = []
    folded = {name.casefold() for name in names}
    for root in roots:
        root = Path(root)
        if not root.is_dir():
            continue
        base = root.resolve()
        for dirpath, dirnames, filenames in os.walk(base):
            current = Path(dirpath)
            relative = current.relative_to(base)
            depth = 0 if str(relative) == "." else len(relative.parts)
            if depth >= max_depth:
                dirnames[:] = []
            else:
                dirnames[:] = [name for name in dirnames if name.casefold() not in SKIP_DIRS]
            for filename in filenames:
                if filename.casefold() in folded:
                    found.append(current / filename)
    return found


def classify_display_name(name: str) -> str | None:
    folded = name.casefold()
    if "translucenttb" in folded:
        return "translucenttb"
    if re.search(r"\bwindhawk\b", folded):
        return "windhawk"
    return None


def uninstall_hits(reg) -> list[dict]:
    hits = []
    for hive in ("HKLM", "HKCU"):
        for base in UNINSTALL_KEYS:
            for name in reg.subkeys(hive, base):
                path = base + "\\" + name
                display = str(reg.read_value(hive, path, "DisplayName") or "")
                kind = classify_display_name(display)
                if not kind:
                    continue
                hits.append({
                    "kind": kind,
                    "name": display,
                    "location": reg.read_value(hive, path, "InstallLocation") or "",
                    "icon": reg.read_value(hive, path, "DisplayIcon") or "",
                })
    return hits


def _existing_file(value: str | None, name: str) -> Path | None:
    if not value:
        return None
    path = Path(str(value).split(",")[0].strip().strip('"'))
    if path.is_file() and path.name.casefold() == name.casefold():
        return path.resolve()
    if path.is_dir():
        nested = scan_roots([path], {name}, 2)
        return nested[0].resolve() if nested else None
    return None


def _unique_paths(paths: list[Path]) -> list[Path]:
    seen: list[Path] = []
    for path in paths:
        try:
            resolved = path.resolve()
        except OSError:
            continue
        if resolved not in seen:
            seen.append(resolved)
    return seen


def running_ttb_executables() -> list[Path]:
    """Return paths of running TranslucentTB.exe processes on Windows."""
    if os.name != "nt":
        return []
    try:
        completed = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-Process -Name TranslucentTB -ErrorAction SilentlyContinue | ForEach-Object { $_.Path }",
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    paths = []
    for line in (completed.stdout or "").splitlines():
        text = line.strip()
        if text:
            paths.append(Path(text))
    return _unique_paths(paths)


def parse_windhawk_theme_options(source_text: str) -> list[dict]:
    """Parse theme $options from a Windhawk mod source's ==WindhawkModSettings== block."""
    start = source_text.find("==WindhawkModSettings==")
    end = source_text.find("==/WindhawkModSettings==")
    if start == -1 or end == -1 or end <= start:
        return []
    block = source_text[start:end]
    lines = block.splitlines()
    in_theme = False
    in_options = False
    options: list[dict] = []
    pending_key: str | None = None
    for raw in lines:
        stripped = raw.strip()
        if not in_theme:
            if re.match(r"^-\s*theme\s*:", stripped):
                in_theme = True
            continue
        if re.match(r"^-\s+[A-Za-z0-9_]+\s*:", raw.lstrip()) and not raw.startswith("  "):
            break
        if pending_key is not None:
            label = stripped.strip('"').strip("'")
            options.append({"id": pending_key, "label": label or pending_key})
            pending_key = None
            continue
        if not in_options:
            if stripped.startswith("$options:"):
                in_options = True
            continue
        if stripped.startswith("$") or (stripped.startswith("- ") and not raw.startswith("  ")):
            break
        m = re.match(r"^\s*-\s*(.+?)\s*:\s*(.*)$", raw)
        if not m:
            continue
        key = m.group(1).strip().strip('"').strip("'")
        val = m.group(2).strip().strip('"').strip("'")
        if not key:
            continue
        if val in (">-", ">", "|", "|-"):
            pending_key = key
            continue
        options.append({"id": key, "label": val or key})
    return options


def read_windhawk_styler_themes(mod_id: str, mod_dirs: list[Path]) -> list[dict]:
    filename = f"{mod_id}.wh.cpp"
    for folder in mod_dirs:
        candidate = Path(folder) / filename
        if candidate.is_file():
            try:
                text = candidate.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            parsed = parse_windhawk_theme_options(text)
            if parsed:
                return parsed
    return []


def detect(
    reg,
    roots: list[Path] | None = None,
    path_dirs: list[Path] | None = None,
    packages_dir: Path | None = None,
    running_exes: list[Path] | None = None,
    windhawk_mod_dirs: list[Path] | None = None,
) -> dict:
    search_roots = list(default_roots() if roots is None else roots)
    directories = list(path_dirs or [])
    pkg_root = default_packages_dir() if packages_dir is None else packages_dir
    running = running_ttb_executables() if running_exes is None else _unique_paths([Path(p) for p in running_exes])

    running_store = any("windowsapps" in str(exe).casefold() or TTB_STORE_PREFIX.casefold() in str(exe).casefold() for exe in running)
    running_portable_dirs = {
        exe.parent.resolve()
        for exe in running
        if "windowsapps" not in str(exe).casefold() and TTB_STORE_PREFIX.casefold() not in str(exe).casefold()
    }

    ttb_copies: list[dict] = []
    seen_settings: set[Path] = set()

    def add_copy(kind: str, settings_path: Path, exe_path: Path | None, is_running: bool) -> None:
        try:
            resolved_settings = settings_path.resolve()
        except OSError:
            resolved_settings = settings_path
        if resolved_settings in seen_settings:
            for item in ttb_copies:
                if Path(item["settingsPath"]) == resolved_settings:
                    if is_running:
                        item["running"] = True
                        item["active"] = True
                    if exe_path and not item["exePath"]:
                        item["exePath"] = str(exe_path)
            return
        seen_settings.add(resolved_settings)
        exists = resolved_settings.is_file()
        desktop_accent = _read_ttb_accent_safe(resolved_settings) if exists else None
        active = bool(is_running or (desktop_accent is not None and desktop_accent != "normal"))
        ttb_copies.append({
            "kind": kind,
            "settingsPath": str(resolved_settings),
            "settingsExists": exists,
            "exePath": str(exe_path) if exe_path else None,
            "running": bool(is_running),
            "desktopAccent": desktop_accent,
            "active": active,
        })

    # 1. Microsoft Store / MSIX packages
    if pkg_root and Path(pkg_root).is_dir():
        for entry in sorted(Path(pkg_root).iterdir()):
            if entry.is_dir() and entry.name.casefold().startswith(TTB_STORE_PREFIX.casefold()):
                roaming_settings = entry / "RoamingState" / TTB_SETTINGS
                store_exe = next(
                    (exe for exe in running if "windowsapps" in str(exe).casefold() or entry.name.casefold() in str(exe).casefold()),
                    None,
                )
                add_copy("store", roaming_settings, store_exe, running_store)

    # 2. Running portable executables
    for exe in running:
        if exe.parent.resolve() in running_portable_dirs:
            add_copy("portable", exe.parent / TTB_SETTINGS, exe, True)

    # 3. Uninstall entries and filesystem scans for portable TranslucentTB and Windhawk
    ttb_exes: list[Path] = []
    windhawk_exes: list[Path] = []
    for hit in uninstall_hits(reg):
        location = str(hit["location"] or hit["icon"] or "")
        if hit["kind"] == "translucenttb":
            found = _existing_file(location, TTB_EXE)
            if found:
                ttb_exes.append(found)
        else:
            found = _existing_file(location, WINDHAWK_EXE)
            if found:
                windhawk_exes.append(found)

    ttb_exes.extend(scan_roots(search_roots, {TTB_EXE}, 2))
    ttb_exes.extend(scan_roots(directories, {TTB_EXE}, 0))
    windhawk_exes.extend(scan_roots(search_roots, {WINDHAWK_EXE}, 2))
    windhawk_exes.extend(scan_roots(directories, {WINDHAWK_EXE}, 0))

    for exe in _unique_paths(ttb_exes):
        if exe.is_file():
            is_running = exe.parent.resolve() in running_portable_dirs
            add_copy("portable", exe.parent / TTB_SETTINGS, exe, is_running)

    # 4. Standalone settings.json directly inside explicitly scanned roots (only if valid TTB structure)
    for settings_candidate in scan_roots(search_roots, {TTB_SETTINGS}, 2):
        if settings_candidate.resolve() in seen_settings:
            continue
        try:
            parsed = read_ttb_settings(settings_candidate)
        except ValueError:
            continue
        if parsed and any(key in parsed for key in ("desktop_appearance", "maximized_window_appearance", "visible_window_appearance")):
            sibling_exe = settings_candidate.parent / TTB_EXE
            exe_path = sibling_exe.resolve() if sibling_exe.is_file() else None
            is_running = settings_candidate.parent.resolve() in running_portable_dirs
            add_copy("portable", settings_candidate, exe_path, is_running)

    ttb_installed = bool(ttb_copies)
    ttb_running = any(copy_item["running"] for copy_item in ttb_copies) or bool(running)
    ttb_active = bool(ttb_running or any(copy_item["active"] for copy_item in ttb_copies))
    ttb_idle = bool(ttb_installed and not ttb_active)

    # 5. Windhawk detection and styler mod inspection
    windhawk_files = [str(exe) for exe in _unique_paths(windhawk_exes) if exe.is_file()]
    mods = []
    for name in reg.subkeys("HKLM", WINDHAWK_MODS_KEY):
        base = WINDHAWK_MODS_KEY + "\\" + name
        disabled = reg.read_value("HKLM", base, "Disabled")
        mods.append({
            "id": name,
            "version": reg.read_value("HKLM", base, "Version"),
            "include": reg.read_value("HKLM", base, "Include"),
            "enabled": disabled in (None, 0),
        })
    windhawk_key = reg.exists("HKLM", r"SOFTWARE\Windhawk")
    windhawk_found = bool(windhawk_files or windhawk_key or mods)

    styler_mod = None
    for candidate_id in WINDHAWK_STYLER_CANDIDATES:
        styler_mod = next((item for item in mods if item["id"].casefold() == candidate_id), None)
        if styler_mod:
            break
    if styler_mod is None:
        styler_mod = next((item for item in mods if "taskbar-styler" in item["id"].casefold()), None)

    styler_installed = styler_mod is not None
    styler_enabled = bool(styler_mod and styler_mod["enabled"])
    styler_id = styler_mod["id"] if styler_mod else None
    current_wh_theme = None
    wh_themes: list[dict] = []
    if styler_id:
        settings_key = f"{WINDHAWK_MODS_KEY}\\{styler_id}\\Settings"
        raw_theme = reg.read_value("HKLM", settings_key, "theme")
        if raw_theme is not None:
            current_wh_theme = str(raw_theme)
        mod_dirs = default_windhawk_mod_dirs(reg, windhawk_files) if windhawk_mod_dirs is None else list(windhawk_mod_dirs)
        wh_themes = read_windhawk_styler_themes(styler_id, mod_dirs)

    return {
        "translucentTB": {
            "installed": ttb_installed,
            "running": ttb_running,
            "active": ttb_active,
            "idle": ttb_idle,
            "copies": ttb_copies,
        },
        "windhawk": {
            "found": windhawk_found,
            "files": windhawk_files,
            "mods": mods,
            "stylerId": styler_id,
            "stylerInstalled": styler_installed,
            "stylerEnabled": styler_enabled,
            "currentTheme": current_wh_theme,
            "themes": wh_themes,
        },
        "conflict": bool(ttb_active and styler_enabled),
    }


def decide_agent_path(found: dict) -> dict:
    """Apply the 6-line decision rule for the 'Choose for me' (agent) path."""
    ttb = found["translucentTB"]
    wh = found["windhawk"]

    if ttb["active"] and wh["stylerEnabled"]:
        return {
            "ruleLine": 1,
            "ruleReason": "TranslucentTB is active and the Windhawk taskbar styler mod is enabled; choose which host keeps the background.",
            "path": None,
            "host": None,
            "askHost": True,
            "notes": [XAML_CONFLICT_NOTE],
        }
    if ttb["installed"] and not wh["stylerEnabled"]:
        notes = []
        if ttb["idle"]:
            notes.append("TranslucentTB is installed but idle; the material appears when TranslucentTB is running.")
        return {
            "ruleLine": 2,
            "ruleReason": "TranslucentTB is installed and the Windhawk taskbar styler is not enabled; selected two layers with TranslucentTB.",
            "path": "two-layers",
            "host": "translucenttb",
            "askHost": False,
            "notes": notes,
        }
    if ttb["idle"] and wh["stylerEnabled"]:
        return {
            "ruleLine": 3,
            "ruleReason": "TranslucentTB is idle and the Windhawk taskbar styler is enabled; selected two layers with Windhawk and left the idle settings.json untouched.",
            "path": "two-layers",
            "host": "windhawk",
            "askHost": False,
            "notes": [
                "TranslucentTB is installed but idle; its settings.json is left untouched. Starting TranslucentTB later can fight the Windhawk mod.",
            ],
        }
    if wh["stylerEnabled"] and not ttb["installed"]:
        return {
            "ruleLine": 4,
            "ruleReason": "The Windhawk taskbar styler mod is enabled and TranslucentTB is not installed; selected two layers with Windhawk.",
            "path": "two-layers",
            "host": "windhawk",
            "askHost": False,
            "notes": [],
        }
    if wh["stylerInstalled"] and not wh["stylerEnabled"] and not ttb["installed"]:
        mod_id = wh["stylerId"] or "windows-11-taskbar-styler"
        return {
            "ruleLine": 5,
            "ruleReason": f"The Windhawk mod {mod_id} is installed but disabled and TranslucentTB is not installed; selected Windows settings without enabling the mod.",
            "path": "windows-settings",
            "host": None,
            "askHost": False,
            "notes": [f"Windhawk mod {mod_id} is disabled and left untouched."],
        }
    notes = ["A material host can be added later by answering the path question again."]
    if wh["found"] and not wh["stylerInstalled"]:
        notes.append("Windhawk is installed, but the Windows 11 Taskbar Styler mod is not installed from the Windhawk catalog.")
    return {
        "ruleLine": 6,
        "ruleReason": "No active material host was found; selected Windows settings only.",
        "path": "windows-settings",
        "host": None,
        "askHost": False,
        "notes": notes,
    }


def load_profile_text(theme_path: str | None) -> str:
    if not theme_path:
        return ""
    profile = json.loads(Path(theme_path).read_text(encoding="utf-8"))
    style_info = profile.get("style") if isinstance(profile.get("style"), dict) else {}
    components = profile.get("components") if isinstance(profile.get("components"), dict) else {}
    return " ".join(
        str(part)
        for part in (
            style_info.get("material") or "",
            components.get("windows") or "",
        )
    ).casefold()


def recommend_ttb_preset(theme_path: str | None, has_color: bool = False) -> str:
    if not theme_path and not has_color:
        return "windows-default"
    text = load_profile_text(theme_path)
    if not text:
        return "tinted-acrylic"
    if "acrylic" in text:
        return "tinted-acrylic"
    if "clear" in text or "transparent" in text:
        return "clear-desktop"
    if "glass" in text:
        return "tinted-acrylic"
    return "tinted-acrylic"


def select_ttb_copy(found: dict, copy_path: str | None = None) -> tuple[dict | None, bool]:
    """Return (selected_copy_or_None, needs_copy_question)."""
    copies = found["translucentTB"]["copies"]
    if not copies:
        return None, False
    if copy_path:
        target = Path(copy_path).resolve()
        for item in copies:
            if Path(item["settingsPath"]).resolve() == target:
                return item, False
        raise ValueError(f"requested TranslucentTB settings path was not found by detect: {copy_path}")
    if len(copies) == 1:
        return copies[0], False
    running_matches = [item for item in copies if item["running"]]
    if len(running_matches) == 1:
        return running_matches[0], False
    return None, True


def _option(option_id: str, label: str, detail: str, **extra) -> dict:
    item = {"id": option_id, "label": label, "detail": detail}
    item.update(extra)
    return item


def proposal(
    found: dict,
    theme: str | None = None,
    path: str | None = None,
    host: str | None = None,
    color: str | None = None,
    copy_path: str | None = None,
    ask_buttons: bool = False,
) -> dict:
    ttb = found["translucentTB"]
    wh = found["windhawk"]
    has_color_source = bool(theme or color)
    host_installed = bool(ttb["installed"] or wh["stylerInstalled"] or wh["found"])

    decision = decide_agent_path(found) if path == "agent" else None
    effective_path = decision["path"] if decision else path
    effective_host = host
    if effective_host is None and decision:
        effective_host = decision["host"]
    if effective_host is None and effective_path == "translucenttb":
        effective_host = "translucenttb"
    elif effective_host is None and effective_path == "two-layers":
        if ttb["active"] and wh["stylerEnabled"]:
            effective_host = None
        elif ttb["installed"] and not wh["stylerEnabled"]:
            effective_host = "translucenttb"
        elif wh["stylerEnabled"] and not ttb["active"]:
            effective_host = "windhawk"
        elif wh["stylerInstalled"] and not ttb["installed"]:
            effective_host = "windhawk"
        elif ttb["installed"]:
            effective_host = "translucenttb"
        elif wh["found"]:
            effective_host = "windhawk"

    questions: list[dict] = []

    # 1. path question
    recommended_path = "two-layers" if host_installed else "windows-settings"
    questions.append({
        "id": "path",
        "ask": path is None,
        "title": "How would you like to style the taskbar?",
        "options": [
            _option(
                "two-layers",
                "Windows settings and one material host",
                "Alignment and accent toggle plus one material host (TranslucentTB or Windhawk).",
                recommended=recommended_path == "two-layers",
            ),
            _option(
                "translucenttb",
                "TranslucentTB only",
                "Edit TranslucentTB settings.json only. Windows alignment and accent toggle stay unchanged.",
                recommended=False,
            ),
            _option(
                "windows-settings",
                "Windows settings only",
                "Alignment and Windows accent toggle only. No extra program required.",
                recommended=recommended_path == "windows-settings",
            ),
            _option(
                "agent",
                "Choose for me",
                "Apply the built-in decision rule from what is installed. Never downloads software.",
                recommended=False,
            ),
        ],
    })

    # 2. host conflict question
    both_painting = bool(ttb["active"] and wh["stylerEnabled"])
    explicit_starts_second = bool(
        (effective_path == "translucenttb" and wh["stylerEnabled"])
        or (host == "translucenttb" and wh["stylerEnabled"])
        or (host == "windhawk" and ttb["active"])
    )
    need_host_question = False
    if effective_path != "windows-settings":
        if both_painting and host is None:
            need_host_question = True
        elif explicit_starts_second and host is None:
            need_host_question = True
    questions.append({
        "id": "host",
        "ask": need_host_question,
        "title": "Both TranslucentTB and Windhawk Taskbar Styler paint the taskbar background. Which host should keep the background?",
        "options": [
            _option("translucenttb", "TranslucentTB", "Edit TranslucentTB settings.json and leave Windhawk untouched."),
            _option("windhawk", "Windhawk", "Use Windhawk Taskbar Styler and leave TranslucentTB untouched."),
        ],
    })

    # 3. install question
    install_options: list[dict] = []
    ask_install = False
    install_title = "A material host is not installed. What should be done?"
    if effective_path == "two-layers":
        if host is None and not ttb["installed"] and not wh["found"]:
            ask_install = True
            install_title = "Neither TranslucentTB nor Windhawk was found. What should be done?"
            install_options = [
                _option(
                    "install-translucenttb",
                    "Install TranslucentTB",
                    "Download and extract the official TranslucentTB portable zip from TranslucentTB/TranslucentTB.",
                    recommended=True,
                ),
                _option(
                    "install-windhawk",
                    "Install Windhawk",
                    "Download and launch the official Windhawk setup from ramensoftware/windhawk.",
                    recommended=False,
                ),
                _option(
                    "already-installed",
                    "Look in another folder",
                    "Ask for that folder and run propose again with --root.",
                    recommended=False,
                ),
                _option(
                    "windows-only",
                    "Continue with Windows settings only",
                    "Download nothing and style using Windows settings.",
                    recommended=False,
                ),
            ]
        elif effective_host == "translucenttb" and not ttb["installed"]:
            ask_install = True
            install_title = "TranslucentTB was not found. What should be done?"
            install_options = [
                _option(
                    "install-translucenttb",
                    "Install TranslucentTB",
                    "Download and extract the official TranslucentTB portable zip.",
                    recommended=True,
                ),
                _option("already-installed", "Look in another folder", "Run propose again with --root.", recommended=False),
                _option("windows-only", "Continue with Windows settings only", "Download nothing.", recommended=False),
            ]
        elif effective_host == "windhawk" and not wh["found"]:
            ask_install = True
            install_title = "Windhawk was not found. What should be done?"
            install_options = [
                _option(
                    "install-windhawk",
                    "Install Windhawk",
                    "Download and launch the official Windhawk setup.",
                    recommended=True,
                ),
                _option("already-installed", "Look in another folder", "Run propose again with --root.", recommended=False),
                _option("windows-only", "Continue with Windows settings only", "Download nothing.", recommended=False),
            ]
    elif effective_path == "translucenttb" and not ttb["installed"]:
        ask_install = True
        install_title = "TranslucentTB was not found. What should be done?"
        install_options = [
            _option(
                "install-translucenttb",
                "Install TranslucentTB",
                "Download and extract the official TranslucentTB portable zip from TranslucentTB/TranslucentTB.",
                recommended=True,
            ),
            _option("already-installed", "Look in another folder", "Ask for that folder and run propose again with --root.", recommended=False),
            _option("stop", "Stop", "Do not install anything and do not produce a material plan.", recommended=False),
        ]
    elif effective_path == "windhawk" and not wh["found"]:
        ask_install = True
        install_title = "Windhawk was not found. What should be done?"
        install_options = [
            _option(
                "install-windhawk",
                "Install Windhawk",
                "Download and launch the official Windhawk setup from ramensoftware/windhawk.",
                recommended=True,
            ),
            _option("already-installed", "Look in another folder", "Ask for that folder and run propose again with --root.", recommended=False),
            _option("stop", "Stop", "Do not install anything and do not produce a material plan.", recommended=False),
        ]
    questions.append({
        "id": "install",
        "ask": ask_install,
        "title": install_title,
        "options": install_options,
    })

    # 4. copy question (multiple TranslucentTB settings.json files without a single running disambiguator)
    _selected_copy, needs_copy = select_ttb_copy(found, copy_path)
    copy_relevant = effective_path != "windows-settings" and effective_host != "windhawk"
    questions.append({
        "id": "copy",
        "ask": bool(needs_copy and copy_relevant),
        "title": "Several TranslucentTB settings files were found. Which copy should be edited?",
        "options": [
            _option(
                item["settingsPath"],
                f"{item['kind'].title()} ({Path(item['settingsPath']).parent.name})",
                item["settingsPath"],
            )
            for item in ttb["copies"]
        ],
    })

    # 5. color question (when a material preset needs a tint and neither --theme nor --color was given)
    using_ttb = effective_host == "translucenttb" or effective_path == "translucenttb"
    ask_color = bool(using_ttb and not has_color_source and not ask_install and not need_host_question)
    questions.append({
        "id": "color",
        "ask": ask_color,
        "title": "No design profile or tint color was provided. Enter a #RRGGBB color, or keep the Windows material.",
        "options": [
            _option(
                "windows-default",
                "Keep the Windows material",
                "Set TranslucentTB to normal without a tint color.",
                recommended=True,
            ),
        ],
    })

    # 6. preset question (filtered by path/host)
    preset_options: list[dict] = []
    if effective_path == "windows-settings":
        for item in WINDOWS_PRESETS:
            preset_options.append(_option(
                item["id"],
                item["label"],
                item["summary"],
                recommended=item["id"] == "accent-bar",
                available=True,
            ))
    elif effective_host == "windhawk":
        preset_options.append(_option(
            "keep",
            "Keep the current Windhawk theme",
            "Leave the Windhawk Taskbar Styler theme setting unchanged.",
            recommended=True,
            available=True,
        ))
        for item in wh["themes"]:
            preset_options.append(_option(
                item["id"],
                item["label"],
                f"Select the installed Windhawk theme '{item['label']}'.",
                recommended=False,
                available=True,
            ))
    else:
        rec = recommend_ttb_preset(theme, has_color=has_color_source)
        for item in TTB_PRESETS:
            if item["needsColor"] and not has_color_source:
                continue
            preset_options.append(_option(
                item["id"],
                item["label"],
                item["summary"],
                recommended=item["id"] == rec,
                available=True,
            ))

    ask_preset = bool(effective_path is not None and not need_host_question and not ask_install)
    questions.append({
        "id": "preset",
        "ask": ask_preset,
        "title": "Which taskbar preset should be planned?",
        "options": preset_options,
    })

    # 7. buttons question (only when user explicitly mentions Search, Widgets, or Task View)
    questions.append({
        "id": "buttons",
        "ask": bool(ask_buttons),
        "title": "Which taskbar button visibility changes should be included?",
        "options": [
            _option("keep", "Keep current buttons", "Leave Search, Widgets, and Task View as Windows has them.", recommended=True),
            _option("hide-all", "Hide Search, Widgets, and Task View", "Set SearchboxTaskbarMode=0, TaskbarDa=0, and ShowTaskViewButton=0."),
            _option("minimal-search-icon", "Search icon only, hide Widgets and Task View", "Set SearchboxTaskbarMode=1, TaskbarDa=0, and ShowTaskViewButton=0."),
        ],
    })

    result = {
        "ok": True,
        "action": "propose",
        "found": found,
        "questions": questions,
    }
    if decision is not None:
        result["decision"] = decision
    return result


def _request(url: str, max_bytes: int) -> tuple[bytes, str]:
    validate_url(url)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        final = response.geturl()
        validate_url(final)
        data = response.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("the download is larger than the allowed size")
    return data, final


def fetch_release(product: str) -> dict:
    spec = OFFICIAL[product]
    url = f"https://api.github.com/repos/{spec['owner']}/{spec['repo']}/releases/latest"
    raw, _final = _request(url, 1_000_000)
    payload = json.loads(raw.decode("utf-8"))
    assets = payload.get("assets") or []
    for asset in assets:
        asset["tag"] = payload.get("tag_name")
    selected = select_asset(product, assets)
    if selected["size"] and selected["size"] > spec["maxBytes"]:
        raise ValueError("the published asset is larger than the allowed size")
    selected["htmlUrl"] = payload.get("html_url")
    return selected


def download(product: str, output: Path) -> dict:
    selected = fetch_release(product)
    data, final = _request(selected["url"], OFFICIAL[product]["maxBytes"])
    digest = hashlib.sha256(data).hexdigest()
    if digest != selected["digest"]:
        raise ValueError("the download digest does not match the GitHub release")
    output.mkdir(parents=True, exist_ok=True)
    target = output / selected["name"]
    target.write_bytes(data)
    sidecar = {
        "product": product,
        "name": selected["name"],
        "url": selected["url"],
        "finalUrl": final,
        "tag": selected["tag"],
        "digest": digest,
        "htmlUrl": selected["htmlUrl"],
    }
    target.with_suffix(target.suffix + ".source.json").write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "action": "download", "path": str(target), **sidecar}


def _load_sidecar(archive: Path, product: str) -> dict:
    sidecar_path = archive.with_suffix(archive.suffix + ".source.json")
    if not sidecar_path.is_file():
        raise ValueError("the file has no source record from download. Refusing to install it.")
    sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
    if sidecar.get("product") != product or sidecar.get("name") != OFFICIAL[product]["asset"]:
        raise ValueError("the source record does not match this product")
    validate_url(str(sidecar.get("url")), OFFICIAL[product]["owner"], OFFICIAL[product]["repo"])
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if digest != sidecar.get("digest"):
        raise ValueError("the file does not match its recorded digest")
    return sidecar


def assert_pe64(data: bytes, name: str, expect_dll: bool) -> None:
    if len(data) < 128 or data[:2] != b"MZ":
        raise ValueError(f"{name} is not a Windows executable")
    pe = int.from_bytes(data[0x3C:0x40], "little")
    if pe < 0 or pe + 24 > len(data) or data[pe:pe + 4] != b"PE\0\0":
        raise ValueError(f"{name} has no PE header")
    machine = int.from_bytes(data[pe + 4:pe + 6], "little")
    characteristics = int.from_bytes(data[pe + 22:pe + 24], "little")
    if machine != 0x8664:
        raise ValueError(f"{name} is not a 64-bit PE binary")
    is_dll = bool(characteristics & 0x2000)
    if expect_dll and not is_dll:
        raise ValueError(f"{name} is not a DLL")
    if not expect_dll and is_dll:
        raise ValueError(f"{name} is a DLL, expected an EXE")


def _ttb_zip_members(archive: Path) -> dict[str, bytes]:
    chosen: dict[str, zipfile.ZipInfo] = {}
    with zipfile.ZipFile(archive) as package:
        for info in package.infolist():
            name = info.filename.replace("\\", "/")
            if name.endswith("/"):
                continue
            parts = Path(name).parts
            if not parts or ".." in parts or name.startswith("/") or ":" in parts[0]:
                raise ValueError(f"archive path is not allowed: {name}")
            if name in TTB_ARCHIVE_FILES:
                rel = name
            else:
                suffix = Path(parts[-1]).suffix.casefold()
                if suffix in FORBIDDEN_SUFFIX:
                    raise ValueError(f"archive contains an unexpected program: {name}")
                continue
            if rel in chosen:
                raise ValueError(f"archive contains duplicate entry: {rel}")
            chosen[rel] = info
        missing = TTB_REQUIRED_FILES - set(chosen)
        if missing:
            raise ValueError("archive is missing required TranslucentTB files: " + ", ".join(sorted(missing)))
        return {rel: package.read(info) for rel, info in chosen.items()}


def extract_translucenttb(archive: Path, dest: Path) -> Path:
    members = _ttb_zip_members(archive)
    assert_pe64(members["TranslucentTB.exe"], "TranslucentTB.exe", expect_dll=False)
    assert_pe64(members["ExplorerTAP.dll"], "ExplorerTAP.dll", expect_dll=True)
    if dest.exists() and any(dest.iterdir()):
        raise ValueError(f"{dest} is not empty. Choose another --dest or remove it first.")
    dest.mkdir(parents=True, exist_ok=True)
    for rel, data in members.items():
        target = dest / Path(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return dest / TTB_EXE


def launch_installer(path: Path) -> int:
    completed = subprocess.run([str(path)], check=False)
    return int(completed.returncode)


def launch_translucenttb(exe: Path) -> int:
    subprocess.Popen([str(exe)], cwd=str(exe.parent))
    return 0


def install_translucenttb(archive: Path, dest: Path, launch: bool = False, launcher=None) -> dict:
    sidecar = _load_sidecar(archive, "translucenttb")
    exe = extract_translucenttb(archive, dest)
    launched = False
    if launch:
        run_fn = launcher or launch_translucenttb
        code = run_fn(exe)
        if code != 0:
            raise ValueError(f"TranslucentTB failed to start (exit {code})")
        launched = True
    return {
        "ok": True,
        "action": "install",
        "product": "translucenttb",
        "exe": str(exe),
        "settingsPath": str(dest / TTB_SETTINGS),
        "launched": launched,
        "tag": sidecar.get("tag"),
        "digest": sidecar.get("digest"),
        "notes": [XAML_CONFLICT_NOTE, EXPLORER_TAP_RISK_NOTE],
    }


def install_windhawk(installer: Path, launch=None) -> dict:
    sidecar = _load_sidecar(installer, "windhawk")
    run_fn = launch or launch_installer
    code = run_fn(installer)
    if code != 0:
        raise ValueError(f"the Windhawk setup returned {code}")
    return {
        "ok": True,
        "action": "install",
        "product": "windhawk",
        "installer": str(installer),
        "tag": sidecar.get("tag"),
        "digest": sidecar.get("digest"),
        "notes": [
            "Install Windows 11 Taskbar Styler from the Windhawk catalog before planning a Windhawk taskbar material.",
            XAML_CONFLICT_NOTE,
        ],
    }
