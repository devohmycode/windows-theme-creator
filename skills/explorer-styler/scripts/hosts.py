"""Find, install and configure the official ExplorerBlurMica and Windhawk releases.

Downloads are accepted only from the GitHub release assets of Maplespe/ExplorerBlurMica
and ramensoftware/windhawk. Each asset must publish a sha256 digest, and the bytes
are checked before they are saved. Nothing is downloaded or launched unless the
command includes --yes after the user has chosen that install.
"""

from __future__ import annotations

import hashlib
import json
import os
from html import escape
import re
import subprocess
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import explorer_style as style

EBM_DLL = "ExplorerBlurMica.dll"
WINDHAWK_EXE = "windhawk.exe"
OFFICIAL = {
    "explorer-blur-mica": {
        "owner": "Maplespe",
        "repo": "ExplorerBlurMica",
        "asset": "Release_x64.zip",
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
EXTRACT = {"ExplorerBlurMica.dll", "config.ini", "ReadMe.txt"}
SKIP_ARCHIVE = {"register.cmd", "uninstall.cmd"}
FORBIDDEN_SUFFIX = {".exe", ".dll", ".bat", ".ps1", ".cmd", ".js", ".vbs", ".msi"}
SKIP_DIRS = {"node_modules", ".git", "windows", "winsxs", "assembly"}
UNINSTALL_KEYS = (
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
    r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
)
USER_AGENT = "windows-theme-creator"
PRESETS = (
    {
        "id": "mica-clear",
        "label": "Mica with clear Explorer bars",
        "summary": "ExplorerBlurMica mica, with the address bar, scrollbar and WinUI bar cleared.",
        "ebm": {"effect": "mica", "clearAddress": True, "clearBarBg": True, "clearWinUIBg": True, "showLine": False,
                "light": (220, 220, 220, 160), "dark": (0, 0, 0, 120)},
        "windhawk": [],
    },
    {
        "id": "acrylic-glass",
        "label": "Acrylic glass",
        "summary": "ExplorerBlurMica acrylic with the same cleared bars.",
        "ebm": {"effect": "acrylic", "clearAddress": True, "clearBarBg": True, "clearWinUIBg": True, "showLine": False,
                "light": (255, 255, 255, 200), "dark": (0, 0, 0, 60)},
        "windhawk": [],
    },
    {
        "id": "clear-blur",
        "label": "Clear blur",
        "summary": "ExplorerBlurMica clear blur with cleared bars.",
        "ebm": {"effect": "clear-blur", "clearAddress": True, "clearBarBg": True, "clearWinUIBg": True, "showLine": False,
                "light": (255, 255, 255, 1), "dark": (0, 0, 0, 1)},
        "windhawk": [],
    },
    {
        "id": "mica-framed",
        "label": "Mica with solid bars",
        "summary": "ExplorerBlurMica mica while the address bar and WinUI bar keep their own fill. A split line is shown.",
        "ebm": {"effect": "mica", "clearAddress": False, "clearBarBg": False, "clearWinUIBg": False, "showLine": True,
                "light": (220, 220, 220, 160), "dark": (0, 0, 0, 120)},
        "windhawk": [],
    },
    {
        "id": "translucent-explorer",
        "label": "Translucent Explorer theme",
        "summary": "Acrylic ExplorerBlurMica plus the Windhawk File Explorer Styler theme Translucent Explorer11 when that mod is installed.",
        "ebm": {"effect": "acrylic", "clearAddress": True, "clearBarBg": True, "clearWinUIBg": True, "showLine": False,
                "light": (255, 255, 255, 180), "dark": (0, 0, 0, 80)},
        "windhawk": [{
            "mod": "windows-11-file-explorer-styler",
            "enable": True,
            "settings": {"theme": "Translucent Explorer11", "backgroundTranslucentEffect": "acrylicblur"},
        }],
    },
    {
        "id": "quiet-borders",
        "label": "Mica and invisible borders",
        "summary": "ExplorerBlurMica mica, and the Windhawk invisible-borders mod when it is installed.",
        "ebm": {"effect": "mica", "clearAddress": True, "clearBarBg": True, "clearWinUIBg": True, "showLine": False,
                "light": (220, 220, 220, 160), "dark": (0, 0, 0, 120)},
        "windhawk": [{"mod": "invisible-borders", "enable": True, "settings": {"SpecialWindows": 0}}],
    },
    {
        "id": "desktop-acrylic",
        "label": "Acrylic Explorer and Windhawk acrylic windows",
        "summary": "Acrylic ExplorerBlurMica. Windhawk Translucent Windows uses the acrylic backdrop when that mod is installed. Its theme renderer is left unchanged.",
        "ebm": {"effect": "acrylic", "clearAddress": True, "clearBarBg": True, "clearWinUIBg": True, "showLine": False,
                "light": (255, 255, 255, 200), "dark": (0, 0, 0, 60)},
        "windhawk": [{"mod": "translucent-windows", "enable": True, "settings": {"BackgroundEffects.type": "acrylicsystem"}}],
    },
)
MOD_REACH = {
    "invisible-borders": "all-windows",
    "translucent-windows": "all-windows",
    "windows-11-file-explorer-styler": "explorer",
}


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


def default_roots() -> list[Path]:
    roots = []
    for key in ("ProgramFiles", "ProgramFiles(x86)"):
        value = os.environ.get(key)
        if value:
            roots.append(Path(value))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        base = Path(local)
        for name in ("ExplorerBlurMica", "Programs", "windows-theme-creator"):
            candidate = base / name
            if candidate.is_dir():
                roots.append(candidate)
    return roots


def scan_roots(roots: list[Path], names: set[str], max_depth: int) -> list[Path]:
    found = []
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
                if filename in names:
                    found.append(current / filename)
    return found


def classify_display_name(name: str) -> str | None:
    folded = name.casefold()
    if "explorerblurmica" in folded:
        return "explorer-blur-mica"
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


def _config_effect(folder: Path) -> str | None:
    config = folder / "config.ini"
    if not config.is_file():
        return None
    import configparser
    parser = configparser.ConfigParser()
    try:
        parser.read(config, encoding="utf-8-sig")
        number = parser.getint("config", "effect")
    except (OSError, ValueError, configparser.Error):
        return None
    return style.EFFECT_BY_NUMBER.get(number, str(number))


def _unique(paths: list[Path]) -> list[Path]:
    seen = []
    for path in paths:
        try:
            resolved = path.resolve()
        except OSError:
            continue
        if resolved.is_file() and resolved not in seen:
            seen.append(resolved)
    return seen


def detect(reg, roots: list[Path] | None = None, path_dirs: list[Path] | None = None) -> dict:
    search_roots = list(default_roots() if roots is None else roots)
    directories = list(path_dirs or [])
    registered = None
    raw_dll = reg.read_value("HKLM", style.EBM_SERVER_KEY, "")
    if raw_dll:
        candidate = _existing_file(str(raw_dll), EBM_DLL)
        if candidate:
            registered = candidate
    ebm_paths = [registered] if registered else []
    windhawk_paths = []
    for hit in uninstall_hits(reg):
        location = str(hit["location"] or hit["icon"] or "")
        if hit["kind"] == "explorer-blur-mica":
            found = _existing_file(location, EBM_DLL)
            if found:
                ebm_paths.append(found)
        else:
            found = _existing_file(location, WINDHAWK_EXE)
            if found:
                windhawk_paths.append(found)
    ebm_paths.extend(scan_roots(search_roots, {EBM_DLL}, 2))
    windhawk_paths.extend(scan_roots(search_roots, {WINDHAWK_EXE}, 2))
    ebm_paths.extend(scan_roots(directories, {EBM_DLL}, 0))
    windhawk_paths.extend(scan_roots(directories, {WINDHAWK_EXE}, 0))
    ebm_files = []
    for path in _unique([item for item in ebm_paths if item]):
        ebm_files.append({
            "path": str(path),
            "registered": registered is not None and path == registered,
            "effect": _config_effect(path.parent),
        })
    windhawk_files = [str(path) for path in _unique(windhawk_paths)]
    mods = style.windhawk_status(reg)["mods"]
    windhawk_key = reg.exists("HKLM", r"SOFTWARE\Windhawk")
    return {
        "explorerBlurMica": {
            "found": bool(ebm_files) or style.ebm_registered(reg),
            "registered": style.ebm_registered(reg),
            "files": ebm_files,
        },
        "windhawk": {
            "found": bool(windhawk_files) or windhawk_key or bool(mods),
            "files": windhawk_files,
            "mods": mods,
        },
    }


def preset_by_id(preset_id: str) -> dict:
    for preset in PRESETS:
        if preset["id"] == preset_id:
            return preset
    known = ", ".join(preset["id"] for preset in PRESETS)
    raise ValueError(f"unknown preset {preset_id!r}. Known presets: {known}")


def describe_presets(found: dict | None = None) -> list[dict]:
    installed = {mod["id"] for mod in (found or {}).get("windhawk", {}).get("mods", [])}
    described = []
    for preset in PRESETS:
        skipped = [item["mod"] for item in preset["windhawk"] if item["mod"] not in installed]
        described.append({
            "id": preset["id"],
            "label": preset["label"],
            "summary": preset["summary"],
            "effect": preset["ebm"]["effect"],
            "windhawkMods": [item["mod"] for item in preset["windhawk"]],
            "skippedMods": skipped,
            "available": bool(found and found["explorerBlurMica"]["files"]),
        })
    return described


def _option(option_id: str, label: str, detail: str) -> dict:
    return {"id": option_id, "label": label, "detail": detail}


def recommend_preset(theme: str | None) -> str:
    if not theme:
        return "mica-clear"
    profile = json.loads(Path(theme).read_text(encoding="utf-8"))
    style_info = profile.get("style") if isinstance(profile.get("style"), dict) else {}
    components = profile.get("components") if isinstance(profile.get("components"), dict) else {}
    text = " ".join(str(part) for part in (
        profile.get("concept") or "",
        style_info.get("material") or "",
        components.get("windows") or "",
    )).casefold()
    if "acrylic" in text or re.search(r"(?<!stained )\bglass\b", text):
        return "acrylic-glass"
    if "blur" in text:
        return "clear-blur"
    if "border" in text:
        return "quiet-borders"
    return "mica-clear"


def configuration_matches(current: dict | None, preset: dict) -> bool:
    if not current or current.get("effect") != preset["ebm"]["effect"]:
        return False
    for flag in ("clearAddress", "clearBarBg", "clearWinUIBg", "showLine"):
        expected = "true" if preset["ebm"][flag] else "false"
        if current.get(flag) != expected:
            return False
    return True


def proposal(found: dict, theme: str | None = None) -> dict:
    ebm = found["explorerBlurMica"]
    windhawk = found["windhawk"]
    questions = []
    need_copy = not ebm["files"]
    need_register = bool(ebm["files"]) and not ebm["registered"]
    need_windhawk = not windhawk["found"]
    if need_copy or need_register or need_windhawk:
        options = []
        if need_register:
            options.append(_option(
                "register-existing",
                "Register the ExplorerBlurMica copy already on disk",
                "Runs regsvr32 on the detected DLL. Windows asks for approval.",
            ))
        if need_copy:
            options.append(_option(
                "install-explorer-blur-mica",
                "Download and install ExplorerBlurMica",
                "Official Maplespe/ExplorerBlurMica release. The sha256 published by GitHub is verified before registration.",
            ))
        if need_windhawk:
            options.append(_option(
                "install-windhawk",
                "Download and install Windhawk",
                "Official ramensoftware/windhawk setup. The sha256 is verified, then the setup window opens.",
            ))
        if need_copy and need_windhawk:
            options.insert(0, _option(
                "install-both",
                "Download and install both",
                "Installs the two official releases, ExplorerBlurMica first.",
            ))
        options.append(_option(
            "already-installed",
            "Look in another folder",
            "Ask for that folder and run propose again with --root.",
        ))
        options.append(_option("skip", "Continue without installing", "Use the built-in compositor commands, or stop."))
        if need_copy and need_windhawk:
            title = "ExplorerBlurMica and Windhawk were not found. What should be done?"
        elif need_copy:
            title = "ExplorerBlurMica was not found. What should be done?"
        elif need_windhawk and need_register:
            title = "Windhawk was not found, and ExplorerBlurMica is not registered. What should be done?"
        elif need_windhawk:
            title = "Windhawk was not found. What should be done?"
        else:
            title = "ExplorerBlurMica is on disk and is not registered. What should be done?"
        questions.append({"id": "install", "ask": True, "title": title, "options": options})
    if len(ebm["files"]) > 1:
        questions.append({
            "id": "copy",
            "ask": True,
            "title": "Which ExplorerBlurMica installation should receive the preset?",
            "options": [{
                "id": item["path"],
                "label": Path(item["path"]).parent.name,
                "detail": item["path"],
                "available": True,
            } for item in ebm["files"]],
        })
    preset_options = []
    for item in describe_presets(found):
        detail = item["summary"]
        if item["skippedMods"]:
            detail += " Missing Windhawk mods will be left unchanged: " + ", ".join(item["skippedMods"]) + "."
        preset_options.append({
            **_option(item["id"], item["label"], detail),
            "available": item["available"],
            "recommended": item["id"] == recommend_preset(theme),
        })
    preset_options.sort(key=lambda item: not item["recommended"])
    questions.append({
        "id": "preset",
        "ask": bool(ebm["files"]),
        "title": "Which Explorer preset should be applied?",
        "options": preset_options,
    })
    return {"ok": True, "action": "propose", "found": found, "questions": questions}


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


def _zip_members(archive: Path) -> dict[str, object]:
    chosen = {}
    with zipfile.ZipFile(archive) as package:
        for info in package.infolist():
            name = info.filename.replace("\\", "/")
            if name.endswith("/"):
                continue
            parts = Path(name).parts
            if not parts or ".." in parts or name.startswith("/") or ":" in parts[0]:
                raise ValueError(f"archive path is not allowed: {name}")
            base = parts[-1]
            if base in SKIP_ARCHIVE:
                continue
            suffix = Path(base).suffix.casefold()
            if base not in EXTRACT and suffix in FORBIDDEN_SUFFIX:
                raise ValueError(f"archive contains an unexpected program: {name}")
            if base not in EXTRACT:
                continue
            if base in chosen:
                raise ValueError(f"archive contains more than one {base}")
            chosen[base] = info
        if EBM_DLL not in chosen:
            raise ValueError("archive has no ExplorerBlurMica.dll")
        extracted = {}
        for base, info in chosen.items():
            extracted[base] = package.read(info)
    return extracted


def assert_pe_dll(data: bytes) -> None:
    if len(data) < 128 or data[:2] != b"MZ":
        raise ValueError("ExplorerBlurMica.dll is not a Windows executable")
    pe = int.from_bytes(data[0x3C:0x40], "little")
    if pe < 0 or pe + 24 > len(data) or data[pe:pe + 4] != b"PE\0\0":
        raise ValueError("ExplorerBlurMica.dll has no PE header")
    machine = int.from_bytes(data[pe + 4:pe + 6], "little")
    characteristics = int.from_bytes(data[pe + 22:pe + 24], "little")
    if machine != 0x8664 or not characteristics & 0x2000:
        raise ValueError("ExplorerBlurMica.dll is not a 64-bit DLL")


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


def extract_explorer(archive: Path, dest: Path) -> Path:
    members = _zip_members(archive)
    assert_pe_dll(members[EBM_DLL])
    if dest.exists() and any(dest.iterdir()):
        raise ValueError(f"{dest} is not empty. Choose another --dest or remove it first.")
    dest.mkdir(parents=True, exist_ok=True)
    for name, data in members.items():
        (dest / name).write_bytes(data)
    return dest / EBM_DLL


def is_admin() -> bool:
    try:
        return bool(__import__("ctypes").windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def register_dll(path: Path) -> int:
    if is_admin():
        completed = subprocess.run(["regsvr32", "/s", str(path)], check=False)
        return int(completed.returncode)
    env = os.environ.copy()
    env["EBM_DLL"] = str(path)
    completed = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "$process = Start-Process -FilePath regsvr32.exe -ArgumentList @('/s', $env:EBM_DLL) -Verb RunAs -Wait -PassThru; exit $process.ExitCode"],
        check=False,
        env=env,
    )
    return int(completed.returncode)


def launch_installer(path: Path) -> int:
    completed = subprocess.run([str(path)], check=False)
    return int(completed.returncode)


def install_explorer(archive: Path, dest: Path, register) -> dict:
    sidecar = _load_sidecar(archive, "explorer-blur-mica")
    dll = extract_explorer(archive, dest)
    code = register(dll)
    if code != 0:
        raise ValueError(f"regsvr32 returned {code}. The files are in {dest}. Windows approval is required to register the DLL.")
    return {"ok": True, "action": "install", "product": "explorer-blur-mica", "dll": str(dll), "tag": sidecar.get("tag"), "digest": sidecar.get("digest")}


def install_windhawk(installer: Path, launch) -> dict:
    sidecar = _load_sidecar(installer, "windhawk")
    code = launch(installer)
    if code != 0:
        raise ValueError(f"the Windhawk setup returned {code}")
    return {"ok": True, "action": "install", "product": "windhawk", "installer": str(installer), "tag": sidecar.get("tag"), "digest": sidecar.get("digest")}


def _remember(state: dict, bucket: str, identity: dict, payload: dict) -> None:
    hosts = state.setdefault("hosts", {})
    items = hosts.setdefault(bucket, [])
    for item in items:
        if all(item.get(key) == value for key, value in identity.items()):
            return
    items.append({**identity, **payload})


def choose_copy(found: dict, dll: str | None) -> dict:
    files = found["explorerBlurMica"]["files"]
    if dll:
        chosen = next((item for item in files if Path(item["path"]) == Path(dll).resolve()), None)
        if chosen is None:
            raise ValueError("the requested DLL was not found by detect")
        return chosen
    if len(files) == 1:
        return files[0]
    if not files:
        raise ValueError("ExplorerBlurMica was not found. Install it or pass --root before applying a preset.")
    raise ValueError("several ExplorerBlurMica copies were found. Pass --dll to choose one.")


def colors_for(preset: dict, theme: str | None, mode: str) -> tuple[tuple, tuple, str]:
    light, dark = preset["ebm"]["light"], preset["ebm"]["dark"]
    if not theme:
        return light, dark, "dark" if mode == "preferred" else mode
    profile = json.loads(Path(theme).read_text(encoding="utf-8"))
    chosen, _variant = style.variant_of(profile, mode)

    def paint(color, variant_name):
        rgb = style.parse_rgb(profile["variants"][variant_name]["canvas"])
        return ((rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255, color[3])

    return paint(light, "light"), paint(dark, "dark"), chosen


def read_config_fields(path: Path) -> dict | None:
    if not path.is_file():
        return None
    import configparser
    parser = configparser.ConfigParser()
    parser.read(path, encoding="utf-8-sig")
    fields = {}
    if parser.has_option("config", "effect"):
        number = parser.getint("config", "effect")
        fields["effect"] = style.EFFECT_BY_NUMBER.get(number, str(number))
    for flag in ("clearAddress", "clearBarBg", "clearWinUIBg", "showLine"):
        if parser.has_option("config", flag):
            fields[flag] = parser.get("config", flag).strip().casefold()
    for section in ("light", "dark"):
        if parser.has_section(section):
            fields[section] = tuple(parser.getint(section, channel) for channel in "rgba")
    return fields


def _look(preset: dict) -> dict:
    def surface(flag: str) -> str:
        return "clear" if preset["ebm"][flag] else "solid"

    return {
        "effect": preset["ebm"]["effect"],
        "addressBar": surface("clearAddress"),
        "commandBar": surface("clearWinUIBg"),
        "scrollbar": surface("clearBarBg"),
        "splitLine": bool(preset["ebm"]["showLine"]),
    }


def plan_preset(found: dict, preset_id: str, dll: str | None = None, theme: str | None = None, mode: str = "preferred") -> dict:
    preset = preset_by_id(preset_id)
    chosen = choose_copy(found, dll)
    light, dark, chosen_mode = colors_for(preset, theme, mode)
    text = style.draft_ini(
        preset["ebm"]["effect"], light, dark,
        preset["ebm"]["clearAddress"], preset["ebm"]["clearBarBg"],
        preset["ebm"]["clearWinUIBg"], preset["ebm"]["showLine"],
    )
    config = Path(chosen["path"]).parent / "config.ini"
    current = read_config_fields(config)
    target = {
        "effect": preset["ebm"]["effect"],
        "clearAddress": "true" if preset["ebm"]["clearAddress"] else "false",
        "clearBarBg": "true" if preset["ebm"]["clearBarBg"] else "false",
        "clearWinUIBg": "true" if preset["ebm"]["clearWinUIBg"] else "false",
        "showLine": "true" if preset["ebm"]["showLine"] else "false",
        "light": light,
        "dark": dark,
    }
    changes = []
    for field, value in target.items():
        previous = None if current is None else current.get(field)
        if previous != value:
            changes.append({"field": field, "from": previous, "to": value})
    installed = {mod["id"] for mod in found["windhawk"]["mods"]}
    tweaks = []
    reach = "explorer"
    for tweak in preset["windhawk"]:
        scope = MOD_REACH.get(tweak["mod"], "explorer")
        present = tweak["mod"] in installed
        if present and scope == "all-windows":
            reach = "all-windows"
        tweaks.append({
            "mod": tweak["mod"],
            "status": "change" if present else "skip",
            "enable": tweak["enable"],
            "settings": tweak["settings"],
            "reach": scope,
        })
    notes = ["Reopen Explorer windows after the preset is written."]
    if not chosen["registered"]:
        notes.append("This copy is not registered, so Explorer will not load the file until regsvr32 succeeds.")
    if reach == "all-windows":
        notes.append("A selected Windhawk mod changes windows outside Explorer.")
    skipped = [item["mod"] for item in tweaks if item["status"] == "skip"]
    if skipped:
        notes.append("Install these mods from the Windhawk catalog before their settings can change: " + ", ".join(skipped) + ".")
    return {
        "ok": True,
        "action": "plan-preset",
        "applied": False,
        "preset": preset_id,
        "mode": chosen_mode,
        "config": str(config),
        "registered": chosen["registered"],
        "changes": changes,
        "ini": text,
        "windhawk": tweaks,
        "reach": reach,
        "look": _look(preset),
        "notes": notes,
    }


def apply_preset(found: dict, preset_id: str, reg, state_path: Path, dll: str | None, theme: str | None = None, mode: str = "preferred") -> tuple[int, dict]:
    planned = plan_preset(found, preset_id, dll, theme, mode)
    config = Path(planned["config"])
    previous = config.read_text(encoding="utf-8-sig") if config.is_file() else None
    try:
        _write_config(config, planned["ini"])
    except PermissionError:
        return 2, {
            **planned,
            "ok": False,
            "action": "apply-preset",
            "applied": False,
            "appliedMods": [],
            "skippedMods": [],
            "errors": ["config"],
            "reason": "The configuration directory is protected. Approve the Windows prompt, or run this command in an elevated terminal.",
        }
    import configparser
    confirmed = None
    try:
        written = read_config_fields(config)
        if written is not None:
            confirmed = written.get("effect")
    except (OSError, ValueError, configparser.Error):
        confirmed = None
    if confirmed != planned["look"]["effect"]:
        if previous is None:
            if config.is_file():
                config.unlink()
        else:
            config.write_text(previous, encoding="utf-8")
        return 2, {
            **planned,
            "ok": False,
            "action": "apply-preset",
            "applied": False,
            "appliedMods": [],
            "skippedMods": [],
            "errors": ["config"],
            "confirmedEffect": confirmed,
            "reason": "The effect on disk does not match the planned effect.",
        }
    state = style.load_state(state_path)
    _remember(state, "configs", {"path": str(config)}, {"existed": previous is not None, "text": previous or ""})
    applied = []
    skipped = []
    errors = []
    for tweak in planned["windhawk"]:
        if tweak["status"] == "skip":
            skipped.append(tweak["mod"])
            continue
        base = style.WINDHAWK_MODS_KEY + "\\" + tweak["mod"]
        try:
            current = reg.read_value("HKLM", base, "Disabled")
            reg.write_dword("HKLM", base, "Disabled", 0 if tweak["enable"] else 1)
            _remember(state, "windhawk", {"hive": "HKLM", "path": base, "name": "Disabled"},
                      {"existed": current is not None, "kind": "dword", "value": current})
            settings = base + "\\Settings"
            for name, value in tweak["settings"].items():
                old = reg.read_value("HKLM", settings, name)
                if isinstance(value, int):
                    reg.write_dword("HKLM", settings, name, value)
                    kind = "dword"
                else:
                    reg.write_string("HKLM", settings, name, value)
                    kind = "sz"
                _remember(state, "windhawk", {"hive": "HKLM", "path": settings, "name": name},
                          {"existed": old is not None, "kind": kind, "value": old})
            applied.append(tweak["mod"])
        except PermissionError:
            errors.append(tweak["mod"])
    style.write_state(state_path, state)
    notes = list(planned["notes"])
    if applied:
        notes.append("Restart Windhawk to reload the changed mods.")
    if errors:
        notes.append("Windhawk settings need an elevated terminal. The ExplorerBlurMica file was still written.")
    return (2 if errors else 0), {
        **planned,
        "ok": not errors,
        "action": "apply-preset",
        "applied": not errors,
        "appliedMods": applied,
        "skippedMods": skipped,
        "errors": errors,
        "confirmedEffect": confirmed,
        "notes": notes,
        "state": str(state_path),
    }


def restore_hosts(reg, saved: dict) -> dict:
    restored = {"configs": [], "values": []}
    for item in saved.get("configs") or []:
        path = Path(item["path"])
        if item.get("existed"):
            path.write_text(item.get("text") or "", encoding="utf-8")
        elif path.is_file():
            path.unlink()
        restored["configs"].append(str(path))
    for item in saved.get("windhawk") or []:
        if item.get("existed"):
            if item.get("kind") == "dword":
                reg.write_dword(item["hive"], item["path"], item["name"], int(item["value"]))
            else:
                reg.write_string(item["hive"], item["path"], item["name"], "" if item.get("value") is None else str(item["value"]))
        elif reg.exists(item["hive"], item["path"]):
            try:
                reg.delete_value(item["hive"], item["path"], item["name"])
            except (FileNotFoundError, OSError):
                pass
        restored["values"].append(item["name"])
    return restored


def _preview_card(card_id, label, summary, effect, light, dark, clear_address, clear_command, show_line, marks, current, recommended) -> str:
    classes = "card"
    if current:
        classes += " current"
    if recommended:
        classes += " recommended"
    glass = " glass" if effect in ("acrylic", "blur", "clear-blur") else ""
    address = "clear" if clear_address else "solid"
    command = "clear" if clear_command else "solid"
    split = "<i></i>" if show_line else ""
    light_css = _pane_style(effect, light)
    dark_css = _pane_style(effect, dark)
    return (
        f'<article class="{classes}" id="{escape(card_id)}">'
        f'<h2>{escape(label)}</h2>'
        f'<p>{escape(summary)}</p>'
        f'<div class="scene"><div class="window">'
        f'<b>Explorer</b>'
        f'<div class="command {command}">'
        f'<span>New</span><span>Cut</span><span>Copy</span><span>Paste</span><span>View</span>'
        f'</div>'
        f'<div class="address {address}">'
        f'<span class="back"></span><span>This PC</span><span>Documents</span>'
        f'</div>'
        f'<div class="pane"><nav>'
        f'<span>Home</span><span>Desktop</span><span class="on">Documents</span>'
        f'<span>Downloads</span><span>Pictures</span>'
        f'</nav><em class="view{glass}" style="--light:{light_css};--dark:{dark_css}">{split}'
        f'<ul><li></li><li></li><li></li><li></li></ul>'
        f'</em></div>'
        f'</div></div><p class="meta">{escape(" ".join(marks))}</p></article>'
    )


def gallery_html(found: dict, theme: str | None = None, mode: str = "preferred", dll: str | None = None) -> str:
    files = found["explorerBlurMica"]["files"]
    current_copy = None
    current_fields = None
    if dll or len(files) == 1:
        current_copy = choose_copy(found, dll)
        current_fields = read_config_fields(Path(current_copy["path"]).parent / "config.ini")
    installed = {mod["id"] for mod in found["windhawk"]["mods"]}
    recommended = recommend_preset(theme)
    cards = []
    if current_fields and current_fields.get("effect"):
        cards.append(_preview_card(
            "installed",
            "Installed",
            "The configuration currently next to ExplorerBlurMica.",
            current_fields.get("effect"),
            current_fields.get("light") or (255, 255, 255, 200),
            current_fields.get("dark") or (0, 0, 0, 60),
            current_fields.get("clearAddress") == "true",
            current_fields.get("clearWinUIBg") == "true",
            current_fields.get("showLine") == "true",
            ["Current"],
            current=True,
            recommended=False,
        ))
    for preset in PRESETS:
        light, dark, _chosen = colors_for(preset, theme, mode)
        effect = preset["ebm"]["effect"]
        flags_match = configuration_matches(current_fields, preset)
        missing = [item["mod"] for item in preset["windhawk"] if item["mod"] not in installed]
        wide = any(MOD_REACH.get(item["mod"]) == "all-windows" and item["mod"] in installed for item in preset["windhawk"])
        marks = []
        if flags_match:
            marks.append("Matches the installed configuration")
        else:
            summary = _change_summary(current_fields, preset)
            if summary:
                marks.insert(0, summary)
        if wide:
            marks.append("Also changes other windows")
        if missing:
            marks.append("Needs Windhawk catalog: " + ", ".join(missing))
        if not marks:
            marks.append("Explorer only")
        cards.append(_preview_card(
            preset["id"], preset["label"], preset["summary"], effect, light, dark,
            preset["ebm"]["clearAddress"], preset["ebm"]["clearWinUIBg"], preset["ebm"]["showLine"], marks,
            current=False, recommended=preset["id"] == recommended,
        ))
    source = "No ExplorerBlurMica copy was found, so these cards are proposals."
    if current_copy:
        source = "Compared with " + current_copy["path"]
    elif len(files) > 1:
        source = "Several ExplorerBlurMica copies were found. Choose one before applying."
    checked = "" if mode == "light" else " checked"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Explorer presets</title>
<style>
body {{ margin: 0; font: 15px/1.4 sans-serif; background: #101114; color: #f4f1ea; }}
main {{ padding: 24px; }}
.toolbar {{ display: flex; justify-content: space-between; gap: 16px; align-items: center; }}
.key {{ margin: 0; color: #d7b07a; font-size: 13px; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px; margin-top: 16px; }}
.card {{ background: #1c1d22; border-radius: 12px; padding: 16px; }}
.card.current {{ outline: 2px solid #8fd0c6; }}
.card.recommended h2::after {{ content: " Recommended"; color: #d7b07a; font-size: 12px; }}
.card.picked {{ outline: 2px solid #d7b07a; }}
.card p {{ color: #c8c2b8; }}
.scene {{ height: 268px; border-radius: 10px; padding: 14px;
  background: repeating-linear-gradient(115deg, #f2c14e 0 12px, #1f6f8b 12px 24px); }}
.window {{ height: 100%; border-radius: 8px; overflow: hidden; display: grid;
  grid-template-rows: 22px 34px 30px 1fr; box-shadow: 0 10px 28px rgba(0,0,0,.4); color: #1a1208; }}
.window b {{ display: flex; align-items: center; gap: 8px; padding: 0 8px; font-size: 11px;
  background: #2a2d34; color: #f4f1ea; }}
.window b::before {{ content: ""; width: 28px; height: 8px; flex: 0 0 auto;
  background:
    radial-gradient(circle, #e06a5c 3px, transparent 3.5px) 0 0 / 10px 8px no-repeat,
    radial-gradient(circle, #e0b15c 3px, transparent 3.5px) 10px 0 / 10px 8px no-repeat,
    radial-gradient(circle, #7ea184 3px, transparent 3.5px) 20px 0 / 10px 8px no-repeat; }}
.command, .address {{ display: flex; align-items: center; gap: 6px; margin: 3px 6px; padding: 0 8px;
  border-radius: 6px; min-width: 0; overflow: hidden; }}
.command span, .address span {{ font-size: 11px; line-height: 1; white-space: nowrap; }}
.command span {{ padding: 3px 6px; border-radius: 4px; box-shadow: inset 0 0 0 1px currentColor; }}
.address .back {{ width: 12px; height: 12px; flex: 0 0 auto; border-radius: 3px;
  box-shadow: inset 0 0 0 1.5px currentColor; }}
.address span:not(.back) + span::before {{ content: ">"; margin-right: 6px; opacity: .7; }}
.window .solid {{ box-shadow: inset 0 0 0 1px rgba(255,255,255,.45); }}
body:not(.dark) .window .solid {{ background: #f7f4ee; color: #1c1d22; }}
body.dark .window .solid {{ background: #2c2e33; color: #f4f1ea; }}
.window .clear {{ background: transparent; color: #1a1208;
  box-shadow: inset 0 0 0 1.5px rgba(255,255,255,.92); }}
body.dark .window .clear {{ color: #fff8ea; }}
.command::after, .address::after {{ margin-left: auto; flex: 0 0 auto; font-size: 10px;
  letter-spacing: .04em; text-transform: uppercase; }}
.command.clear::after, .address.clear::after {{ content: "Clear"; }}
.command.solid::after, .address.solid::after {{ content: "Filled"; }}
.pane {{ display: grid; grid-template-columns: 38% 1fr; min-height: 0; }}
.pane nav {{ display: flex; flex-direction: column; gap: 3px; padding: 8px 6px; background: #1a1e26; color: #f4f1ea; }}
.pane nav span {{ display: flex; align-items: center; padding: 2px 6px; border-radius: 4px; font-size: 11px; }}
.pane nav span::before {{ content: ""; width: 8px; height: 8px; margin-right: 6px; border-radius: 2px; background: #d7b07a; }}
.pane nav span:nth-child(1)::before {{ background: #8fd0c6; }}
.pane nav span:nth-child(2)::before {{ background: #7ea184; }}
.pane nav span:nth-child(4)::before {{ background: #7ea0c4; }}
.pane nav span:nth-child(5)::before {{ background: #d08a7a; }}
.pane nav .on {{ background: rgba(255,255,255,.16); }}
.pane em {{ display: block; height: 100%; position: relative; min-width: 0; }}
.pane em.glass {{ backdrop-filter: blur(14px); }}
.pane i {{ position: absolute; top: 8px; bottom: 8px; left: 34%; width: 1px; background: rgba(255,255,255,.7); }}
.pane ul {{ list-style: none; margin: 10px 8px; padding: 0; }}
.pane li {{ height: 8px; margin: 0 0 7px; border-radius: 3px; background: rgba(255,255,255,.62);
  box-shadow: inset 0 0 0 1px rgba(0,0,0,.28); }}
.pane li:nth-child(odd) {{ width: 82%; }}
.pane li:nth-child(even) {{ width: 58%; }}
body:not(.dark) .pane em {{ background: var(--light); }}
body.dark .pane em {{ background: var(--dark); }}
.meta {{ font-size: 13px; }}
</style>
</head>
<body class="dark">
<main>
<div class="toolbar"><h1>Explorer presets</h1><label><input id="mode" type="checkbox"{checked}> Dark</label></div>
<p>{escape(source)}</p>
<p class="key">Stripes show through a clear bar. A filled bar covers the stripes.</p>
<p id="picked">Click a preset card to select it.</p>
<div class="grid">{"".join(cards)}</div>
</main>
<script>
document.getElementById("mode").addEventListener("change", function (event) {{
  document.body.classList.toggle("dark", event.target.checked);
}});
document.body.classList.toggle("dark", document.getElementById("mode").checked);
document.querySelectorAll("article.card").forEach(function (card) {{
  if (card.id === "installed") return;
  card.tabIndex = 0;
  card.addEventListener("click", function () {{
    document.querySelectorAll(".picked").forEach(function (node) {{ node.classList.remove("picked"); }});
    card.classList.add("picked");
    document.getElementById("picked").textContent = "Selected: " + card.id;
  }});
}});
</script>
</body>
</html>
"""


def _pane_style(effect: str, color: tuple) -> str:
    red, green, blue, alpha = color
    opacity = max(0.04, alpha / 255)
    if effect in ("acrylic", "blur", "clear-blur"):
        return f"rgba({red},{green},{blue},{opacity:.3f})"
    return f"linear-gradient(180deg, rgba({red},{green},{blue},{opacity:.3f}), rgba(18,18,22,.62))"


def _change_summary(current: dict | None, preset: dict) -> str | None:
    if not current:
        return None
    changes = []
    if current.get("effect") != preset["ebm"]["effect"]:
        changes.append(f"{current.get('effect') or 'unset'} to {preset['ebm']['effect']}")
    labels = {
        "clearAddress": ("clears the address bar", "keeps the address bar"),
        "clearBarBg": ("clears the scrollbar", "keeps the scrollbar"),
        "clearWinUIBg": ("clears the command bar", "keeps the command bar"),
        "showLine": ("shows the split line", "hides the split line"),
    }
    for flag, (enabled, disabled) in labels.items():
        expected = "true" if preset["ebm"][flag] else "false"
        actual = current.get(flag)
        if actual and actual != expected:
            changes.append(enabled if expected == "true" else disabled)
    if not changes:
        return None
    return "Changes: " + "; ".join(changes)


def _write_config(path: Path, text: str) -> None:
    try:
        path.write_text(text, encoding="utf-8")
    except PermissionError:
        _copy_config_elevated(path, text)


def _copy_config_elevated(path: Path, text: str) -> None:
    import tempfile
    handle = tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False, suffix=".ini")
    temporary = Path(handle.name)
    try:
        handle.write(text)
        handle.close()
        source = str(temporary).replace("'", "''")
        destination = str(path).replace("'", "''")
        command = (
            "$process = Start-Process -FilePath powershell.exe -Verb RunAs -Wait -PassThru "
            "-ArgumentList @('-NoProfile','-Command',"
            f"'Copy-Item -LiteralPath ''{source}'' -Destination ''{destination}'' -Force'); "
            "if (-not $process) { exit 1 }; exit $process.ExitCode"
        )
        completed = subprocess.run(["powershell", "-NoProfile", "-Command", command], check=False)
        if completed.returncode != 0:
            raise PermissionError("Windows approval was declined or the protected file could not be replaced.")
    finally:
        try:
            temporary.unlink()
        except OSError:
            pass


def _require_yes(agreed: bool) -> None:
    if not agreed:
        raise ValueError("this command waits for an explicit user choice. Pass --yes only after that choice.")


def dispatch_command(args, reg=None) -> tuple[int, dict]:
    if args.command == "presets" and not getattr(args, "preview", None):
        return 0, {"ok": True, "action": "presets", "presets": describe_presets()}
    if args.command == "presets":
        if reg is None:
            reg = style.live_registry()
        extra = [Path(item) for item in (args.root or [])]
        if args.dll:
            extra.append(Path(args.dll).parent)
        found = detect(reg, roots=default_roots() + extra, path_dirs=_path_dirs())
        page = gallery_html(found, args.theme, args.mode, args.dll)
        destination = Path(args.preview)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(page, encoding="utf-8")
        return 0, {"ok": True, "action": "presets", "preview": str(destination), "presets": describe_presets(found)}
    if args.command == "download":
        return 0, download(args.product, Path(args.output))
    if reg is None:
        reg = style.live_registry()
    roots = [Path(item) for item in (args.root or [])] if args.command in {"detect", "propose"} else None
    if args.command == "detect":
        found = detect(reg, roots=default_roots() + roots, path_dirs=_path_dirs())
        return 0, {"ok": True, "action": "detect", **found}
    if args.command == "propose":
        found = detect(reg, roots=default_roots() + roots, path_dirs=_path_dirs())
        document = proposal(found, getattr(args, "theme", None))
        if getattr(args, "preview", None):
            destination = Path(args.preview)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(gallery_html(found, args.theme, args.mode, args.dll), encoding="utf-8")
            document["preview"] = str(destination)
        return 0, document
    if args.command == "install":
        _require_yes(args.yes)
        if args.dll:
            path = Path(args.dll)
            if path.name != EBM_DLL:
                raise ValueError("registration accepts only ExplorerBlurMica.dll")
            assert_pe_dll(path.read_bytes())
            code = register_dll(path)
            if code != 0:
                raise ValueError(f"regsvr32 returned {code}")
            return 0, {"ok": True, "action": "install", "product": "explorer-blur-mica", "dll": str(path.resolve()), "registeredExisting": True}
        products = ("explorer-blur-mica", "windhawk") if args.product == "both" else (args.product,)
        results = []
        for product in products:
            archive = Path(args.file) if args.file and len(products) == 1 else None
            if archive is None:
                saved = download(product, _cache_dir())
                archive = Path(saved["path"])
            if product == "explorer-blur-mica":
                dest = Path(args.dest) if args.dest else _default_dest()
                results.append(install_explorer(archive, dest, register_dll))
            else:
                results.append(install_windhawk(archive, launch_installer))
        return 0, {"ok": True, "action": "install", "results": results}
    if args.command in {"plan-preset", "apply-preset"}:
        if args.dll:
            found = detect(reg, roots=[Path(args.dll).parent], path_dirs=[])
        else:
            found = detect(reg, path_dirs=_path_dirs())
        if args.command == "plan-preset":
            return 0, plan_preset(found, args.preset, args.dll, args.theme, args.mode)
        _require_yes(args.yes)
        state = Path(args.state) if args.state else style.default_state_path()
        return apply_preset(found, args.preset, reg, state, args.dll, args.theme, args.mode)
    raise ValueError(f"unknown command {args.command}")


def _path_dirs() -> list[Path]:
    return [Path(item) for item in os.environ.get("PATH", "").split(os.pathsep) if item]


def _cache_dir() -> Path:
    return _app_root() / "downloads"


def _default_dest() -> Path:
    return _app_root() / "ExplorerBlurMica"


def _app_root() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    return Path(local) if local else Path.cwd() / "windows-theme-creator"
