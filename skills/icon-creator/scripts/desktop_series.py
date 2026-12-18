"""Preview desktop icon sets and apply them to exact per-user paths."""
from __future__ import annotations

import argparse
import json
import ctypes
from pathlib import Path
import subprocess
import tempfile
import time

from paths import known_folder, resolve_root

HERE = Path(__file__).resolve().parent
DESKTOP = "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}"
ALIASES = {"jeux": "Games", "musique": "Music", "projets": "Projects",
           "images": "Pictures", "vid\u00e9os": "Videos", "t\u00e9l\u00e9chargements": "Downloads",
           "googlechrome": "Chrome", "microsoftedge": "Edge", "visualstudiocode": "VSCode"}


def read(path, default):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def ps(script, *args):
    run = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", HERE / script, *args],
                         capture_output=True, encoding="utf-8", errors="replace",
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if run.returncode:
        raise RuntimeError(run.stderr.strip() or run.stdout.strip())
    return json.loads(run.stdout)


def key(label):
    return "".join(c for c in label.casefold() if c.isalnum())


def suggest(item, names, prior=None):
    if item["blocked"]:
        return None
    if prior:
        return prior["icon"] if prior["icon"] in names else None
    path = Path(item["target"])
    label = path.stem if item["kind"] == "program" else path.name
    hits = set()
    for candidate in (label, item.get("exe")):
        if candidate:
            token = key(candidate)
            exact = {name for name in names if key(name) == token}
            hits.update(exact or {name for name in names if name == ALIASES.get(token)})
    return next(iter(hits)) if len(hits) == 1 else None


def styles(root):
    return sorted(p.name for p in root.iterdir() if not p.name.startswith((".", "_"))
                  and p.is_dir() and any(p.glob("*.ico")))


def catalog(root, style):
    if not style or Path(style).name != style or style.startswith((".", "_")):
        raise ValueError("Invalid style")
    return {p.stem: p for p in (root / style).glob("*.ico") if p.is_file()}


def assignments(root):
    state = read(root / "_source/assignments.json", {})
    return {Path(a["target"]): a for a in state.get("assignments", [])
            if a["kind"] in ("program", "folder")}


def request(item, icon=None):
    return dict(kind=item["kind"], target=item["target"], desktopSeries=True,
                **({"icon": str(icon)} if icon else {}))


def batch(root, items, remove=False, dry=True):
    if not items:
        return []
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "items.json"
        save(path, items)
        def execute():
            return ps("apply_icons.ps1", "remove" if remove else "apply", "-IconsDir", root,
                      "-Batch", path, "-Json", *(["-WhatIf"] if dry else []))
        if dry:
            return execute()
        import msvcrt
        with (root / "_source/desktop_series.lock").open("a+b") as lock:
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            return execute()


def planned(items, results):
    return [item for item, result in zip(items, results, strict=True) if result["status"] == "planned"]


def describe(results):
    lines = []
    for r in results:
        details = [c.get("error") or c.get("detail") for c in r.get("changes", [])]
        info = r.get("error") or " ".join(filter(None, details)) or r["status"]
        lines.append(f'{Path(r["target"]).name}  ·  {r.get("icon") or ""}  ·  {info}')
    return "\n".join(lines)


def links(desktop):
    # A missing desktop must never reset the baseline.
    return {p.name.casefold(): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in desktop.iterdir() if p.suffix.lower() == ".lnk" and p.is_file()}


def additions(previous, first, second):
    return {name for name in second if name not in previous and first.get(name) == second[name]}


def sync_once(root, style, desktop, new, active=lambda: True):
    icons = catalog(root, style)
    prior = assignments(root)
    items = []
    for row in ps("desktop_scan.ps1"):
        path = Path(row["target"])
        if (row["kind"] != "program" or path.parent != desktop or path.name.casefold() not in new
                or path in prior):
            continue
        name = suggest(row, icons)
        if name:
            items.append(request(row, icons[name]))
    preview = batch(root, items)
    ready = planned(items, preview)
    if not active():
        return []
    return batch(root, ready, dry=False) + [r for r in preview if r["status"] == "failed"]


def running(config):
    settings = read(config, {})
    if not settings.get("pid"):
        return {}
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle = kernel.OpenProcess(0x100000, False, settings["pid"])
    if not handle:
        return {}
    try:
        return settings if kernel.WaitForSingleObject(ctypes.c_void_p(handle), 0) == 258 else {}
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))


def watch(root, token):
    config = root / "_source/desktop_sync.json"
    log = root / "_source/desktop_sync.log"
    desktop = known_folder(DESKTOP)
    if desktop is None:
        raise RuntimeError("Desktop directory unavailable")
    first = {}
    seen = set(read(config, {}).get("seen", []))
    while True:
        settings = read(config, {})
        if settings.get("token") != token:
            return
        try:
            current = links(desktop)
            new = additions(seen, first, current)
            if new:
                results = sync_once(root, settings["style"], desktop, new,
                                    lambda: read(config, {}).get("token") == token)
                with log.open("a", encoding="utf-8") as f:
                    print(time.ctime(), sorted(new), describe(results) or "No automatic match", file=f)
            first = current
            seen = (seen & current.keys()) | new
        except Exception as exc:
            with log.open("a", encoding="utf-8") as f:
                print(time.ctime(), exc, file=f)
        time.sleep(4)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root")
    parser.add_argument("--style")
    parser.add_argument("--watch", metavar="TOKEN", help=argparse.SUPPRESS)
    parser.add_argument("--preview", type=Path, help="Write a local PNG without applying icons")
    args = parser.parse_args()
    root = resolve_root(args.root)
    series = read(root / "_source/series.json", {})
    if not series:
        parser.error("Choose an icon collection with --root")
    if args.watch:
        return watch(root, args.watch)
    from desktop_window import launch
    launch(root, args.style or series["style"], args.preview)


if __name__ == "__main__":
    main()
