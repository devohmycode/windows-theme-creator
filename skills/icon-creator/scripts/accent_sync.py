# -*- coding: utf-8 -*-
"""Keeps the accent style in the Windows accent color.

An .ico file is a fixed picture: Windows never recolors it, so icons cannot follow the accent by
themselves. This script rebuilds the folders of the accent styles (<root>/<style>/<Name>.ico, every
icon of series.json) whenever the accent color changes, then asks File Explorer to redraw its icons. The
folders, shortcuts and file types that use those icons keep their paths and change with them.

    python accent_sync.py                 rebuild now if the accent changed since the last build
    python accent_sync.py --force         rebuild now whatever the accent
    python accent_sync.py --status        the current accent and the one the icons were built in
    python accent_sync.py --watch         stay running: rebuild a few seconds after each change
    python accent_sync.py --install       start --watch at every logon (a shortcut in the Startup
                                          folder, running pythonw: no window); --uninstall removes it

Common option: --root <icons folder> (default: the current folder). The last build is recorded in
_source/accent_state.json; --watch writes what it does to _source/accent_sync.log.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

STYLES = ("accent",)     # the styles drawn in the accent color, one folder each
DWM_KEY = r"Software\Microsoft\Windows\DWM"
SETTLE = 3.0          # seconds without a new change before rebuilding (Settings writes several values)
WORKERS = 4           # icons built at once (each one already renders its sizes in parallel)
SHORTCUT = "Icon accent sync.lnk"
MUTEX = "Local\\icon-creator-accent-sync"


def resolve_root(explicit: str | None) -> Path:
    try:
        import paths      # the published skill: --root, scopes, ICON_CREATOR_ROOT
    except ImportError:
        return Path(explicit or Path.cwd()).resolve()
    return paths.set_root(paths.resolve_root(explicit))


def current_accent() -> str | None:
    import styles_captiva
    styles_captiva._art.pop("accent", None)      # read the registry again, not the cached value
    accent = styles_captiva.windows_accent("")
    return accent or None


def state_file(root: Path) -> Path:
    return root / "_source" / "accent_state.json"


def built_accent(root: Path) -> str | None:
    f = state_file(root)
    return json.loads(f.read_text(encoding="utf-8")).get("accent") if f.is_file() else None


def refresh_explorer() -> None:
    """Tells the shell that icons changed (SHCNE_ASSOCCHANGED) and refreshes its icon cache."""
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    subprocess.run(["ie4uinit.exe", "-show"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def rebuild(root: Path, log=print) -> int:
    """Rebuilds every icon of the series in the accent styles; returns the number of failures."""
    import folder_icons as fi
    accent = current_accent()
    if accent is None:
        log("No accent color in the registry: nothing to do.")
        return 1
    series = fi.load_series(root)
    sizes = series.get("sizes", list(fi.FOLDER_SIZES))
    icons = series.get("icons", {})
    jobs = [(style, name) for style in STYLES for name in icons]
    log(f"Accent {accent}: rebuilding {len(icons)} icons in {', '.join(str(root / s) for s in STYLES)}")
    start, failed = time.monotonic(), []

    def one(job):
        style, name = job
        try:
            fi.build_icon(root, name, style, icons[name], sizes, root / style, preview=False)
        except BaseException as e:      # sys.exit from the engine included: report, go on
            return job, str(e) or e.__class__.__name__
        return job, None

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for f in as_completed([ex.submit(one, j) for j in jobs]):
            (style, name), error = f.result()
            if error:
                failed.append(f"{style}/{name}")
                log(f"  {style}/{name}: {error}")
    state_file(root).write_text(json.dumps({
        "accent": accent, "built": datetime.now().isoformat(timespec="seconds"), "styles": list(STYLES),
        "icons": len(jobs) - len(failed), "failed": failed}, indent=2) + "\n", encoding="utf-8")
    refresh_explorer()
    log(f"Done in {time.monotonic() - start:.0f} s: {len(jobs) - len(failed)} built, {len(failed)} failed.")
    return len(failed)


def sync(root: Path, force: bool, log=print) -> int:
    accent, built = current_accent(), built_accent(root)
    if not force and accent and accent == built:
        log(f"Icons already in the accent color ({accent}).")
        return 0
    return rebuild(root, log)


def watch(root: Path) -> None:
    """Waits for changes of the DWM key (RegNotifyChangeKeyValue), lets them settle, rebuilds when
    the accent differs from the one the icons were built in."""
    kernel32, advapi32 = ctypes.windll.kernel32, ctypes.windll.advapi32
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    mutex = kernel32.CreateMutexW(None, False, MUTEX)
    if kernel32.GetLastError() == 183:          # ERROR_ALREADY_EXISTS
        sys.exit("accent_sync --watch is already running.")
    log_path = root / "_source" / "accent_sync.log"

    def log(message):
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {message}"
        print(line, flush=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    HKCU, KEY_NOTIFY, KEY_READ = wintypes.HKEY(0x80000001), 0x0010, 0x20019
    REG_NOTIFY_CHANGE_LAST_SET = 0x4
    key = wintypes.HKEY()
    if advapi32.RegOpenKeyExW(HKCU, DWM_KEY, 0, KEY_NOTIFY | KEY_READ, ctypes.byref(key)):
        sys.exit(f"Cannot open HKCU\\{DWM_KEY}")
    kernel32.CreateEventW.restype = wintypes.HANDLE
    event = kernel32.CreateEventW(None, False, False, None)

    def arm():
        advapi32.RegNotifyChangeKeyValue(key, False, REG_NOTIFY_CHANGE_LAST_SET, wintypes.HANDLE(event), True)

    def changed(timeout_ms):
        return kernel32.WaitForSingleObject(wintypes.HANDLE(event), timeout_ms) == 0

    log(f"Watching the accent color for {root} (now {current_accent()}, icons built in {built_accent(root)})")
    sync(root, False, log)       # the accent may have changed while nothing was watching
    try:
        while True:
            arm()
            while not changed(1000):     # a timeout keeps Ctrl+C working
                pass
            arm()
            while changed(int(SETTLE * 1000)):   # wait for the burst of writes to end
                arm()
            if current_accent() != built_accent(root):
                sync(root, False, log)
    except KeyboardInterrupt:
        log("Stopped.")
    finally:
        advapi32.RegCloseKey(key)
        kernel32.CloseHandle(wintypes.HANDLE(event))
        kernel32.CloseHandle(wintypes.HANDLE(mutex))


def startup_shortcut() -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / SHORTCUT


def install(root: Path) -> None:
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    target = pythonw if pythonw.exists() else Path(sys.executable)
    lnk = startup_shortcut()
    args = f'"{Path(__file__).resolve()}" --watch --root "{root}"'
    ps = (f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}'); "
          f"$s.TargetPath = '{target}'; $s.Arguments = '{args}'; "
          f"$s.WorkingDirectory = '{root}'; $s.WindowStyle = 7; "
          f"$s.Description = 'Rebuilds the accent icons when the Windows accent color changes'; $s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    print(f"Installed: {lnk}\n  runs {target} {args} at every logon. Start it now without logging off:\n"
          f"  start \"\" \"{target}\" {args}")


def uninstall() -> None:
    lnk = startup_shortcut()
    if lnk.exists():
        lnk.unlink()
        print(f"Removed {lnk}. A watcher already running stops at logoff (or end pythonw.exe).")
    else:
        print("Not installed.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", help="icons folder (default: the current folder)")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--force", action="store_true", help="rebuild whatever the accent")
    mode.add_argument("--status", action="store_true", help="show the current and built accents")
    mode.add_argument("--watch", action="store_true", help="rebuild after each accent change")
    mode.add_argument("--install", action="store_true", help="start --watch at every logon")
    mode.add_argument("--uninstall", action="store_true", help="remove the logon shortcut")
    a = ap.parse_args()
    root = resolve_root(a.root)
    if a.uninstall:
        return uninstall()
    if not (root / "_source" / "series.json").is_file():
        sys.exit(f"No series in {root} (_source/series.json): give --root.")
    if a.status:
        print(f"Accent now: {current_accent()}   icons built in: {built_accent(root)}   "
              f"logon watcher: {'installed' if startup_shortcut().exists() else 'not installed'}")
        return
    if a.install:
        return install(root)
    if a.watch:
        return watch(root)
    sys.exit(1 if sync(root, a.force) else 0)


if __name__ == "__main__":
    main()
