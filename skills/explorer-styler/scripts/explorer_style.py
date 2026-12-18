#!/usr/bin/env python3
"""Plan and apply File Explorer materials from outside the process.

The commands call documented Desktop Window Manager attributes, and the
undocumented-but-exported accent policy, on window handles this process already
has. They do not load a library into explorer.exe, register a COM server, or
talk to Windhawk.
"""

from __future__ import annotations

import argparse
import configparser
import ctypes
import json
import sys
import time
from ctypes import WINFUNCTYPE, wintypes
from dataclasses import dataclass
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ATTR_HOST = 17
ATTR_DARK = 20
ATTR_CORNERS = 33
ATTR_BORDER = 34
ATTR_CAPTION = 35
ATTR_BACKDROP = 38
BACKDROP_AUTO = 0
BACKDROP_NONE = 1
BACKDROP_MICA = 2
BACKDROP_ACRYLIC = 3
BACKDROP_MICA_ALT = 4
ACCENT_DISABLED = 0
ACCENT_BLUR = 3
ACCENT_ACRYLIC = 4
ACCENT_POLICY = 19
COLOR_NONE = 0xFFFFFFFE
COLOR_DEFAULT = 0xFFFFFFFF
BUILD_BACKDROP = 22000
BUILD_DARK = 19041
EXPLORER_CLASSES = {"CabinetWClass", "ExploreWClass"}
SKIP_CLASSES = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "#32768",
    "#32769",
}
EBM_FOLDER_KEY = r"SOFTWARE\Classes\Drive\shellex\FolderExtensions\{887D3A6A-502E-4AF5-9CE6-D515E12AFE89}"
EBM_SERVER_KEY = r"SOFTWARE\Classes\CLSID\{887D3A6A-502E-4AF5-9CE6-D515E12AFE89}\InProcServer32"
WINDHAWK_MODS_KEY = r"SOFTWARE\Windhawk\Engine\Mods"
CLASSIC_PARENT = r"Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}"
CLASSIC_INPROC = CLASSIC_PARENT + r"\InprocServer32"
EBM_CONFLICT = (
    "ExplorerBlurMica is registered as a folder extension and repaints Explorer from inside explorer.exe."
)
MOD_CONFLICTS = {
    "translucent-windows": "Translucent Windows rewrites backdrop effects inside each process.",
    "windows-11-file-explorer-styler": "Windows 11 File Explorer Styler restyles Explorer from inside explorer.exe.",
    "invisible-borders": "Invisible Window Borders rewrites border color inside each process.",
}
INI_EFFECT = {"blur": 0, "acrylic": 1, "mica": 2, "clear-blur": 3, "mica-alt": 4}
EFFECT_BY_NUMBER = {number: name for name, number in INI_EFFECT.items()}
VIEW_SETTINGS = {
    "hidden": (
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
        "Hidden",
        {"show": 1, "hide": 2},
    ),
    "extensions": (
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
        "HideFileExt",
        {"show": 0, "hide": 1},
    ),
    "checkboxes": (
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
        "AutoCheckSelect",
        {"on": 1, "off": 0},
    ),
    "compact": (
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
        "UseCompactMode",
        {"on": 1, "off": 0},
    ),
    "separate-process": (
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
        "SeparateProcess",
        {"on": 1, "off": 0},
    ),
    "transparency": (
        r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        "EnableTransparency",
        {"on": 1, "off": 0},
    ),
}
PERSONALIZE = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_CHILD = 0x40000000
LIMIT_NOTE = (
    "The address bar, scrollbar and WinUI surfaces keep their own backgrounds. "
    "Painting those requires code inside explorer.exe."
)
LATER_NOTE = "A window opened later stays unchanged until this command runs again."


class Unsupported(ValueError):
    """The effect is not available on this Windows build."""


@dataclass(frozen=True)
class Window:
    hwnd: int
    class_name: str
    title: str
    style: int
    visible: bool
    pid: int


@dataclass(frozen=True)
class EffectSpec:
    kind: str
    min_build: int = 0
    backdrop: int | None = None
    accent: int | None = None
    legacy_accent: int | None = None


EFFECTS = {
    "none": EffectSpec("none"),
    "blur": EffectSpec("accent", accent=ACCENT_BLUR),
    "clear-blur": EffectSpec("accent", accent=ACCENT_BLUR),
    "acrylic": EffectSpec("system", backdrop=BACKDROP_ACRYLIC, legacy_accent=ACCENT_ACRYLIC),
    "mica": EffectSpec("system", min_build=BUILD_BACKDROP, backdrop=BACKDROP_MICA),
    "mica-alt": EffectSpec("system", min_build=BUILD_BACKDROP, backdrop=BACKDROP_MICA_ALT),
}


def emit(document: dict) -> None:
    print(json.dumps(document, indent=2, ensure_ascii=False))


def windows_build() -> int | None:
    if sys.platform != "win32":
        return None
    return sys.getwindowsversion().build


def default_state_path() -> Path:
    root = Path.home() / "AppData" / "Local"
    if not root.exists():
        root = Path.cwd()
    return root / "windows-theme-creator" / "explorer-style.json"


def parse_rgb(text: str) -> int:
    raw = text.strip()
    if raw.startswith("#"):
        raw = raw[1:]
    if len(raw) != 6 or any(ch not in "0123456789abcdefABCDEF" for ch in raw):
        raise ValueError(f"expected #RRGGBB, got {text!r}")
    return int(raw, 16)


def parse_argb(text: str, default_alpha: int) -> int:
    raw = text.strip()
    if raw.startswith("#"):
        raw = raw[1:]
    if len(raw) == 6:
        return (default_alpha << 24) | int(raw, 16)
    if len(raw) == 8 and all(ch in "0123456789abcdefABCDEF" for ch in raw):
        return int(raw, 16)
    raise ValueError(f"expected #RRGGBB or #AARRGGBB, got {text!r}")


def pack_colorref(text: str) -> int:
    rgb = parse_rgb(text)
    red, green, blue = (rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255
    return (blue << 16) | (green << 8) | red


def format_argb(value: int) -> str:
    return f"#{value & 0xFFFFFFFF:08X}"


def default_alpha(effect: str, mode: str) -> int:
    if effect == "clear-blur":
        return 1
    return 200 if mode == "light" else 60


def variant_of(profile: dict, mode: str) -> tuple[str, dict]:
    chosen = profile.get("preferred", "dark") if mode == "preferred" else mode
    if chosen not in ("light", "dark"):
        raise ValueError("mode must be light, dark or preferred")
    try:
        variant = profile["variants"][chosen]
        parse_rgb(variant["canvas"])
    except (KeyError, TypeError) as exc:
        raise ValueError("theme needs variants.light and variants.dark with a canvas color") from exc
    return chosen, variant


def load_theme(path: str | None, mode: str) -> tuple[str, dict | None]:
    if not path:
        if mode not in ("preferred", "light", "dark"):
            raise ValueError("mode must be light, dark or preferred")
        return ("dark" if mode == "preferred" else mode), None
    profile = json.loads(Path(path).read_text(encoding="utf-8"))
    return variant_of(profile, mode)


def resolve_tint(tint: str, effect: str, mode: str, variant: dict | None) -> int:
    alpha = default_alpha(effect, mode)
    if tint != "auto":
        return parse_argb(tint, alpha)
    rgb = parse_rgb(variant["canvas"]) if variant else (0xFFFFFF if mode == "light" else 0x000000)
    return (alpha << 24) | rgb


def parse_edge(value: str, variant: dict | None, field: str) -> int | None:
    if value == "keep":
        return None
    if value == "default":
        return COLOR_DEFAULT
    if value == "none":
        return COLOR_NONE
    if value == "theme":
        if variant is None:
            raise ValueError(f"--{field} theme needs --theme")
        source = "surface" if field == "caption" else "border"
        if source not in variant:
            raise ValueError(f"theme variant is missing {source}")
        return pack_colorref(variant[source])
    return pack_colorref(value)


def parse_dark(value: str, mode: str) -> int | None:
    if value == "keep":
        return None
    if value == "on":
        return 1
    if value == "off":
        return 0
    if value == "theme":
        return 1 if mode == "dark" else 0
    raise ValueError("dark must be keep, on, off or theme")


def parse_corners(value: str) -> int | None:
    if value == "keep":
        return None
    table = {"default": 0, "square": 1, "round": 2, "small": 3}
    if value not in table:
        raise ValueError("corners must be keep, default, square, round or small")
    return table[value]


def build_operations(
    effect: str,
    build: int,
    tint: int,
    border: int | None,
    caption: int | None,
    dark: int | None,
    corners: int | None,
) -> tuple[list[tuple], list[str]]:
    if effect not in EFFECTS:
        raise ValueError(f"unknown effect {effect!r}")
    spec = EFFECTS[effect]
    if build < spec.min_build:
        raise Unsupported(f"{effect} needs Windows build {spec.min_build} or newer (this build is {build})")
    notes = [LIMIT_NOTE, LATER_NOTE]
    if effect in ("mica", "mica-alt"):
        notes.append("Mica follows the wallpaper. The blend color is not sent to Desktop Window Manager.")
    operations: list[tuple] = []
    modern = build >= BUILD_BACKDROP
    if spec.kind == "none":
        operations.append(("accent", ACCENT_DISABLED, 0, 0))
        if modern:
            operations.append(("attr", ATTR_BACKDROP, BACKDROP_AUTO))
            operations.append(("attr", ATTR_HOST, 0))
    elif spec.kind == "accent" or (spec.kind == "system" and not modern):
        if spec.kind == "system" and spec.legacy_accent is None:
            raise Unsupported(f"{effect} needs Windows build {BUILD_BACKDROP} or newer (this build is {build})")
        accent = spec.accent if spec.kind == "accent" else spec.legacy_accent
        if modern:
            operations.append(("attr", ATTR_BACKDROP, BACKDROP_NONE))
        operations.append(("accent", accent, 2, tint))
        if modern:
            operations.append(("attr", ATTR_HOST, 0))
        if not modern and effect == "acrylic":
            notes.append("This build uses the Windows 10 acrylic accent. System backdrop acrylic starts at build 22000.")
    else:
        operations.append(("accent", ACCENT_DISABLED, 0, 0))
        operations.append(("attr", ATTR_BACKDROP, spec.backdrop))
        operations.append(("attr", ATTR_HOST, 1))
    extras = (("border", ATTR_BORDER, border), ("caption", ATTR_CAPTION, caption), ("corners", ATTR_CORNERS, corners))
    for label, attr, value in extras:
        if value is None:
            continue
        if not modern:
            notes.append(f"{label} color and corner preference need Windows build {BUILD_BACKDROP} or newer.")
            continue
        operations.append(("attr", attr, value))
    if dark is not None:
        if build < BUILD_DARK:
            notes.append(f"immersive dark mode needs Windows build {BUILD_DARK} or newer.")
        else:
            operations.append(("attr", ATTR_DARK, dark))
    return operations, notes


def format_colorref(value: int) -> str:
    if value == COLOR_NONE:
        return "none"
    if value == COLOR_DEFAULT:
        return "default"
    red, green, blue = value & 255, (value >> 8) & 255, (value >> 16) & 255
    return f"#{red:02X}{green:02X}{blue:02X}"


def describe(operations: list[tuple]) -> list[str]:
    accents = {0: "off", 3: "blur", 4: "acrylic"}
    backdrops = {0: "auto", 1: "none", 2: "mica", 3: "acrylic", 4: "mica-alt"}
    corners = {0: "default", 1: "square", 2: "round", 3: "small"}
    rendered = []
    for op in operations:
        if op[0] == "accent":
            rendered.append(f"accent:{accents.get(op[1], op[1])}:{format_argb(op[3])}")
            continue
        attr, value = op[1], op[2]
        if attr == ATTR_BACKDROP:
            rendered.append(f"backdrop:{backdrops.get(value, value)}")
        elif attr == ATTR_BORDER:
            rendered.append(f"border:{format_colorref(value)}")
        elif attr == ATTR_CAPTION:
            rendered.append(f"caption:{format_colorref(value)}")
        elif attr == ATTR_DARK:
            rendered.append("dark:on" if value else "dark:off")
        elif attr == ATTR_CORNERS:
            rendered.append(f"corners:{corners.get(value, value)}")
        elif attr == ATTR_HOST:
            rendered.append("host-brush:on" if value else "host-brush:off")
        else:
            rendered.append(f"{attr}:{value}")
    return rendered


def select_windows(windows: list[Window], scope: str) -> list[Window]:
    if scope not in ("explorer", "toplevel"):
        raise ValueError("scope must be explorer or toplevel")
    chosen = []
    for window in windows:
        if not window.visible or window.class_name in SKIP_CLASSES:
            continue
        if scope == "explorer":
            if window.class_name in EXPLORER_CLASSES:
                chosen.append(window)
            continue
        if window.style & WS_CHILD:
            continue
        if window.style & (WS_CAPTION | WS_THICKFRAME):
            chosen.append(window)
    return chosen


def conflicts_for(scope: str, effect: str, border_changes: bool, ebm_registered: bool, enabled_mods: set[str]) -> list[str]:
    if effect == "none":
        return []
    found = []
    if ebm_registered and scope == "explorer":
        found.append(EBM_CONFLICT)
    if "translucent-windows" in enabled_mods:
        found.append(MOD_CONFLICTS["translucent-windows"])
    if scope == "explorer" and "windows-11-file-explorer-styler" in enabled_mods:
        found.append(MOD_CONFLICTS["windows-11-file-explorer-styler"])
    if border_changes and "invisible-borders" in enabled_mods:
        found.append(MOD_CONFLICTS["invisible-borders"])
    return found


def window_document(window: Window) -> dict:
    title = window.title.replace("\r", " ").replace("\n", " ")
    return {
        "hwnd": window.hwnd,
        "class": window.class_name,
        "title": title[:200],
        "pid": window.pid,
    }


def draft_ini(
    effect: str,
    light: tuple[int, int, int, int],
    dark: tuple[int, int, int, int],
    clear_address: bool,
    clear_bar: bool,
    clear_winui: bool,
    show_line: bool,
) -> str:
    if effect not in INI_EFFECT:
        raise ValueError("ExplorerBlurMica has no off switch in config.ini. Unregister that extension to remove it.")
    light_r, light_g, light_b, light_a = light
    dark_r, dark_g, dark_b, dark_a = dark

    def flag(value: bool) -> str:
        return "true" if value else "false"

    return (
        "[config]\n"
        f"effect={INI_EFFECT[effect]}\n"
        f"clearAddress={flag(clear_address)}\n"
        f"clearBarBg={flag(clear_bar)}\n"
        f"clearWinUIBg={flag(clear_winui)}\n"
        f"showLine={flag(show_line)}\n"
        "[light]\n"
        f"r={light_r}\ng={light_g}\nb={light_b}\na={light_a}\n"
        "[dark]\n"
        f"r={dark_r}\ng={dark_g}\nb={dark_b}\na={dark_a}\n"
    )


def split_argb(value: int) -> tuple[int, int, int, int]:
    red, green, blue = (value >> 16) & 255, (value >> 8) & 255, value & 255
    return red, green, blue, (value >> 24) & 255


class MemoryRegistry:
    """Small stand-in for the two hives used by tests."""

    def __init__(self, keys: dict | None = None):
        self.keys: dict[tuple[str, str], dict] = keys or {}

    def exists(self, hive: str, path: str) -> bool:
        return (hive, path) in self.keys

    def read_value(self, hive: str, path: str, name: str):
        key = self.keys.get((hive, path))
        if key is None or name not in key:
            return None
        return key[name]

    def write_dword(self, hive: str, path: str, name: str, value: int) -> None:
        self.keys.setdefault((hive, path), {})[name] = int(value)

    def write_string(self, hive: str, path: str, name: str, value: str) -> None:
        self.keys.setdefault((hive, path), {})[name] = str(value)

    def delete_value(self, hive: str, path: str, name: str) -> None:
        key = self.keys.get((hive, path))
        if key is None or name not in key:
            raise FileNotFoundError(path)
        del key[name]

    def delete_key(self, hive: str, path: str) -> None:
        if (hive, path) not in self.keys:
            raise FileNotFoundError(path)
        prefix = path + "\\"
        if any(other.startswith(prefix) for hive_name, other in self.keys if hive_name == hive):
            raise OSError(f"{path} still has subkeys")
        del self.keys[(hive, path)]

    def subkeys(self, hive: str, path: str) -> list[str]:
        prefix = path.rstrip("\\") + "\\"
        names = set()
        for hive_name, other in self.keys:
            if hive_name == hive and other.startswith(prefix):
                names.add(other[len(prefix):].split("\\", 1)[0])
        return sorted(names)


class WindowsRegistry:
    def __init__(self):
        import winreg

        self._winreg = winreg
        self._hives = {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE}

    def exists(self, hive: str, path: str) -> bool:
        try:
            with self._winreg.OpenKey(self._hives[hive], path, 0, self._winreg.KEY_READ):
                return True
        except OSError:
            return False

    def read_value(self, hive: str, path: str, name: str):
        try:
            with self._winreg.OpenKey(self._hives[hive], path, 0, self._winreg.KEY_READ) as key:
                data, _kind = self._winreg.QueryValueEx(key, name)
                return data
        except OSError:
            return None

    def write_dword(self, hive: str, path: str, name: str, value: int) -> None:
        with self._winreg.CreateKeyEx(self._hives[hive], path, 0, self._winreg.KEY_SET_VALUE) as key:
            self._winreg.SetValueEx(key, name, 0, self._winreg.REG_DWORD, int(value))

    def write_string(self, hive: str, path: str, name: str, value: str) -> None:
        with self._winreg.CreateKeyEx(self._hives[hive], path, 0, self._winreg.KEY_SET_VALUE) as key:
            self._winreg.SetValueEx(key, name, 0, self._winreg.REG_SZ, str(value))

    def delete_value(self, hive: str, path: str, name: str) -> None:
        with self._winreg.OpenKey(self._hives[hive], path, 0, self._winreg.KEY_SET_VALUE) as key:
            self._winreg.DeleteValue(key, name)

    def delete_key(self, hive: str, path: str) -> None:
        self._winreg.DeleteKey(self._hives[hive], path)

    def subkeys(self, hive: str, path: str) -> list[str]:
        names = []
        try:
            with self._winreg.OpenKey(self._hives[hive], path, 0, self._winreg.KEY_READ) as key:
                index = 0
                while True:
                    try:
                        names.append(self._winreg.EnumKey(key, index))
                    except OSError:
                        break
                    index += 1
        except OSError:
            return []
        return names


def ebm_registered(reg) -> bool:
    return reg.exists("HKLM", EBM_FOLDER_KEY)


def enabled_windhawk_mods(reg) -> set[str]:
    enabled = set()
    for name in reg.subkeys("HKLM", WINDHAWK_MODS_KEY):
        disabled = reg.read_value("HKLM", WINDHAWK_MODS_KEY + "\\" + name, "Disabled")
        if disabled in (None, 0):
            enabled.add(name)
    return enabled


def transparency_enabled(reg) -> bool | None:
    value = reg.read_value("HKCU", PERSONALIZE, "EnableTransparency")
    if value is None:
        return None
    return bool(value)


def system_uses_dark(reg) -> bool:
    value = reg.read_value("HKCU", PERSONALIZE, "AppsUseLightTheme")
    return value == 0


def read_installed_config(reg) -> dict | None:
    if not ebm_registered(reg):
        return {"registered": False}
    dll = reg.read_value("HKLM", EBM_SERVER_KEY, "")
    document = {"registered": True, "dll": dll}
    if not dll:
        return document
    config_path = Path(str(dll)).resolve().parent / "config.ini"
    document["config"] = str(config_path)
    if not config_path.is_file():
        return document
    parser = configparser.ConfigParser()
    try:
        parser.read(config_path, encoding="utf-8-sig")
    except (OSError, UnicodeError, configparser.Error) as exc:
        document["configError"] = str(exc)
        return document
    if parser.has_option("config", "effect"):
        number = parser.getint("config", "effect")
        document["effect"] = EFFECT_BY_NUMBER.get(number, number)
    for flag in ("clearAddress", "clearBarBg", "clearWinUIBg", "showLine"):
        if parser.has_option("config", flag):
            document[flag] = parser.get("config", flag)
    return document


def windhawk_status(reg) -> dict:
    installed = reg.exists("HKLM", r"SOFTWARE\Windhawk")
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
    return {"installed": installed, "mods": mods}


def label_for(mapping: dict, value) -> str | None:
    for name, number in mapping.items():
        if number == value:
            return name
    return None


def settings_snapshot(reg) -> dict:
    values = {}
    for name, (path, value_name, mapping) in VIEW_SETTINGS.items():
        current = reg.read_value("HKCU", path, value_name)
        values[name] = {
            "value": current,
            "label": None if current is None else label_for(mapping, current),
            "scope": "system" if name == "transparency" else "explorer",
        }
    classic = reg.exists("HKCU", CLASSIC_INPROC)
    values["classic-menu"] = {"label": "on" if classic else "off", "scope": "explorer"}
    return values


def apply_classic(reg, mode: str, saved: dict) -> dict:
    if "classic-menu" not in saved:
        saved["classic-menu"] = {
            "parent": reg.exists("HKCU", CLASSIC_PARENT),
            "key": reg.exists("HKCU", CLASSIC_INPROC),
            "default": reg.read_value("HKCU", CLASSIC_INPROC, "") if reg.exists("HKCU", CLASSIC_INPROC) else None,
        }
    if mode == "on":
        reg.write_string("HKCU", CLASSIC_INPROC, "", "")
    elif reg.exists("HKCU", CLASSIC_INPROC):
        reg.delete_key("HKCU", CLASSIC_INPROC)
    return {"to": mode}


def restore_classic(reg, previous: dict) -> None:
    if previous.get("key"):
        reg.write_string("HKCU", CLASSIC_INPROC, "", "" if previous.get("default") is None else str(previous["default"]))
        return
    if reg.exists("HKCU", CLASSIC_INPROC):
        reg.delete_key("HKCU", CLASSIC_INPROC)
    if not previous.get("parent") and reg.exists("HKCU", CLASSIC_PARENT):
        try:
            reg.delete_key("HKCU", CLASSIC_PARENT)
        except OSError:
            pass


def apply_view_settings(reg, changes: dict) -> tuple[dict, dict]:
    if not changes:
        raise ValueError("name at least one setting to change")
    saved: dict = {}
    applied = {}
    notes = ["New Explorer windows read these settings. This command does not restart the shell."]
    for name, choice in changes.items():
        if name == "classic-menu":
            if choice not in ("on", "off"):
                raise ValueError("classic-menu must be on or off")
            applied[name] = apply_classic(reg, choice, saved)
            notes.append("The classic context menu is loaded with Explorer. Existing windows keep the current menu.")
            continue
        if name not in VIEW_SETTINGS:
            raise ValueError(f"unknown setting {name!r}")
        path, value_name, mapping = VIEW_SETTINGS[name]
        if choice not in mapping:
            raise ValueError(f"{name} does not accept {choice!r}")
        previous = reg.read_value("HKCU", path, value_name)
        reg.write_dword("HKCU", path, value_name, mapping[choice])
        saved[name] = {"existed": previous is not None, "value": previous}
        applied[name] = {"from": previous, "to": mapping[choice]}
        if name == "transparency":
            notes.append("Transparency is a system-wide personalization setting. It also affects other windows.")
    return applied, {"settings": saved, "notes": notes}


def restore_view_settings(reg, saved: dict) -> list[str]:
    restored = []
    for name, previous in saved.items():
        if name == "classic-menu":
            restore_classic(reg, previous)
            restored.append(name)
            continue
        path, value_name, _mapping = VIEW_SETTINGS[name]
        if previous.get("existed"):
            reg.write_dword("HKCU", path, value_name, int(previous["value"]))
        elif reg.exists("HKCU", path):
            try:
                reg.delete_value("HKCU", path, value_name)
            except (FileNotFoundError, OSError):
                pass
        restored.append(name)
    return restored


def merge_settings_state(state: dict, fresh: dict) -> None:
    bucket = state.setdefault("settings", {})
    for name, previous in fresh.items():
        bucket.setdefault(name, previous)


def load_state(path: Path) -> dict:
    if not path.exists():
        return {"version": 1, "effects": None, "settings": {}, "hosts": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("version") != 1:
        raise ValueError(f"unsupported state file {path}")
    data.setdefault("effects", None)
    data.setdefault("settings", {})
    data.setdefault("hosts", {})
    return data


def write_state(path: Path, state: dict) -> None:
    if not state.get("effects") and not state.get("settings") and not state.get("hosts"):
        if path.exists():
            path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


class LogBackend:
    def __init__(self, fail: str | None = None):
        self.calls = []
        self.fail = fail

    def set_accent(self, hwnd: int, state: int, flags: int, color: int) -> str | None:
        self.calls.append(("accent", hwnd, state, flags, color))
        return self.fail

    def set_attribute(self, hwnd: int, attr: int, value: int) -> str | None:
        self.calls.append(("attr", hwnd, attr, value))
        return self.fail


class WindowsBackend:
    def __init__(self):
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
        accent = getattr(self.user32, "SetWindowCompositionAttribute", None)
        if accent is None:
            self._accent = None
        else:
            accent.argtypes = [wintypes.HWND, ctypes.c_void_p]
            accent.restype = wintypes.BOOL
            self._accent = accent
        self.dwm.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        self.dwm.DwmSetWindowAttribute.restype = ctypes.c_long

    def set_accent(self, hwnd: int, state: int, flags: int, color: int) -> str | None:
        if self._accent is None:
            return "SetWindowCompositionAttribute is not exported"
        class Policy(ctypes.Structure):
            _fields_ = [
                ("AccentState", ctypes.c_int),
                ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_uint),
                ("AnimationId", ctypes.c_int),
            ]

        class Data(ctypes.Structure):
            _fields_ = [
                ("Attribute", ctypes.c_int),
                ("Data", ctypes.c_void_p),
                ("Size", ctypes.c_size_t),
            ]

        policy = Policy(state, flags, color & 0xFFFFFFFF, 0)
        payload = Data(ACCENT_POLICY, ctypes.addressof(policy), ctypes.sizeof(policy))
        if not self._accent(hwnd, ctypes.byref(payload)):
            return "SetWindowCompositionAttribute failed"
        return None

    def set_attribute(self, hwnd: int, attr: int, value: int) -> str | None:
        raw = ctypes.c_uint(value & 0xFFFFFFFF)
        hr = self.dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(raw), ctypes.sizeof(raw))
        if hr != 0:
            return f"DwmSetWindowAttribute {attr} returned {hr:#010x}"
        return None


def _read_window(user32, dwm, hwnd: int) -> Window | None:
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = ctypes.c_long
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    name = ctypes.create_unicode_buffer(256)
    if not user32.GetClassNameW(hwnd, name, 256):
        return None
    title = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, title, 512)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if dwm is not None:
        cloaked = ctypes.c_int()
        dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        dwm.DwmGetWindowAttribute.restype = ctypes.c_long
        if dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) == 0 and cloaked.value:
            return None
    return Window(int(hwnd), name.value, title.value, user32.GetWindowLongW(hwnd, -16) & 0xFFFFFFFF, bool(user32.IsWindowVisible(hwnd)), int(pid.value))


def enumerate_windows() -> list[Window]:
    if sys.platform != "win32":
        return []
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    try:
        dwm = ctypes.WinDLL("dwmapi")
    except OSError:
        dwm = None
    rows: list[Window] = []

    def _each(hwnd, _lparam):
        window = _read_window(user32, dwm, hwnd)
        if window is not None:
            rows.append(window)
        return True

    callback = WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(_each)
    user32.EnumWindows.argtypes = [type(callback), wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    if not user32.EnumWindows(callback, 0) and not rows:
        raise OSError(ctypes.get_last_error(), "EnumWindows failed")
    return rows


def apply_operations(backend, windows: list[Window], operations: list[tuple]) -> list[dict]:
    results = []
    for window in windows:
        errors = []
        for op in operations:
            if op[0] == "accent":
                error = backend.set_accent(window.hwnd, op[1], op[2], op[3])
            else:
                error = backend.set_attribute(window.hwnd, op[1], op[2])
            if error:
                errors.append(error)
        results.append({**window_document(window), "ok": not errors, "errors": errors})
    return results


def effect_request(args, reg) -> dict:
    build = windows_build()
    if build is None:
        raise Unsupported("Explorer materials require Windows")
    mode, variant = load_theme(getattr(args, "theme", None), args.mode)
    tint = resolve_tint(args.tint, args.effect, mode, variant)
    border = parse_edge(args.border, variant, "border")
    caption = parse_edge(args.caption, variant, "caption")
    dark = parse_dark(args.dark_mode, mode)
    corners = parse_corners(args.corners)
    operations, notes = build_operations(args.effect, build, tint, border, caption, dark, corners)
    if transparency_enabled(reg) is False and args.effect != "none":
        notes.append("System transparency is off, so backdrops stay opaque until it is turned on.")
    found = conflicts_for(
        args.scope,
        args.effect,
        border is not None,
        ebm_registered(reg),
        enabled_windhawk_mods(reg),
    )
    return {
        "build": build,
        "mode": mode,
        "tint": format_argb(tint),
        "operations": operations,
        "described": describe(operations),
        "notes": notes,
        "conflicts": found,
        "record": {
            "effect": args.effect,
            "scope": args.scope,
            "tint": format_argb(tint),
            "border": None if args.border == "keep" else args.border,
            "caption": None if args.caption == "keep" else args.caption,
            "dark": None if args.dark_mode == "keep" else args.dark_mode,
            "corners": None if args.corners == "keep" else args.corners,
            "mode": mode,
            "theme": args.theme,
        },
    }


def plan_document(args, reg, windows: list[Window]) -> dict:
    request = effect_request(args, reg)
    matched = select_windows(windows, args.scope)
    return {
        "ok": True,
        "action": "plan",
        "effect": args.effect,
        "scope": args.scope,
        "build": request["build"],
        "mode": request["mode"],
        "tint": request["tint"],
        "operations": request["described"],
        "windows": [window_document(window) for window in matched],
        "conflicts": request["conflicts"],
        "notes": request["notes"],
        "applied": False,
    }


def perform_apply(args, reg, windows: list[Window], backend_factory, state_path: Path) -> tuple[int, dict]:
    request = effect_request(args, reg)
    matched = select_windows(windows, args.scope)
    document = {
        "ok": True,
        "action": "apply",
        "effect": args.effect,
        "scope": args.scope,
        "build": request["build"],
        "mode": request["mode"],
        "tint": request["tint"],
        "operations": request["described"],
        "windows": [window_document(window) for window in matched],
        "conflicts": request["conflicts"],
        "notes": request["notes"],
        "applied": False,
    }
    if request["conflicts"] and not args.force:
        document["ok"] = False
        document["reason"] = "an in-process extension already owns this appearance"
        return 2, document
    if not matched:
        document["ok"] = False
        document["reason"] = "no matching windows"
        return 2, document
    results = apply_operations(backend_factory(), matched, request["operations"])
    document["results"] = results
    document["applied"] = any(item["ok"] for item in results)
    if document["applied"] and args.effect != "none":
        state = load_state(state_path)
        state["effects"] = request["record"]
        write_state(state_path, state)
        document["state"] = str(state_path)
    document["ok"] = document["applied"]
    return (0 if document["applied"] else 1), document


def perform_restore(reg, windows: list[Window], backend_factory, state_path: Path, which: str) -> tuple[int, dict]:
    state = load_state(state_path)
    restored = {"effects": False, "settings": [], "hosts": None}
    notes = []
    results = []
    if which in ("all", "effects") and state.get("effects"):
        saved = state["effects"]
        build = windows_build()
        if build is None:
            raise Unsupported("Explorer materials require Windows")
        border = None if not saved.get("border") else COLOR_DEFAULT
        caption = None if not saved.get("caption") else COLOR_DEFAULT
        corners = None if not saved.get("corners") else 0
        dark = None
        if saved.get("dark") is not None:
            dark = 1 if system_uses_dark(reg) else 0
        operations, notes = build_operations("none", build, 0, border, caption, dark, corners)
        matched = select_windows(windows, saved.get("scope") or "explorer")
        if not matched:
            notes.append("No matching windows are open, so the effect record was kept.")
        else:
            results = apply_operations(backend_factory(), matched, operations)
            restored["effects"] = any(item["ok"] for item in results)
            if restored["effects"]:
                state["effects"] = None
            else:
                notes.append("Desktop Window Manager rejected the restore. The effect record was kept.")
    elif which == "effects":
        notes.append("No effect has been applied by this tool.")
    if which in ("all", "settings") and state.get("settings"):
        restored["settings"] = restore_view_settings(reg, state["settings"])
        state["settings"] = {}
        notes.append("View settings were written back. Open a new Explorer window to see them.")
    if which in ("all", "hosts") and state.get("hosts"):
        from hosts import restore_hosts
        restored["hosts"] = restore_hosts(reg, state["hosts"])
        state["hosts"] = {}
        notes.append("ExplorerBlurMica configuration and Windhawk values were written back. Reopen Explorer windows.")
    write_state(state_path, state)
    failed = bool(results) and not restored["effects"] and not restored["settings"] and not restored["hosts"]
    return (1 if failed else 0), {
        "ok": not failed,
        "action": "restore",
        "restored": restored,
        "results": results,
        "notes": notes,
        "state": str(state_path) if state_path.exists() else None,
    }


def notify_setting_change() -> None:
    if sys.platform != "win32":
        return
    user32 = ctypes.WinDLL("user32")
    user32.SendMessageTimeoutW.argtypes = [
        wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPCWSTR,
        wintypes.UINT, wintypes.UINT, ctypes.POINTER(wintypes.DWORD),
    ]
    user32.SendMessageTimeoutW.restype = wintypes.LPARAM
    user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Policy", 2, 1000, None)


def catalog_document() -> dict:
    return {
        "ok": True,
        "action": "catalog",
        "effects": {
            name: {"minBuild": spec.min_build, "kind": spec.kind}
            for name, spec in EFFECTS.items()
        },
        "settings": {
            **{name: sorted(mapping) for name, (_path, _value, mapping) in VIEW_SETTINGS.items()},
            "classic-menu": ["off", "on"],
        },
        "scopes": ["explorer", "toplevel"],
        "outsideProcess": ["blur", "clear-blur", "acrylic", "mica", "mica-alt", "border", "caption", "corners"],
        "insideProcessOnly": [
            "address bar background",
            "scrollbar background",
            "WinUI command bar and navigation styles",
            "per-control XAML themes",
            "GDI theme recoloring",
        ],
    }


def status_document(reg) -> dict:
    build = windows_build()
    return {
        "ok": True,
        "action": "status",
        "build": build,
        "transparency": transparency_enabled(reg),
        "darkApps": system_uses_dark(reg),
        "explorerBlurMica": read_installed_config(reg),
        "windhawk": windhawk_status(reg),
        "settings": settings_snapshot(reg),
    }


def live_registry():
    if sys.platform != "win32":
        raise Unsupported("Explorer materials require Windows")
    return WindowsRegistry()


def state_path_from(args) -> Path:
    return Path(args.state) if getattr(args, "state", None) else default_state_path()


def run_watch(args, reg, enumerate_fn, backend_factory, sleep, cycles: int | None) -> tuple[int, dict]:
    seen = None
    last = None
    count = 0
    while cycles is None or count < cycles:
        windows = enumerate_fn()
        code, document = perform_apply(args, reg, windows, backend_factory, state_path_from(args))
        signature = tuple(item["hwnd"] for item in document.get("windows", []))
        if signature != seen or code != 0:
            last = document
            seen = signature
        count += 1
        if cycles is not None and count >= cycles:
            break
        sleep(args.interval)
    return (0 if last and last.get("applied") else 2), last or {"ok": False, "action": "watch", "applied": False}


def write_draft(args) -> tuple[int, dict]:
    if args.effect == "none":
        raise ValueError("ExplorerBlurMica has no off switch in config.ini. Unregister that extension to remove it.")
    if args.output and args.install_dir:
        raise ValueError("pass either --output or --install-dir")
    mode, variant = load_theme(args.theme, args.mode)
    light_tint = resolve_tint(args.tint if mode == "light" and args.tint != "auto" else "auto", args.effect, "light", None)
    dark_tint = resolve_tint(args.tint if mode == "dark" and args.tint != "auto" else "auto", args.effect, "dark", None)
    if args.theme:
        profile = json.loads(Path(args.theme).read_text(encoding="utf-8"))
        light = profile["variants"]["light"]
        dark = profile["variants"]["dark"]
        light_tint = (default_alpha(args.effect, "light") << 24) | parse_rgb(light["canvas"])
        dark_tint = (default_alpha(args.effect, "dark") << 24) | parse_rgb(dark["canvas"])
        if args.tint != "auto":
            override = parse_argb(args.tint, default_alpha(args.effect, mode))
            if mode == "light":
                light_tint = override
            else:
                dark_tint = override
    text = draft_ini(
        args.effect,
        split_argb(light_tint),
        split_argb(dark_tint),
        args.clear_address,
        args.clear_bar,
        args.clear_winui,
        args.show_line,
    )
    destination = None
    if args.install_dir:
        folder = Path(args.install_dir)
        if not (folder / "ExplorerBlurMica.dll").is_file():
            raise ValueError("install-dir does not already contain ExplorerBlurMica.dll")
        destination = folder / "config.ini"
    elif args.output:
        destination = Path(args.output)
    if destination is not None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(text, encoding="utf-8")
    return 0, {
        "ok": True,
        "action": "draft-ini",
        "effect": args.effect,
        "path": None if destination is None else str(destination),
        "ini": text,
        "notes": [
            "clearAddress, clearBarBg and clearWinUIBg are written for ExplorerBlurMica. This tool does not paint those surfaces itself.",
            "Writing this file does not register a DLL.",
        ],
    }


def dispatch(args, reg=None, windows=None, backend_factory=None, enumerate_fn=None, notify=None) -> tuple[int, dict]:
    if args.command == "catalog":
        return 0, catalog_document()
    if args.command == "draft-ini":
        return write_draft(args)
    if args.command in {"detect", "propose", "presets", "download", "install", "plan-preset", "apply-preset"}:
        import hosts
        return hosts.dispatch_command(args, reg)
    own_reg = reg is None
    if own_reg:
        reg = live_registry()
    if args.command == "status":
        return 0, status_document(reg)
    if args.command == "settings":
        return dispatch_settings(args, reg, notify if notify is not None else notify_setting_change)
    if windows is None:
        windows = enumerate_windows()
    if backend_factory is None:
        backend_factory = WindowsBackend
    path = state_path_from(args)
    if args.command == "plan":
        return 0, plan_document(args, reg, windows)
    if args.command == "apply":
        return perform_apply(args, reg, windows, backend_factory, path)
    if args.command == "restore":
        return perform_restore(reg, windows, backend_factory, path, args.part)
    if args.command == "watch":
        if not 0.2 <= args.interval <= 30:
            raise ValueError("interval must be between 0.2 and 30 seconds")
        return run_watch(args, reg, enumerate_fn or enumerate_windows, backend_factory, time.sleep, None)
    raise ValueError(f"unknown command {args.command}")


def dispatch_settings(args, reg, notify) -> tuple[int, dict]:
    path = state_path_from(args)
    if args.settings_command == "plan":
        return 0, {"ok": True, "action": "settings-plan", "values": settings_snapshot(reg)}
    if args.settings_command == "restore":
        code, document = perform_restore(reg, [], lambda: LogBackend(), path, "settings")
        if document["restored"]["settings"] and notify:
            notify()
        return code, document
    changes = {
        name: getattr(args, name.replace("-", "_"))
        for name in (*VIEW_SETTINGS, "classic-menu")
        if getattr(args, name.replace("-", "_")) is not None
    }
    applied, fresh = apply_view_settings(reg, changes)
    state = load_state(path)
    merge_settings_state(state, fresh["settings"])
    write_state(path, state)
    if notify:
        notify()
    return 0, {
        "ok": True,
        "action": "settings-apply",
        "applied": applied,
        "notes": fresh["notes"],
        "state": str(path),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Plan and apply File Explorer materials without loading code into Explorer.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("catalog", help="list effects and settings this tool can change")
    commands.add_parser("status", help="read Explorer materials, ExplorerBlurMica and Windhawk state")

    def effect_args(target, force=False):
        target.add_argument("--effect", required=True, choices=sorted(EFFECTS))
        target.add_argument("--scope", choices=("explorer", "toplevel"), default="explorer")
        target.add_argument("--theme")
        target.add_argument("--mode", choices=("dark", "light", "preferred"), default="preferred")
        target.add_argument("--tint", default="auto")
        target.add_argument("--border", default="keep")
        target.add_argument("--caption", default="keep")
        target.add_argument("--dark", dest="dark_mode", choices=("keep", "on", "off", "theme"), default="keep")
        target.add_argument("--corners", default="keep")
        target.add_argument("--state")
        if force:
            target.add_argument("--force", action="store_true")

    effect_args(commands.add_parser("plan", help="show the windows and attributes that would change"))
    effect_args(commands.add_parser("apply", help="change the current matching windows"), force=True)
    watch = commands.add_parser("watch", help="keep applying the effect while this process stays open")
    effect_args(watch, force=True)
    watch.add_argument("--interval", type=float, default=0.75)
    restore = commands.add_parser("restore", help="reverse the last apply recorded in the state file")
    restore.add_argument("--part", choices=("all", "effects", "settings", "hosts"), default="all")
    restore.add_argument("--state")

    settings = commands.add_parser("settings", help="read or change a fixed list of Explorer view settings")
    settings_commands = settings.add_subparsers(dest="settings_command", required=True)
    settings_plan = settings_commands.add_parser("plan")
    settings_plan.add_argument("--state")
    settings_apply = settings_commands.add_parser("apply")
    settings_apply.add_argument("--state")
    for name, (_path, _value, mapping) in VIEW_SETTINGS.items():
        settings_apply.add_argument(f"--{name}", choices=sorted(mapping))
    settings_apply.add_argument("--classic-menu", choices=("on", "off"))
    settings_restore = settings_commands.add_parser("restore")
    settings_restore.add_argument("--state")

    draft = commands.add_parser("draft-ini", help="write an ExplorerBlurMica config.ini without registering the DLL")
    draft.add_argument("--effect", required=True, choices=sorted(INI_EFFECT))
    draft.add_argument("--theme")
    draft.add_argument("--mode", choices=("dark", "light", "preferred"), default="preferred")
    draft.add_argument("--tint", default="auto")
    draft.add_argument("--output")
    draft.add_argument("--install-dir")
    draft.add_argument("--clear-address", action="store_true")
    draft.add_argument("--clear-bar", action="store_true")
    draft.add_argument("--clear-winui", action="store_true")
    draft.add_argument("--show-line", action="store_true")

    hosted = commands.add_parser("detect", help="find ExplorerBlurMica and Windhawk from the registry and known folders")
    hosted.add_argument("--root", action="append", default=[])
    propose = commands.add_parser("propose", help="return install and preset questions for the user to choose")
    propose.add_argument("--root", action="append", default=[])
    propose.add_argument("--preview")
    propose.add_argument("--theme")
    propose.add_argument("--mode", choices=("dark", "light", "preferred"), default="preferred")
    propose.add_argument("--dll")
    listed = commands.add_parser("presets", help="list ExplorerBlurMica and Windhawk presets")
    listed.add_argument("--preview")
    listed.add_argument("--theme")
    listed.add_argument("--mode", choices=("dark", "light", "preferred"), default="preferred")
    listed.add_argument("--dll")
    listed.add_argument("--root", action="append", default=[])
    download = commands.add_parser("download", help="download one official GitHub release asset and verify its digest")
    download.add_argument("product", choices=("explorer-blur-mica", "windhawk"))
    download.add_argument("--output", required=True)
    install = commands.add_parser("install", help="install an official release after the user has agreed")
    install.add_argument("product", choices=("explorer-blur-mica", "windhawk", "both"))
    install.add_argument("--yes", action="store_true")
    install.add_argument("--file")
    install.add_argument("--dest")
    install.add_argument("--dll")
    def preset_args(target, write):
        target.add_argument("preset")
        target.add_argument("--theme")
        target.add_argument("--mode", choices=("dark", "light", "preferred"), default="preferred")
        target.add_argument("--dll")
        if write:
            target.add_argument("--yes", action="store_true")
            target.add_argument("--state")

    preset_args(commands.add_parser("plan-preset", help="show one preset without writing it"), False)
    preset_args(commands.add_parser("apply-preset", help="write one preset after the user has agreed to its plan"), True)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        code, document = dispatch(args)
    except (ValueError, Unsupported, OSError, json.JSONDecodeError) as exc:
        emit({"ok": False, "error": str(exc)})
        return 1
    emit(document)
    return code


if __name__ == "__main__":
    sys.exit(main())
