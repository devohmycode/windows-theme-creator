# -*- coding: utf-8 -*-
"""Where the skill, the user's icons and the user's own skill data live.

Icons folder (the "root": it holds _source/series.json, one folder per style, _source/...), in order:
  1. an explicit --root;
  2. --scope project: <current folder>/Icons; --scope global: <Pictures>/Icons;
  3. the ICON_CREATOR_ROOT environment variable;
  4. the current folder, when it holds _source/series.json;
  5. <current folder>/Icons, when it holds _source/series.json (an icons folder inside a project);
  6. <Pictures>/Icons, the global folder (no administrator rights needed).

User data shared by every icons folder (settings, logo connectors, themes, lessons learned):
%APPDATA%/icon-creator. Downloads cache: %LOCALAPPDATA%/icon-creator/cache. Both survive an update
of the skill, which replaces the skill's own folder.
"""
from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPTS_DIR.parent
SKILLS_DIR = SKILL_DIR.parent
ROOT_ENV = "ICON_CREATOR_ROOT"
PROJECT_DIR = "Icons"
MARKER = Path("_source") / "series.json"
FOLDERID_PICTURES = "{33E28130-4E1E-4676-835A-98395C3BC3BB}"
DEFAULT_SETTINGS = {"downloads": "ask"}


def known_folder(guid: str) -> Path | None:
    """A Windows known folder (it may have been moved to another drive), or None."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8)]

    u = uuid.UUID(guid)
    g = GUID(u.fields[0], u.fields[1], u.fields[2], (ctypes.c_ubyte * 8)(*u.bytes[8:]))
    out = ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(out)) != 0:
        return None
    try:
        return Path(out.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(out)


def pictures_dir() -> Path:
    return known_folder(FOLDERID_PICTURES) or Path.home() / "Pictures"


def global_root() -> Path:
    return pictures_dir() / PROJECT_DIR


def project_root(start: Path | None = None) -> Path:
    return Path(start or Path.cwd()).resolve() / PROJECT_DIR


def is_root(path: Path) -> bool:
    return (Path(path) / MARKER).is_file()


def resolve_root(explicit: str | Path | None = None, scope: str | None = None,
                 start: Path | None = None) -> Path:
    """The icons folder to work in (see the module docstring). It may not exist yet."""
    if explicit:
        return Path(explicit).expanduser().resolve()
    if scope == "project":
        return project_root(start)
    if scope == "global":
        return global_root()
    env = os.environ.get(ROOT_ENV)
    if env:
        return Path(env).expanduser().resolve()
    here = Path(start or Path.cwd()).resolve()
    for candidate in (here, here / PROJECT_DIR):
        if is_root(candidate):
            return candidate
    return global_root()


def describe_root(path: Path) -> str:
    path = Path(path).resolve()
    if path == global_root().resolve():
        kind = "global"
    elif path.name == PROJECT_DIR:
        kind = "project"
    else:
        kind = "custom"
    return f"{path} ({kind}{'' if is_root(path) else ', no series yet'})"


_current: Path | None = None


def set_root(path: str | Path) -> Path:
    """Fixes the icons folder for the modules that read it (styles, imports) during this run."""
    global _current
    _current = Path(path).resolve()
    return _current


def root() -> Path:
    return _current or resolve_root()


def _appdata(var: str, fallback: str) -> Path:
    base = os.environ.get(var)
    return Path(base) if base else Path.home() / fallback


def user_dir(create: bool = True) -> Path:
    path = _appdata("APPDATA", "AppData/Roaming") / "icon-creator"
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def cache_dir(create: bool = True) -> Path:
    path = _appdata("LOCALAPPDATA", "AppData/Local") / "icon-creator" / "cache"
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def settings() -> dict:
    f = user_dir(create=False) / "settings.json"
    data = dict(DEFAULT_SETTINGS)
    if f.is_file():
        data.update(json.loads(f.read_text(encoding="utf-8")))
    return data


def save_settings(values: dict) -> Path:
    f = user_dir() / "settings.json"
    data = settings()
    data.update(values)
    f.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return f


if __name__ == "__main__":
    print(f"Skill:        {SKILL_DIR}")
    print(f"Icons folder: {describe_root(resolve_root())}")
    print(f"Global:       {global_root()}")
    print(f"User data:    {user_dir(create=False)}")
    print(f"Settings:     {json.dumps(settings())}")
