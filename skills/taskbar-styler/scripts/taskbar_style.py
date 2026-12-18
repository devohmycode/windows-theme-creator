#!/usr/bin/env python3
"""Plan, preview, apply, and restore Windows taskbar styling.

`propose`, `plan`, `preview`, and `status` work without Windows and make no
system writes. `apply` requires `--yes` and Windows; `restore` returns recorded
registry, TranslucentTB, and Windhawk values from the state file without
restarting explorer.exe.
"""

from __future__ import annotations

import argparse
import base64
import ctypes
import hashlib
import importlib.util
import json
import mimetypes
import os
import sys
from html import escape
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent


def _load_hosts():
    cached = sys.modules.get("taskbar_hosts")
    if cached is not None:
        return cached
    spec = importlib.util.spec_from_file_location("taskbar_hosts", SCRIPT_DIR / "hosts.py")
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {SCRIPT_DIR / 'hosts.py'}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["taskbar_hosts"] = module
    spec.loader.exec_module(module)
    return module


hosts = _load_hosts()

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ADVANCED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
PERSONALIZE_KEY = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
SEARCH_KEY = r"Software\Microsoft\Windows\CurrentVersion\Search"
DWM_KEY = r"Software\Microsoft\Windows\DWM"
ACCENT_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Accent"

ALIGNMENT_VALUES = {"left": 0, "center": 1}
ALIGNMENT_NAMES = {0: "left", 1: "center"}
SEARCH_MODES = {"hide": 0, "icon": 1, "box": 2, "icon-label": 3}
SEARCH_NAMES = {v: k for k, v in SEARCH_MODES.items()}
TOGGLE_MODES = {"hide": 0, "show": 1}

SYSTEM_ACCENT_NOTE = "Changing the Windows accent color is system-wide, not taskbar-only."
NO_PROFILE_ACCENT_NOTE = "No design profile was provided; the accent toggle changes while system accent color bytes stay unchanged."
TRANSPARENCY_OFF_NOTE = "Windows transparency (EnableTransparency) is off; explorer-styler owns that setting."
NEUTRAL_ACCENT_SWATCH = "#6E7681"


def emit(document: dict) -> None:
    print(json.dumps(document, indent=2, ensure_ascii=False))


def default_state_path() -> Path:
    root = Path.home() / "AppData" / "Local"
    if not root.exists():
        root = Path.cwd()
    return root / "windows-theme-creator" / "taskbar-style.json"


def parse_rgb_tuple(text: str) -> tuple[int, int, int]:
    norm = hosts.normalize_rgb(text)
    value = int(norm[1:], 16)
    return (value >> 16) & 255, (value >> 8) & 255, value & 255


def _blend(rgb: tuple[int, int, int], target: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return tuple(max(0, min(255, round(c + (t - c) * factor))) for c, t in zip(rgb, target))


def pack_aabbggrr(r: int, g: int, b: int, alpha: int = 0xFF) -> int:
    return ((alpha & 255) << 24) | ((b & 255) << 16) | ((g & 255) << 8) | (r & 255)


def pack_aarrggbb(r: int, g: int, b: int, alpha: int = 0xC4) -> int:
    return ((alpha & 255) << 24) | ((r & 255) << 16) | ((g & 255) << 8) | (b & 255)


def build_accent_palette(r: int, g: int, b: int, existing: bytes | None = None) -> tuple[bytes, tuple[int, int, int]]:
    """Build the 32-byte Explorer AccentPalette (8 x RR GG BB 00) and return (bytes, dark1_rgb)."""
    base = (r, g, b)
    light3 = _blend(base, (255, 255, 255), 0.55)
    light2 = _blend(base, (255, 255, 255), 0.35)
    light1 = _blend(base, (255, 255, 255), 0.15)
    dark1 = _blend(base, (0, 0, 0), 0.15)
    dark2 = _blend(base, (0, 0, 0), 0.35)
    dark3 = _blend(base, (0, 0, 0), 0.58)
    tail = existing[28:32] if isinstance(existing, (bytes, bytearray)) and len(existing) == 32 else bytes((0x88, 0x17, 0x98, 0x00))
    out = bytearray()
    for shade in (light3, light2, light1, base, dark1, dark2, dark3):
        out.extend((shade[0], shade[1], shade[2], 0))
    out.extend(tail)
    return bytes(out), dark1


def variant_of(profile: dict, mode: str = "preferred") -> tuple[str, dict]:
    chosen = profile.get("preferred", "dark") if mode == "preferred" else mode
    if chosen not in ("light", "dark"):
        raise ValueError("mode must be light, dark or preferred")
    try:
        variant = profile["variants"][chosen]
        hosts.normalize_rgb(variant["canvas"])
        if "accent" in variant:
            hosts.normalize_rgb(variant["accent"])
    except (KeyError, TypeError) as exc:
        raise ValueError("theme needs variants.light and variants.dark with canvas and accent colors") from exc
    return chosen, variant


def load_theme(path: str | None, mode: str = "preferred") -> tuple[str, dict | None, dict | None]:
    if not path:
        if mode not in ("preferred", "light", "dark"):
            raise ValueError("mode must be light, dark or preferred")
        return ("dark" if mode == "preferred" else mode), None, None
    profile = json.loads(Path(path).read_text(encoding="utf-8"))
    chosen, variant = variant_of(profile, mode)
    return chosen, variant, profile


class MemoryRegistry:
    """In-memory stand-in for HKCU and HKLM hives used in tests and non-Windows runs."""

    def __init__(self, keys: dict | None = None):
        self.keys: dict[tuple[str, str], dict] = keys if keys is not None else {}

    def exists(self, hive: str, path: str) -> bool:
        return (hive, path) in self.keys

    def read_value(self, hive: str, path: str, name: str):
        key = self.keys.get((hive, path))
        if key is None or name not in key:
            return None
        return key[name]

    def write_dword(self, hive: str, path: str, name: str, value: int) -> None:
        self.keys.setdefault((hive, path), {})[name] = int(value) & 0xFFFFFFFF

    def write_string(self, hive: str, path: str, name: str, value: str) -> None:
        self.keys.setdefault((hive, path), {})[name] = str(value)

    def write_binary(self, hive: str, path: str, name: str, value: bytes) -> None:
        self.keys.setdefault((hive, path), {})[name] = bytes(value)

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
            self._winreg.SetValueEx(key, name, 0, self._winreg.REG_DWORD, int(value) & 0xFFFFFFFF)

    def write_string(self, hive: str, path: str, name: str, value: str) -> None:
        with self._winreg.CreateKeyEx(self._hives[hive], path, 0, self._winreg.KEY_SET_VALUE) as key:
            self._winreg.SetValueEx(key, name, 0, self._winreg.REG_SZ, str(value))

    def write_binary(self, hive: str, path: str, name: str, value: bytes) -> None:
        with self._winreg.CreateKeyEx(self._hives[hive], path, 0, self._winreg.KEY_SET_VALUE) as key:
            self._winreg.SetValueEx(key, name, 0, self._winreg.REG_BINARY, bytes(value))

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


def live_registry(require_windows: bool = False):
    if sys.platform != "win32":
        if require_windows:
            raise RuntimeError("this command requires Windows")
        return MemoryRegistry()
    return WindowsRegistry()


def broadcast_settings_change() -> None:
    """Notify Windows of color/tray changes without restarting explorer.exe."""
    if sys.platform != "win32":
        return
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        HWND_BROADCAST = 0xFFFF
        WM_SETTINGCHANGE = 0x001A
        SMTO_ABORTIFHUNG = 0x0002
        result = ctypes.c_size_t()
        for param in ("ImmersiveColorSet", "TraySettings"):
            user32.SendMessageTimeoutW(
                HWND_BROADCAST,
                WM_SETTINGCHANGE,
                0,
                ctypes.c_wchar_p(param),
                SMTO_ABORTIFHUNG,
                1000,
                ctypes.byref(result),
            )
    except OSError:
        pass


def taskbar_snapshot(reg) -> dict:
    align_val = reg.read_value("HKCU", ADVANCED_KEY, "TaskbarAl")
    prev_val = reg.read_value("HKCU", PERSONALIZE_KEY, "ColorPrevalence")
    trans_val = reg.read_value("HKCU", PERSONALIZE_KEY, "EnableTransparency")
    search_val = reg.read_value("HKCU", SEARCH_KEY, "SearchboxTaskbarMode")
    widgets_val = reg.read_value("HKCU", ADVANCED_KEY, "TaskbarDa")
    taskview_val = reg.read_value("HKCU", ADVANCED_KEY, "ShowTaskViewButton")
    accent_val = reg.read_value("HKCU", DWM_KEY, "AccentColor")
    return {
        "alignment": {
            "value": align_val,
            "label": ALIGNMENT_NAMES.get(align_val, "center" if align_val is None else str(align_val)),
        },
        "colorPrevalence": prev_val,
        "enableTransparency": None if trans_val is None else bool(trans_val),
        "accentColorDword": accent_val,
        "buttons": {
            "search": {"value": search_val, "label": SEARCH_NAMES.get(search_val)},
            "widgets": {"value": widgets_val, "label": None if widgets_val is None else ("show" if widgets_val else "hide")},
            "taskView": {"value": taskview_val, "label": None if taskview_val is None else ("show" if taskview_val else "hide")},
        },
    }


def _serialize_reg_value(kind: str, value):
    if value is None:
        return None
    if kind == "binary":
        return bytes(value).hex().upper()
    if kind == "dword":
        return int(value) & 0xFFFFFFFF
    return str(value)


def _plan_windows_changes(
    reg,
    win_preset_id: str,
    theme_variant: dict | None,
    search: str | None = None,
    widgets: str | None = None,
    task_view: str | None = None,
) -> tuple[list[dict], list[str], dict]:
    preset = hosts.windows_preset_by_id(win_preset_id)
    changes: list[dict] = []
    notes: list[str] = []

    def add_change(hive: str, path: str, name: str, kind: str, new_value) -> None:
        current = reg.read_value(hive, path, name)
        cur_ser = _serialize_reg_value(kind, current)
        new_ser = _serialize_reg_value(kind, new_value)
        if cur_ser != new_ser:
            changes.append({
                "hive": hive,
                "path": path,
                "name": name,
                "kind": kind,
                "from": cur_ser,
                "to": new_ser,
            })

    if preset["alignment"] is not None:
        add_change("HKCU", ADVANCED_KEY, "TaskbarAl", "dword", ALIGNMENT_VALUES[preset["alignment"]])

    accent_hex = None
    accent_changed = False
    if preset["colorPrevalence"] is not None:
        add_change("HKCU", PERSONALIZE_KEY, "ColorPrevalence", "dword", preset["colorPrevalence"])
        if preset["colorPrevalence"] == 1:
            if theme_variant and theme_variant.get("accent"):
                accent_hex = hosts.normalize_rgb(theme_variant["accent"])
                r, g, b = parse_rgb_tuple(accent_hex)
                existing_palette = reg.read_value("HKCU", ACCENT_KEY, "AccentPalette")
                palette_bytes, dark1 = build_accent_palette(r, g, b, existing_palette)
                add_change("HKCU", DWM_KEY, "AccentColor", "dword", pack_aabbggrr(r, g, b, 0xFF))
                add_change("HKCU", DWM_KEY, "ColorizationColor", "dword", pack_aarrggbb(r, g, b, 0xC4))
                add_change("HKCU", DWM_KEY, "ColorizationAfterglow", "dword", pack_aarrggbb(r, g, b, 0xC4))
                add_change("HKCU", ACCENT_KEY, "AccentColorMenu", "dword", pack_aabbggrr(r, g, b, 0xFF))
                add_change("HKCU", ACCENT_KEY, "StartColorMenu", "dword", pack_aabbggrr(dark1[0], dark1[1], dark1[2], 0xFF))
                add_change("HKCU", ACCENT_KEY, "AccentPalette", "binary", palette_bytes)
                accent_changed = True
                notes.append(SYSTEM_ACCENT_NOTE)
            else:
                notes.append(NO_PROFILE_ACCENT_NOTE)

    if search and search != "keep":
        if search not in SEARCH_MODES:
            raise ValueError(f"search must be keep or one of {', '.join(SEARCH_MODES)}")
        add_change("HKCU", SEARCH_KEY, "SearchboxTaskbarMode", "dword", SEARCH_MODES[search])
    if widgets and widgets != "keep":
        if widgets not in TOGGLE_MODES:
            raise ValueError("widgets must be keep, show, or hide")
        add_change("HKCU", ADVANCED_KEY, "TaskbarDa", "dword", TOGGLE_MODES[widgets])
    if task_view and task_view != "keep":
        if task_view not in TOGGLE_MODES:
            raise ValueError("task-view must be keep, show, or hide")
        add_change("HKCU", ADVANCED_KEY, "ShowTaskViewButton", "dword", TOGGLE_MODES[task_view])

    snapshot = taskbar_snapshot(reg)
    effective_alignment = preset["alignment"] or snapshot["alignment"]["label"]
    summary = {
        "preset": win_preset_id,
        "alignment": effective_alignment,
        "colorPrevalence": preset["colorPrevalence"] if preset["colorPrevalence"] is not None else snapshot["colorPrevalence"],
        "accentColor": accent_hex,
        "accentBytesChanged": accent_changed,
        "buttons": {
            "search": search if (search and search != "keep") else snapshot["buttons"]["search"]["label"],
            "widgets": widgets if (widgets and widgets != "keep") else snapshot["buttons"]["widgets"]["label"],
            "taskView": task_view if (task_view and task_view != "keep") else snapshot["buttons"]["taskView"]["label"],
        },
    }
    return changes, notes, summary


def build_plan(
    reg,
    found: dict,
    path: str,
    preset: str | None = None,
    windows_preset: str | None = None,
    host: str | None = None,
    theme: str | None = None,
    mode: str = "preferred",
    color: str | None = None,
    copy_path: str | None = None,
    wallpaper: str | None = None,
    search: str | None = None,
    widgets: str | None = None,
    task_view: str | None = None,
) -> dict:
    if path not in ("two-layers", "translucenttb", "windows-settings", "agent"):
        raise ValueError(f"unknown path {path!r}. Expected two-layers, translucenttb, windows-settings, or agent.")
    if host is not None and host not in ("translucenttb", "windhawk"):
        raise ValueError(f"unknown host {host!r}. Expected translucenttb or windhawk.")

    ttb = found["translucentTB"]
    wh = found["windhawk"]
    chosen_mode, variant, profile = load_theme(theme, mode)
    explicit_color = hosts.normalize_rgb(color) if color else None

    notes: list[str] = []
    decision = None
    effective_path = path
    effective_host = host
    conflict_info = {"detected": False, "resolved": True, "otherHost": None}

    if path == "agent":
        decision = hosts.decide_agent_path(found)
        notes.extend(decision["notes"])
        if decision["askHost"]:
            if host is None:
                raise ValueError(
                    "unresolved host conflict: both TranslucentTB and Windhawk Taskbar Styler are painting the taskbar. "
                    "Pass --host translucenttb or --host windhawk after answering the host question."
                )
            effective_path = "two-layers"
            effective_host = host
            conflict_info = {
                "detected": True,
                "resolved": True,
                "otherHost": "windhawk" if host == "translucenttb" else "translucenttb",
            }
            notes.append(f"Host conflict resolved in favor of {host}; {conflict_info['otherHost']} is left untouched.")
        else:
            effective_path = decision["path"]
            effective_host = decision["host"]
    elif path == "translucenttb":
        effective_host = "translucenttb"
        if wh["stylerEnabled"]:
            if host != "translucenttb":
                raise ValueError(
                    "unresolved host conflict: Windhawk Taskbar Styler is already enabled. "
                    "Answer the host question and pass --host translucenttb or --host windhawk."
                )
            conflict_info = {"detected": True, "resolved": True, "otherHost": "windhawk"}
            notes.append("Windhawk Taskbar Styler is left untouched.")
    elif path == "two-layers":
        if host is None:
            if ttb["active"] and wh["stylerEnabled"]:
                raise ValueError(
                    "unresolved host conflict: both TranslucentTB and Windhawk Taskbar Styler are active. "
                    "Answer the host question and pass --host translucenttb or --host windhawk."
                )
            if ttb["installed"] and not wh["stylerEnabled"]:
                effective_host = "translucenttb"
                if ttb["idle"]:
                    notes.append("TranslucentTB is installed but idle; the material appears when TranslucentTB is running.")
            elif wh["stylerEnabled"] and not ttb["active"]:
                effective_host = "windhawk"
                if ttb["idle"]:
                    notes.append("TranslucentTB is idle and left untouched. Starting TranslucentTB later can fight the Windhawk mod.")
            elif wh["stylerInstalled"] and not ttb["installed"]:
                effective_host = "windhawk"
            elif wh["found"] and not ttb["installed"]:
                effective_host = "windhawk"
            elif ttb["installed"]:
                effective_host = "translucenttb"
            else:
                raise ValueError(
                    "no material host is installed for two-layers. Install TranslucentTB or Windhawk, pass --root, "
                    "or use --path windows-settings."
                )
        else:
            if host == "translucenttb" and wh["stylerEnabled"]:
                conflict_info = {"detected": True, "resolved": True, "otherHost": "windhawk"}
                notes.append("Windhawk Taskbar Styler is left untouched.")
            elif host == "windhawk" and ttb["active"]:
                conflict_info = {"detected": True, "resolved": True, "otherHost": "translucenttb"}
                notes.append("TranslucentTB is left untouched.")
    elif path == "windows-settings":
        effective_host = None

    # Determine Windows layer preset
    if effective_path == "windows-settings":
        win_preset_id = windows_preset or preset or "accent-bar"
    elif effective_path == "translucenttb":
        win_preset_id = windows_preset or "keep"
    else:
        win_preset_id = windows_preset or "accent-bar"

    reg_changes, win_notes, win_summary = _plan_windows_changes(
        reg,
        win_preset_id,
        variant,
        search=search,
        widgets=widgets,
        task_view=task_view,
    )
    notes.extend(win_notes)

    if reg.read_value("HKCU", PERSONALIZE_KEY, "EnableTransparency") == 0:
        notes.append(TRANSPARENCY_OFF_NOTE)

    # Material host plan
    ttb_plan = None
    windhawk_plan = None
    material_preset = None

    if effective_host == "translucenttb":
        selected_copy, needs_copy = hosts.select_ttb_copy(found, copy_path)
        if needs_copy:
            raise ValueError("several TranslucentTB settings files were found. Pass --copy to choose one.")
        if selected_copy is None:
            raise ValueError("TranslucentTB was not found. Install it, pass --root, or choose windows-settings.")
        material_preset = preset or hosts.recommend_ttb_preset(theme, has_color=bool(variant or explicit_color))
        settings_path = Path(selected_copy["settingsPath"])
        existing = hosts.read_ttb_settings(settings_path)
        canvas = variant["canvas"] if variant else explicit_color
        accent = (variant.get("accent") or variant["canvas"]) if variant else explicit_color
        merged, diff = hosts.merge_ttb_settings(existing, material_preset, canvas=canvas, accent=accent)
        ttb_plan = {
            "status": "change",
            "preset": material_preset,
            "kind": selected_copy["kind"],
            "settingsPath": str(settings_path),
            "settingsExists": selected_copy["settingsExists"],
            "running": selected_copy["running"],
            "diff": diff,
            "merged": merged,
            "desktop": merged.get("desktop_appearance", {}),
            "maximized": merged.get("maximized_window_appearance", {}),
        }
        if material_preset == "blur":
            notes.append(hosts.BLUR_LIMIT_NOTE)
        notes.append(hosts.XAML_CONFLICT_NOTE)
        notes.append(hosts.EXPLORER_TAP_RISK_NOTE)
        if not selected_copy["running"]:
            notes.append("The TranslucentTB material appears while TranslucentTB is running.")
    elif effective_host == "windhawk":
        material_preset = preset or "keep"
        if not wh["stylerInstalled"]:
            windhawk_plan = {
                "status": "skip",
                "mod": "windows-11-taskbar-styler",
                "preset": "keep",
                "reason": "Windows 11 Taskbar Styler is not installed from the Windhawk catalog.",
                "changes": [],
            }
            notes.append("Windows 11 Taskbar Styler is skipped until it is installed from the Windhawk catalog.")
        else:
            mod_id = wh["stylerId"]
            wh_changes = []
            enable_mod = False
            if not wh["stylerEnabled"]:
                if host == "windhawk":
                    enable_mod = True
                    wh_changes.append({
                        "hive": "HKLM",
                        "path": f"{hosts.WINDHAWK_MODS_KEY}\\{mod_id}",
                        "name": "Disabled",
                        "kind": "dword",
                        "from": reg.read_value("HKLM", f"{hosts.WINDHAWK_MODS_KEY}\\{mod_id}", "Disabled"),
                        "to": 0,
                    })
                    notes.append(f"This plan enables the currently disabled Windhawk mod {mod_id}.")
                else:
                    notes.append(f"Windhawk mod {mod_id} is disabled and left untouched.")
            if material_preset != "keep":
                valid_ids = {item["id"] for item in wh["themes"]}
                if not valid_ids:
                    raise ValueError(
                        f"Windhawk mod {mod_id} theme option list could not be read; only 'keep' is allowed."
                    )
                if material_preset not in valid_ids:
                    raise ValueError(
                        f"theme {material_preset!r} was not found in the installed {mod_id} option list."
                    )
                settings_key = f"{hosts.WINDHAWK_MODS_KEY}\\{mod_id}\\Settings"
                prev_theme = reg.read_value("HKLM", settings_key, "theme")
                if prev_theme != material_preset:
                    wh_changes.append({
                        "hive": "HKLM",
                        "path": settings_key,
                        "name": "theme",
                        "kind": "sz",
                        "from": prev_theme,
                        "to": material_preset,
                    })
            windhawk_plan = {
                "status": "change" if wh_changes else "keep",
                "mod": mod_id,
                "preset": material_preset,
                "enableMod": enable_mod,
                "currentTheme": wh["currentTheme"],
                "changes": wh_changes,
            }
            notes.append(hosts.XAML_CONFLICT_NOTE)
            if wh_changes:
                notes.append("Custom XAML controlStyles are not written; only the installed mod theme setting is updated.")

    # Deduplicate notes preserving order
    unique_notes = list(dict.fromkeys(notes))

    backdrop_canvas = variant["canvas"] if variant else (explicit_color or ("#161922" if chosen_mode == "dark" else "#E9EDF4"))
    preview_accent = (
        variant["accent"]
        if (variant and variant.get("accent"))
        else (explicit_color or NEUTRAL_ACCENT_SWATCH)
    )

    plan_doc = {
        "version": 1,
        "ok": True,
        "action": "plan",
        "applied": False,
        "requestedPath": path,
        "path": effective_path,
        "host": effective_host,
        "preset": material_preset or win_preset_id,
        "mode": chosen_mode,
        "theme": str(Path(theme).resolve()) if theme else None,
        "themeName": profile.get("name") if isinstance(profile, dict) else None,
        "color": explicit_color,
        "wallpaper": str(Path(wallpaper).resolve()) if wallpaper else None,
        "backdropCanvas": backdrop_canvas,
        "previewAccent": preview_accent,
        "decision": decision,
        "conflict": conflict_info,
        "windows": {
            **win_summary,
            "changes": reg_changes,
        },
        "translucentTB": ttb_plan,
        "windhawk": windhawk_plan,
        "notes": unique_notes,
    }
    digest_payload = json.dumps(plan_doc, sort_keys=True, ensure_ascii=False).encode("utf-8")
    plan_doc["planId"] = hashlib.sha256(digest_payload).hexdigest()[:16]
    return plan_doc


def _rgba_from_ttb_color(color_str: str | None, fallback_rgb: str, default_alpha: float) -> tuple[str, int]:
    if not color_str:
        r, g, b = parse_rgb_tuple(fallback_rgb)
        pct = round(default_alpha * 100)
        return f"rgba({r}, {g}, {b}, {default_alpha:.3f})", pct
    raw = color_str.lstrip("#")
    if len(raw) == 8:
        r, g, b, a = int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16), int(raw[6:8], 16)
        alpha = a / 255.0
        return f"rgba({r}, {g}, {b}, {alpha:.3f})", round(alpha * 100)
    if len(raw) == 6:
        r, g, b = int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)
        return f"rgba({r}, {g}, {b}, 1.000)", 100
    r, g, b = parse_rgb_tuple(fallback_rgb)
    return f"rgba({r}, {g}, {b}, {default_alpha:.3f})", round(default_alpha * 100)


def _wallpaper_css(plan: dict, wallpaper_override: str | None) -> str:
    candidate = wallpaper_override or plan.get("wallpaper")
    if candidate:
        path = Path(candidate)
        if path.is_file():
            mime, _ = mimetypes.guess_type(path.name)
            mime = mime or "image/png"
            b64 = base64.b64encode(path.read_bytes()).decode("ascii")
            return f"url('data:{mime};base64,{b64}') center / cover no-repeat"
    canvas = plan.get("backdropCanvas") or "#181C24"
    accent = plan.get("previewAccent") or "#4F8EF7"
    return (
        f"radial-gradient(circle at 22% 28%, {accent}55 0%, transparent 45%), "
        f"radial-gradient(circle at 78% 68%, {accent}33 0%, transparent 50%), "
        f"linear-gradient(135deg, {canvas} 0%, #0E1117 100%)"
    )


def _bar_visual_for_state(plan: dict, state_name: str) -> dict:
    ttb = plan.get("translucentTB")
    win = plan.get("windows") or {}
    accent_on = win.get("colorPrevalence") == 1
    win_accent = win.get("accentColor") or NEUTRAL_ACCENT_SWATCH
    canvas = plan.get("backdropCanvas") or "#181C24"
    is_dark = plan.get("mode", "dark") == "dark"

    if ttb and ttb.get("status") == "change":
        desktop = ttb.get("desktop") or {}
        maximized = ttb.get("maximized") or {}
        if state_name == "maximized" and maximized.get("enabled"):
            node = maximized
        else:
            node = desktop
        effect = node.get("accent", "normal")
        show_line = node.get("show_line")
        if effect == "clear":
            bg, pct = "rgba(0, 0, 0, 0.000)", 0
            blur = 0
        elif effect == "acrylic":
            bg, pct = _rgba_from_ttb_color(node.get("color"), canvas, 0.25)
            blur = 18
        elif effect == "blur":
            bg, pct = _rgba_from_ttb_color(node.get("color"), canvas, 0.25)
            blur = 14
        elif effect == "opaque":
            bg, pct = _rgba_from_ttb_color(node.get("color"), canvas, 1.0)
            blur = 0
        else:
            if accent_on:
                bg, pct = _rgba_from_ttb_color(win_accent, win_accent, 0.90)
                blur = 12
            else:
                bg = "rgba(24, 27, 34, 0.850)" if is_dark else "rgba(243, 245, 249, 0.860)"
                pct = 85
                blur = 12
        return {
            "state": state_name,
            "material": effect,
            "background": bg,
            "opacityPct": pct,
            "blurPx": blur,
            "tint": node.get("color") or (win_accent if accent_on else "Windows default"),
            "showLine": True if show_line is None else bool(show_line),
            "lineLabel": "unchanged" if show_line is None else ("on" if show_line else "off"),
        }

    # Windows settings only or Windhawk host
    if accent_on:
        bg, pct = _rgba_from_ttb_color(win_accent, win_accent, 0.92 if state_name == "maximized" else 0.86)
        tint_label = win_accent if win.get("accentColor") else f"{NEUTRAL_ACCENT_SWATCH} (neutral swatch; system color unchanged)"
    else:
        if state_name == "maximized":
            bg = "rgba(24, 27, 34, 0.960)" if is_dark else "rgba(243, 245, 249, 0.960)"
            pct = 96
        else:
            bg = "rgba(24, 27, 34, 0.840)" if is_dark else "rgba(243, 245, 249, 0.860)"
            pct = 84
        tint_label = "Windows default"
    wh = plan.get("windhawk")
    mat = f"Windhawk ({wh['preset']})" if (wh and wh.get("status") != "skip") else "Windows Fluent"
    return {
        "state": state_name,
        "material": mat,
        "background": bg,
        "opacityPct": pct,
        "blurPx": 12,
        "tint": tint_label,
        "showLine": True,
        "lineLabel": "Windows default",
    }


def render_preview_html(plan: dict, wallpaper_override: str | None = None) -> str:
    alignment = (plan.get("windows") or {}).get("alignment") or "center"
    desktop_vis = _bar_visual_for_state(plan, "desktop")
    max_vis = _bar_visual_for_state(plan, "maximized")
    backdrop_css = _wallpaper_css(plan, wallpaper_override)
    accent = plan.get("previewAccent") or "#4F8EF7"
    is_dark = plan.get("mode", "dark") == "dark"

    reg_rows = "".join(
        f"<tr><td><code>{escape(c['hive'])}\\{escape(c['path'])}</code></td>"
        f"<td><code>{escape(c['name'])}</code></td>"
        f"<td>{escape(str(c['from']))}</td><td>{escape(str(c['to']))}</td></tr>"
        for c in (plan.get("windows") or {}).get("changes", [])
    ) or '<tr><td colspan="4">No Windows registry changes.</td></tr>'

    ttb = plan.get("translucentTB")
    if ttb:
        ttb_rows = "".join(
            f"<tr><td><code>{escape(d['field'])}</code></td>"
            f"<td>{escape(str(d['from']))}</td><td>{escape(str(d['to']))}</td></tr>"
            for d in ttb.get("diff", [])
        ) or '<tr><td colspan="3">settings.json already matches this preset.</td></tr>'
        ttb_section = (
            f"<h3>TranslucentTB ({escape(ttb['preset'])})</h3>"
            f"<p class='sub'>Target: <code>{escape(ttb['settingsPath'])}</code></p>"
            f"<table><thead><tr><th>Field</th><th>From</th><th>To</th></tr></thead><tbody>{ttb_rows}</tbody></table>"
        )
    else:
        ttb_section = "<h3>TranslucentTB</h3><p class='sub'>Not modified by this plan.</p>"

    wh = plan.get("windhawk")
    if wh:
        wh_status = f"{wh['status']} ({wh['mod']})"
        wh_rows = "".join(
            f"<tr><td><code>{escape(c['name'])}</code></td><td>{escape(str(c['from']))}</td><td>{escape(str(c['to']))}</td></tr>"
            for c in wh.get("changes", [])
        ) or f"<tr><td colspan='3'>{escape(wh.get('reason') or 'Current Windhawk settings kept unchanged.')}</td></tr>"
        wh_section = (
            f"<h3>Windhawk: {escape(wh_status)}</h3>"
            f"<table><thead><tr><th>Setting</th><th>From</th><th>To</th></tr></thead><tbody>{wh_rows}</tbody></table>"
        )
    else:
        wh_section = "<h3>Windhawk</h3><p class='sub'>Not modified by this plan.</p>"

    notes_html = "".join(f"<li>{escape(note)}</li>" for note in plan.get("notes", []))
    decision = plan.get("decision")
    decision_html = (
        f"<p class='decision'><strong>Decision rule #{decision['ruleLine']}:</strong> {escape(decision['ruleReason'])}</p>"
        if decision
        else ""
    )

    states_json = json.dumps({"desktop": desktop_vis, "maximized": max_vis})
    buttons = (plan.get("windows") or {}).get("buttons") or {}
    show_search = buttons.get("search") not in (None, "hide")
    show_widgets = buttons.get("widgets") == "show"
    show_taskview = buttons.get("taskView") == "show"

    def extra_buttons_html() -> str:
        parts = []
        if show_search:
            label = "Search" if buttons.get("search") in ("box", "icon-label") else "S"
            parts.append(f'<span class="tb-pill" title="Search">{escape(label)}</span>')
        if show_taskview:
            parts.append('<span class="tb-icon" title="Task View">TV</span>')
        return "".join(parts)

    widgets_html = '<span class="tb-pill widgets" title="Widgets">Weather</span>' if show_widgets else ""

    def render_stage_bar(vis: dict, css_id: str) -> str:
        line_cls = "line-on" if vis["showLine"] else "line-off"
        align_cls = "align-left" if alignment == "left" else "align-center"
        style_attr = (
            f"background:{vis['background']};"
            f"backdrop-filter:blur({vis['blurPx']}px);"
            f"-webkit-backdrop-filter:blur({vis['blurPx']}px);"
        )
        return (
            f'<div class="taskbar {align_cls} {line_cls}" id="{css_id}" style="{style_attr}">'
            f'<div class="tb-left">{widgets_html}</div>'
            f'<div class="tb-apps">'
            f'<span class="tb-start" style="background:{escape(accent)}"></span>'
            f'{extra_buttons_html()}'
            f'<span class="tb-icon active"></span>'
            f'<span class="tb-icon"></span>'
            f'<span class="tb-icon"></span>'
            f'<span class="tb-icon"></span>'
            f'</div>'
            f'<div class="tb-tray"><span>ENG</span><span>12:00</span></div>'
            f'</div>'
        )

    title_text = f"Taskbar Preview - {plan.get('themeName') or plan.get('preset')}"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title_text)}</title>
<style>
:root {{
  --bg: {"#0F1116" if is_dark else "#F4F6FA"};
  --panel: {"#171B24" if is_dark else "#FFFFFF"};
  --text: {"#F1F3F8" if is_dark else "#181C24"};
  --muted: {"#9AA3B5" if is_dark else "#596375"};
  --border: {"rgba(255,255,255,0.12)" if is_dark else "rgba(15,23,42,0.12)"};
  --accent: {escape(accent)};
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font: 14px/1.5 "Segoe UI", system-ui, sans-serif; background: var(--bg); color: var(--text); }}
main {{ max-width: 1080px; margin: 0 auto; padding: 24px; }}
header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 18px; }}
h1 {{ margin: 0; font-size: 22px; }}
.sub {{ color: var(--muted); margin: 4px 0 12px; }}
.switcher {{ display: inline-flex; gap: 6px; padding: 4px; border-radius: 10px; background: var(--panel); border: 1px solid var(--border); }}
.switcher button {{ border: 0; background: transparent; color: var(--text); padding: 8px 14px; border-radius: 7px; cursor: pointer; font-weight: 600; }}
.switcher button.active {{ background: var(--accent); color: #FFFFFF; }}
.stage {{ position: relative; height: 340px; border-radius: 14px; overflow: hidden; border: 1px solid var(--border); background: {backdrop_css}; display: flex; flex-direction: column; justify-content: flex-end; box-shadow: 0 18px 42px rgba(0,0,0,0.35); }}
.desktop-icons {{ position: absolute; top: 20px; left: 20px; display: grid; gap: 14px; }}
.d-icon {{ width: 36px; height: 36px; border-radius: 8px; background: rgba(255,255,255,0.22); border: 1px solid rgba(255,255,255,0.35); }}
.max-window {{ position: absolute; inset: 0 0 48px 0; background: {"#1E222B" if is_dark else "#F9FAFC"}; display: none; flex-direction: column; border-bottom: 1px solid var(--border); }}
.stage.is-maximized .max-window {{ display: flex; }}
.win-bar {{ height: 32px; padding: 0 12px; display: flex; align-items: center; justify-content: space-between; border-bottom: 1px solid var(--border); font-size: 12px; color: var(--muted); }}
.win-body {{ flex: 1; padding: 24px; display: grid; gap: 10px; align-content: start; }}
.win-line {{ height: 12px; border-radius: 6px; background: var(--border); width: 62%; }}
.win-line.short {{ width: 38%; }}
.taskbar {{ position: relative; z-index: 2; height: 48px; display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; padding: 0 14px; color: #FFFFFF; transition: background 0.2s ease; }}
.taskbar.align-left {{ grid-template-columns: auto 1fr auto; }}
.taskbar.align-left .tb-left {{ order: 2; }}
.taskbar.align-left .tb-apps {{ order: 1; justify-self: start; }}
.taskbar.align-left .tb-tray {{ order: 3; }}
.taskbar.line-on {{ border-top: 1px solid rgba(255,255,255,0.28); }}
.taskbar.line-off {{ border-top: 1px solid transparent; }}
.tb-apps {{ display: flex; align-items: center; gap: 10px; justify-self: center; }}
.tb-start {{ width: 22px; height: 22px; border-radius: 4px; display: inline-block; }}
.tb-icon {{ width: 22px; height: 22px; border-radius: 5px; background: rgba(255,255,255,0.22); display: inline-flex; align-items: center; justify-content: center; font-size: 10px; position: relative; }}
.tb-icon.active::after {{ content: ""; position: absolute; bottom: -6px; width: 12px; height: 3px; border-radius: 2px; background: var(--accent); }}
.tb-pill {{ padding: 4px 10px; border-radius: 999px; background: rgba(255,255,255,0.18); font-size: 11px; }}
.tb-tray {{ justify-self: end; display: flex; gap: 12px; font-size: 12px; opacity: 0.92; }}
.cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; margin-top: 18px; }}
.card {{ background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; }}
.card h2 {{ margin: 0 0 8px; font-size: 15px; }}
.kv {{ display: grid; grid-template-columns: auto 1fr; gap: 4px 12px; font-size: 13px; }}
.kv dt {{ color: var(--muted); }}
.kv dd {{ margin: 0; font-family: ui-monospace, Consolas, monospace; word-break: break-all; }}
.details {{ margin-top: 18px; background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 18px; }}
table {{ width: 100%; border-collapse: collapse; margin: 8px 0 16px; font-size: 13px; }}
th, td {{ text-align: left; padding: 7px 10px; border-bottom: 1px solid var(--border); }}
th {{ color: var(--muted); font-weight: 600; }}
.notes {{ margin: 8px 0 0; padding-left: 18px; color: var(--muted); }}
.decision {{ padding: 10px 12px; border-radius: 8px; background: rgba(79,142,247,0.12); border: 1px solid rgba(79,142,247,0.3); }}
.badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 12px; background: var(--border); margin-right: 6px; }}
</style>
</head>
<body>
<main>
  <header>
    <div>
      <h1>{escape(title_text)}</h1>
      <p class="sub">
        <span class="badge">Path: {escape(str(plan.get("path")))}</span>
        <span class="badge">Host: {escape(str(plan.get("host") or "none"))}</span>
        <span class="badge">Alignment: {escape(alignment)}</span>
        <span class="badge">Plan ID: {escape(str(plan.get("planId") or ""))}</span>
      </p>
    </div>
    <div class="switcher" role="tablist" aria-label="Taskbar state">
      <button type="button" id="btn-desktop" class="active" data-state="desktop">Desktop</button>
      <button type="button" id="btn-maximized" data-state="maximized">Maximized</button>
    </div>
  </header>

  {decision_html}

  <section class="stage" id="stage" data-active-state="desktop">
    <div class="desktop-icons" aria-hidden="true">
      <div class="d-icon"></div>
      <div class="d-icon"></div>
      <div class="d-icon"></div>
    </div>
    <div class="max-window" aria-label="Maximized application window">
      <div class="win-bar"><span>Maximized Window</span><span>_ [] X</span></div>
      <div class="win-body">
        <div class="win-line"></div>
        <div class="win-line short"></div>
        <div class="win-line"></div>
      </div>
    </div>
    {render_stage_bar(desktop_vis, "live-bar")}
  </section>

  <section class="cards">
    <article class="card" id="state-desktop">
      <h2>Desktop state</h2>
      <dl class="kv">
        <dt>Material</dt><dd>{escape(str(desktop_vis["material"]))}</dd>
        <dt>Tint</dt><dd>{escape(str(desktop_vis["tint"]))}</dd>
        <dt>Opacity</dt><dd>{desktop_vis["opacityPct"]}%</dd>
        <dt>Accent line</dt><dd>{escape(str(desktop_vis["lineLabel"]))}</dd>
        <dt>Alignment</dt><dd>{escape(alignment)}</dd>
      </dl>
    </article>
    <article class="card" id="state-maximized">
      <h2>Maximized state</h2>
      <dl class="kv">
        <dt>Material</dt><dd>{escape(str(max_vis["material"]))}</dd>
        <dt>Tint</dt><dd>{escape(str(max_vis["tint"]))}</dd>
        <dt>Opacity</dt><dd>{max_vis["opacityPct"]}%</dd>
        <dt>Accent line</dt><dd>{escape(str(max_vis["lineLabel"]))}</dd>
        <dt>Alignment</dt><dd>{escape(alignment)}</dd>
      </dl>
    </article>
  </section>

  <section class="details">
    <h3>Windows settings ({escape(str((plan.get("windows") or {}).get("preset") or "keep"))})</h3>
    <table>
      <thead><tr><th>Registry Key</th><th>Value</th><th>From</th><th>To</th></tr></thead>
      <tbody>{reg_rows}</tbody>
    </table>
    {ttb_section}
    {wh_section}
    <h3>Notes</h3>
    <ul class="notes">{notes_html or "<li>Plan only. Nothing has been written.</li>"}</ul>
  </section>
</main>
<script>
const STATES = {states_json};
const stage = document.getElementById("stage");
const bar = document.getElementById("live-bar");
const buttons = document.querySelectorAll(".switcher button");
function setState(name) {{
  const vis = STATES[name] || STATES.desktop;
  stage.dataset.activeState = name;
  stage.classList.toggle("is-maximized", name === "maximized");
  bar.style.background = vis.background;
  bar.style.backdropFilter = "blur(" + vis.blurPx + "px)";
  bar.style.webkitBackdropFilter = "blur(" + vis.blurPx + "px)";
  bar.classList.toggle("line-on", !!vis.showLine);
  bar.classList.toggle("line-off", !vis.showLine);
  buttons.forEach(function (btn) {{
    btn.classList.toggle("active", btn.dataset.state === name);
  }});
}}
buttons.forEach(function (btn) {{
  btn.addEventListener("click", function () {{ setState(btn.dataset.state); }});
}});
</script>
</body>
</html>
"""


def load_state(path: Path) -> dict:
    if not path.exists():
        return {"version": 1, "planId": None, "registry": [], "translucentTB": None, "windhawk": [], "hostPaths": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("version") != 1:
        raise ValueError(f"unsupported state file {path}")
    data.setdefault("planId", None)
    data.setdefault("registry", [])
    data.setdefault("translucentTB", None)
    data.setdefault("windhawk", [])
    data.setdefault("hostPaths", {})
    return data


def write_state(path: Path, state: dict) -> None:
    empty = not state.get("registry") and not state.get("translucentTB") and not state.get("windhawk")
    if empty:
        if path.exists():
            path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def _remember_reg(bucket: list[dict], hive: str, path: str, name: str, kind: str, existed: bool, value) -> None:
    for item in bucket:
        if item["hive"] == hive and item["path"] == path and item["name"] == name:
            return
    bucket.append({
        "hive": hive,
        "path": path,
        "name": name,
        "kind": kind,
        "existed": existed,
        "value": _serialize_reg_value(kind, value),
    })


def _write_reg(reg, hive: str, path: str, name: str, kind: str, value) -> None:
    if kind == "dword":
        reg.write_dword(hive, path, name, int(value))
    elif kind == "binary":
        raw = bytes.fromhex(value) if isinstance(value, str) else bytes(value)
        reg.write_binary(hive, path, name, raw)
    else:
        reg.write_string(hive, path, name, str(value))


def _has_unresolved_conflict(plan: dict, found_live: dict | None) -> str | None:
    target_host = plan.get("host")
    if not target_host:
        return None
    conflict = plan.get("conflict") or {}
    if conflict.get("detected") and not conflict.get("resolved"):
        return "Plan has an unresolved host conflict between TranslucentTB and Windhawk Taskbar Styler."
    if found_live is None:
        return None
    ttb_active = bool(found_live["translucentTB"]["active"])
    wh_enabled = bool(found_live["windhawk"]["stylerEnabled"])
    resolved = bool(conflict.get("resolved") and conflict.get("detected"))
    if ttb_active and wh_enabled and not resolved:
        return "Both TranslucentTB and Windhawk Taskbar Styler are active. Answer the host question before applying."
    if target_host == "translucenttb" and wh_enabled and not resolved:
        return "Windhawk Taskbar Styler is enabled. Answer the host question before writing TranslucentTB."
    if target_host == "windhawk" and ttb_active and not resolved:
        return "TranslucentTB is active. Answer the host question before writing Windhawk."
    return None


def apply_plan(
    plan: dict,
    reg,
    state_path: Path,
    yes: bool,
    found_live: dict | None = None,
) -> tuple[int, dict]:
    if not yes:
        return 2, {
            "ok": False,
            "action": "apply",
            "applied": False,
            "reason": "apply waits for an explicit user yes. Pass --yes only after confirming the plan.",
        }

    conflict_reason = _has_unresolved_conflict(plan, found_live)
    if conflict_reason:
        return 2, {
            "ok": False,
            "action": "apply",
            "applied": False,
            "reason": conflict_reason,
        }

    state = load_state(state_path)
    state["planId"] = plan.get("planId")

    applied_reg = []
    for change in (plan.get("windows") or {}).get("changes", []):
        hive, path, name, kind = change["hive"], change["path"], change["name"], change["kind"]
        current = reg.read_value(hive, path, name)
        _remember_reg(state["registry"], hive, path, name, kind, current is not None, current)
        _write_reg(reg, hive, path, name, kind, change["to"])
        applied_reg.append(f"{hive}\\{path}\\{name}")

    target_host = plan.get("host")
    applied_ttb = None
    applied_wh = []
    errors = []

    if target_host == "translucenttb" and plan.get("translucentTB") and plan["translucentTB"].get("status") == "change":
        ttb_info = plan["translucentTB"]
        settings_path = Path(ttb_info["settingsPath"])
        existed = settings_path.is_file()
        previous_text = settings_path.read_text(encoding="utf-8-sig") if existed else None
        existing_obj = hosts.read_ttb_settings(settings_path) if existed else None
        merged = ttb_info["merged"]
        hosts.validate_ttb_settings(merged)
        if state.get("translucentTB") is None:
            previous_owned = {}
            if isinstance(existing_obj, dict):
                for section in ("desktop_appearance", "maximized_window_appearance"):
                    if section in existing_obj:
                        previous_owned[section] = existing_obj[section]
            state["translucentTB"] = {
                "path": str(settings_path),
                "existed": existed,
                "previousText": previous_text,
                "previousOwned": previous_owned,
            }
        state["hostPaths"]["translucentTB"] = str(settings_path)
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        settings_path.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
        applied_ttb = str(settings_path)

    elif target_host == "windhawk" and plan.get("windhawk") and plan["windhawk"].get("status") == "change":
        wh_info = plan["windhawk"]
        state["hostPaths"]["windhawkMod"] = wh_info.get("mod")
        for change in wh_info.get("changes", []):
            hive, path, name, kind = change["hive"], change["path"], change["name"], change["kind"]
            try:
                current = reg.read_value(hive, path, name)
                _remember_reg(state["windhawk"], hive, path, name, kind, current is not None, current)
                _write_reg(reg, hive, path, name, kind, change["to"])
                applied_wh.append(name)
            except PermissionError:
                errors.append(f"{hive}\\{path}\\{name}")

    write_state(state_path, state)
    if isinstance(reg, WindowsRegistry):
        broadcast_settings_change()

    notes = list(plan.get("notes") or [])
    if errors:
        notes.append("Windhawk registry writes need an elevated terminal.")
    return (2 if errors else 0), {
        "ok": not errors,
        "action": "apply",
        "applied": not errors,
        "planId": plan.get("planId"),
        "state": str(state_path),
        "appliedRegistry": applied_reg,
        "appliedTranslucentTB": applied_ttb,
        "appliedWindhawk": applied_wh,
        "errors": errors,
        "notes": notes,
    }


def _restore_reg_entries(reg, entries: list[dict]) -> list[str]:
    restored = []
    for item in entries:
        hive, path, name, kind = item["hive"], item["path"], item["name"], item["kind"]
        if item.get("existed"):
            _write_reg(reg, hive, path, name, kind, item["value"])
        elif reg.exists(hive, path):
            try:
                reg.delete_value(hive, path, name)
            except (FileNotFoundError, OSError):
                pass
        restored.append(f"{hive}\\{path}\\{name}")
    return restored


def restore_state(state_path: Path, reg) -> tuple[int, dict]:
    if not state_path.exists():
        return 2, {"ok": False, "action": "restore", "reason": f"state file does not exist: {state_path}"}
    state = load_state(state_path)
    restored_reg = _restore_reg_entries(reg, state.get("registry") or [])
    restored_ttb = None
    ttb_saved = state.get("translucentTB")
    if ttb_saved:
        target = Path(ttb_saved["path"])
        if ttb_saved.get("existed"):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(ttb_saved.get("previousText") or "{}", encoding="utf-8")
        elif target.is_file():
            target.unlink()
        restored_ttb = str(target)

    restored_wh = _restore_reg_entries(reg, state.get("windhawk") or [])

    state["registry"] = []
    state["translucentTB"] = None
    state["windhawk"] = []
    write_state(state_path, state)
    if isinstance(reg, WindowsRegistry):
        broadcast_settings_change()

    return 0, {
        "ok": True,
        "action": "restore",
        "restored": {
            "registry": restored_reg,
            "translucentTB": restored_ttb,
            "windhawk": restored_wh,
        },
    }


def _path_dirs() -> list[Path]:
    return [Path(item) for item in os.environ.get("PATH", "").split(os.pathsep) if item]


def _app_root() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    return Path(local) / "windows-theme-creator" if local else Path.cwd() / "windows-theme-creator"


def _resolve_output_file(output: str, default_name: str) -> Path:
    target = Path(output)
    if target.suffix.lower() in (".json", ".html"):
        return target
    return target / default_name


def dispatch(args, reg=None, found_override: dict | None = None) -> tuple[int, dict]:
    cmd = args.command

    if cmd == "download":
        return 0, hosts.download(args.product, Path(args.output))

    if cmd == "install":
        if not args.yes:
            return 2, {
                "ok": False,
                "action": "install",
                "reason": "install waits for an explicit user yes. Pass --yes only after confirming.",
            }
        archive = Path(args.file) if args.file else None
        if archive is None:
            saved = hosts.download(args.product, _app_root() / "downloads")
            archive = Path(saved["path"])
        if args.product == "translucenttb":
            dest = Path(args.dest) if args.dest else (_app_root() / "TranslucentTB")
            return 0, hosts.install_translucenttb(archive, dest, launch=bool(args.launch))
        return 0, hosts.install_windhawk(archive)

    if cmd == "preview":
        plan_doc = json.loads(Path(args.plan).read_text(encoding="utf-8"))
        html = render_preview_html(plan_doc, wallpaper_override=args.wallpaper)
        dest = _resolve_output_file(args.output, "index.html")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(html, encoding="utf-8")
        return 0, {"ok": True, "action": "preview", "preview": str(dest), "planId": plan_doc.get("planId")}

    if cmd == "apply":
        active_reg = reg if reg is not None else live_registry(require_windows=True)
        plan_doc = json.loads(Path(args.plan).read_text(encoding="utf-8"))
        found_live = found_override if found_override is not None else hosts.detect(active_reg, path_dirs=_path_dirs())
        state_path = Path(args.state) if args.state else default_state_path()
        return apply_plan(plan_doc, active_reg, state_path, yes=bool(args.yes), found_live=found_live)

    if cmd == "restore":
        active_reg = reg if reg is not None else live_registry(require_windows=True)
        state_path = Path(args.state) if args.state else default_state_path()
        return restore_state(state_path, active_reg)

    active_reg = reg if reg is not None else live_registry(require_windows=False)
    extra_roots = [Path(item) for item in (getattr(args, "root", None) or [])]
    found = (
        found_override
        if found_override is not None
        else hosts.detect(active_reg, roots=hosts.default_roots() + extra_roots, path_dirs=_path_dirs())
    )

    if cmd == "status":
        return 0, {
            "ok": True,
            "action": "status",
            "windows": taskbar_snapshot(active_reg),
            "found": found,
        }

    if cmd == "propose":
        return 0, hosts.proposal(
            found,
            theme=args.theme,
            path=args.path,
            host=args.host,
            color=args.color,
            copy_path=args.copy,
            ask_buttons=bool(args.buttons),
        )

    if cmd == "plan":
        plan_doc = build_plan(
            active_reg,
            found,
            path=args.path,
            preset=args.preset,
            windows_preset=args.windows_preset,
            host=args.host,
            theme=args.theme,
            mode=args.mode,
            color=args.color,
            copy_path=args.copy,
            wallpaper=args.wallpaper,
            search=args.search,
            widgets=args.widgets,
            task_view=args.task_view,
        )
        if args.output:
            dest = _resolve_output_file(args.output, "plan.json")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps(plan_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            plan_doc["planFile"] = str(dest)
        return 0, plan_doc

    raise ValueError(f"unknown command {cmd!r}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Plan, preview, apply, and restore Windows taskbar styling.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_propose = sub.add_parser("propose", help="Detect taskbar hosts and emit the ordered question list.")
    p_propose.add_argument("--theme", help="Path to a theme.json design profile.")
    p_propose.add_argument("--root", action="append", default=[], help="Extra folder to scan for hosts.")
    p_propose.add_argument("--path", choices=("two-layers", "translucenttb", "windows-settings", "agent"))
    p_propose.add_argument("--host", choices=("translucenttb", "windhawk"))
    p_propose.add_argument("--color", help="Explicit #RRGGBB tint when no design profile is given.")
    p_propose.add_argument("--copy", help="Explicit TranslucentTB settings.json path when multiple copies exist.")
    p_propose.add_argument("--buttons", action="store_true", help="Include the taskbar buttons visibility question.")

    p_plan = sub.add_parser("plan", help="Write a plan.json without modifying Windows or host settings.")
    p_plan.add_argument("--path", required=True, choices=("two-layers", "translucenttb", "windows-settings", "agent"))
    p_plan.add_argument("--preset", help="Preset id for the active path/host (or Windhawk theme name / keep).")
    p_plan.add_argument("--windows-preset", choices=("accent-bar", "accent-left", "accent-center", "keep"))
    p_plan.add_argument("--host", choices=("translucenttb", "windhawk"))
    p_plan.add_argument("--theme", help="Path to a theme.json design profile.")
    p_plan.add_argument("--mode", default="preferred", choices=("preferred", "dark", "light"))
    p_plan.add_argument("--color", help="Explicit #RRGGBB tint when no design profile is given.")
    p_plan.add_argument("--copy", help="Explicit TranslucentTB settings.json path.")
    p_plan.add_argument("--root", action="append", default=[], help="Extra folder to scan for hosts.")
    p_plan.add_argument("--wallpaper", help="Optional local wallpaper image path for preview.")
    p_plan.add_argument("--search", choices=("keep", "hide", "icon", "box", "icon-label"))
    p_plan.add_argument("--widgets", choices=("keep", "show", "hide"))
    p_plan.add_argument("--task-view", dest="task_view", choices=("keep", "show", "hide"))
    p_plan.add_argument("--output", help="Output folder (writes plan.json) or explicit .json path.")

    p_preview = sub.add_parser("preview", help="Render an offline HTML preview (Desktop and Maximized states) from a plan.")
    p_preview.add_argument("--plan", required=True, help="Path to plan.json.")
    p_preview.add_argument("--output", required=True, help="Output folder (writes index.html) or explicit .html path.")
    p_preview.add_argument("--wallpaper", help="Optional wallpaper image override.")

    p_apply = sub.add_parser("apply", help="Apply a confirmed plan.json on Windows.")
    p_apply.add_argument("--plan", required=True, help="Path to plan.json.")
    p_apply.add_argument("--yes", action="store_true", help="Confirm explicit user agreement before writing.")
    p_apply.add_argument("--state", help="Path to the state JSON file for restore.")

    p_restore = sub.add_parser("restore", help="Restore previous taskbar and host settings from a state file.")
    p_restore.add_argument("--state", required=True, help="Path to the state JSON file.")

    p_status = sub.add_parser("status", help="Inspect current taskbar settings and installed hosts.")
    p_status.add_argument("--root", action="append", default=[], help="Extra folder to scan for hosts.")

    p_dl = sub.add_parser("download", help="Download and verify an official GitHub release asset.")
    p_dl.add_argument("product", choices=("translucenttb", "windhawk"))
    p_dl.add_argument("--output", required=True, help="Directory to store the verified download and sidecar.")

    p_inst = sub.add_parser("install", help="Install a verified official release after explicit user agreement.")
    p_inst.add_argument("product", choices=("translucenttb", "windhawk"))
    p_inst.add_argument("--yes", action="store_true", help="Confirm explicit user agreement before installing.")
    p_inst.add_argument("--file", help="Path to a previously downloaded asset with its .source.json sidecar.")
    p_inst.add_argument("--dest", help="Extraction folder for TranslucentTB portable.")
    p_inst.add_argument("--launch", action="store_true", help="Start TranslucentTB after extraction (only when agreed).")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        code, document = dispatch(args)
    except (ValueError, RuntimeError, FileNotFoundError, json.JSONDecodeError) as exc:
        emit({"ok": False, "action": args.command, "error": str(exc)})
        return 2
    emit(document)
    return code


if __name__ == "__main__":
    sys.exit(main())
