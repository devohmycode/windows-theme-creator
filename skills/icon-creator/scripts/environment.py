# -*- coding: utf-8 -*-
"""What the user's Windows looks like, to judge icons where they will live.

    python environment.py [--root <icons folder>] [--json] [--no-save]
        Runs env_probe.ps1 (theme, accent, wallpapers per monitor, displays, desktop icon and
        pointer sizes), analyzes each screen's wallpaper (dominant colors; mean color and
        luminance of the left column where desktop icons sit, the picture laid out on the screen
        as its position mode says), writes <root>/_source/environment.json and prints a summary
        (--json: the whole result instead).

Library:
    load(root=None) -> dict        the saved environment.json, else a live probe (not saved)
    backgrounds(root=None) -> list  hex colors to judge icons on: the desktop icon area of each
                                    screen (primary first, near-duplicates merged), then File
                                    Explorer's background for the theme; ["#FFFFFF", "#191919"]
                                    when nothing is known
    accent(root=None) -> str | None  the Windows accent color
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ inside the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).resolve().parent
PROBE = HERE / "env_probe.ps1"
SAVED = Path("_source") / "environment.json"
EXPLORER_BG = {"dark": "#191919", "light": "#FFFFFF"}
FALLBACK = ["#FFFFFF", "#191919"]
CANVAS_WIDTH = 320       # screens are analyzed at this width: enough for mean colors, fast
CLUSTERS = 5
MERGE_DISTANCE = 0.03    # OKLab distance under which two backgrounds count as one
ICON_CELL_PADDING = 28   # desktop grid cell = icon + label margin (75 px for 48 px icons at 100 %)


# ── colors ─────────────────────────────────────────────────────────────────

from engine import luminance, oklab_rgb as oklab, pixels as _pixels  # noqa: E402


def hex_rgb(h: str) -> tuple:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_hex(rgb) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c))):02X}" for c in rgb)


def _dist(a, b) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def dominant_colors(im, k: int = CLUSTERS) -> list:
    """A few dominant colors, k-means in OKLab, deterministic (farthest-point seeds)."""
    small = im.copy()
    small.thumbnail((64, 64))
    pixels = _pixels(small)
    labs = [oklab(p) for p in pixels]
    n = len(labs)
    mean = tuple(sum(c[i] for c in labs) / n for i in range(3))
    centers = [min(labs, key=lambda c: _dist(c, mean))]
    while len(centers) < k:
        far = max(labs, key=lambda c: min(_dist(c, z) for z in centers))
        if min(_dist(far, z) for z in centers) < 1e-4:
            break
        centers.append(far)
    for _ in range(8):
        groups = [[] for _ in centers]
        for i, c in enumerate(labs):
            groups[min(range(len(centers)), key=lambda j: _dist(c, centers[j]))].append(i)
        centers = [tuple(sum(labs[i][d] for i in g) / len(g) for d in range(3)) if g else centers[j]
                   for j, g in enumerate(groups)]
    out = []
    for g in groups:
        if len(g) / n < 0.02:
            continue
        rgb = tuple(sum(pixels[i][d] for i in g) / len(g) for d in range(3))
        out.append({"color": rgb_hex(rgb), "share": round(len(g) / n, 3)})
    return sorted(out, key=lambda c: -c["share"])


# ── probe ──────────────────────────────────────────────────────────────────

def probe() -> dict:
    """Runs env_probe.ps1 and returns its JSON. Raises RuntimeError when it cannot."""
    exe = shutil.which("pwsh") or shutil.which("powershell")
    if not exe:
        raise RuntimeError("neither pwsh nor powershell was found")
    try:
        r = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                            "-File", str(PROBE)], capture_output=True, timeout=90)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"env_probe.ps1 failed: {e}") from e
    text = r.stdout.decode("utf-8", errors="replace").lstrip("\ufeff")
    if r.returncode != 0 or not text.strip():
        raise RuntimeError("env_probe.ps1 failed: " + r.stderr.decode("utf-8", errors="replace").strip()[-500:])
    return json.loads(text)


# ── wallpaper on screen ────────────────────────────────────────────────────

def _open(path: str, size_hint: tuple):
    from PIL import Image
    im = Image.open(path)
    full = im.size
    im.draft("RGB", size_hint)  # JPEG: decode at a reduced scale, much faster for 4K pictures
    return im.convert("RGB"), full


def render_screen(display: dict, wallpaper: dict | None, background: dict, virtual: tuple):
    """The screen as it looks, reduced to CANVAS_WIDTH, and the reduction factor."""
    from PIL import Image
    mx, my, mw, mh = display["x"], display["y"], display["width"], display["height"]
    f = max(1.0, mw / CANVAS_WIDTH)
    size = (max(1, round(mw / f)), max(1, round(mh / f)))
    bg = hex_rgb(background.get("color") or "#000000")
    canvas = Image.new("RGB", size, bg)
    path = wallpaper and wallpaper.get("path")
    if not path or not Path(path).is_file():
        return canvas, f, False
    mode = wallpaper.get("position") or "fill"
    tx, ty, tw, th = virtual if mode == "span" else (mx, my, mw, mh)
    im, (iw, ih) = _open(path, (max(1, round(tw / f)), max(1, round(th / f))))
    if mode in ("fill", "span"):
        sx = sy = max(tw / iw, th / ih)
    elif mode == "fit":
        sx = sy = min(tw / iw, th / ih)
    elif mode == "stretch":
        sx, sy = tw / iw, th / ih
    else:  # center, tile: native size
        sx = sy = 1.0
    pw, ph = max(1, round(iw * sx / f)), max(1, round(ih * sy / f))
    placed = im.resize((pw, ph), Image.LANCZOS)
    if mode == "tile":
        ox, oy = round((tx - mx) / f), round((ty - my) / f)
        for y in range(oy, size[1], ph):
            for x in range(ox, size[0], pw):
                canvas.paste(placed, (x, y))
    else:
        ox = tx + (tw - iw * sx) / 2
        oy = ty + (th - ih * sy) / 2
        canvas.paste(placed, (round((ox - mx) / f), round((oy - my) / f)))
    return canvas, f, True


def icon_area(display: dict, icon_size: int | None) -> dict:
    """The left column of the work area, where Windows lines up desktop icons."""
    scale = (display.get("scale") or 100) / 100
    cell = round(max(75, (icon_size or 48) + ICON_CELL_PADDING) * scale)
    work = display.get("workArea") or display
    return {"x": work["x"], "y": work["y"], "width": min(cell, work["width"]), "height": work["height"]}


def _match(display: dict, wallpapers: list) -> dict | None:
    for w in wallpapers:
        r = w.get("rect")
        if r and (r["x"], r["y"], r["width"], r["height"]) == (display["x"], display["y"],
                                                               display["width"], display["height"]):
            return w
    # The registry fallback has no rectangle: the same picture on every screen.
    unbound = [w for w in wallpapers if not w.get("rect")]
    return unbound[0] if unbound else None


def analyze(data: dict) -> dict:
    """Adds "screens" (per display: wallpaper, dominant colors, icon area) and "backgrounds"."""
    from PIL import ImageStat
    displays = data.get("displays") or []
    wallpapers = data.get("wallpapers") or []
    background = data.get("background") or {}
    if displays:
        x0 = min(d["x"] for d in displays)
        y0 = min(d["y"] for d in displays)
        virtual = (x0, y0, max(d["x"] + d["width"] for d in displays) - x0,
                   max(d["y"] + d["height"] for d in displays) - y0)
    screens = []
    for i, d in enumerate(sorted(displays, key=lambda d: (not d.get("primary"), d["x"], d["y"]))):
        w = _match(d, wallpapers)
        entry = {"display": d.get("device"), "primary": bool(d.get("primary")),
                 "rect": {k: d[k] for k in ("x", "y", "width", "height")}, "scale": d.get("scale"),
                 "wallpaper": w and w.get("path"), "position": w and w.get("position")}
        try:
            canvas, f, has_picture = render_screen(d, w, background, virtual)
        except Exception as e:  # an unreadable picture must not stop the probe
            entry["error"] = f"{type(e).__name__}: {e}"
            screens.append(entry)
            continue
        if not has_picture:
            entry["wallpaper"] = None
        entry["dominant"] = dominant_colors(canvas)
        area = icon_area(d, data.get("desktopIconSize"))
        box = (round((area["x"] - d["x"]) / f), round((area["y"] - d["y"]) / f),
               max(1, round((area["x"] - d["x"] + area["width"]) / f)),
               max(1, round((area["y"] - d["y"] + area["height"]) / f)))
        crop = canvas.crop(box)
        mean = ImageStat.Stat(crop).mean
        lums = sorted(luminance(p) for p in _pixels(crop))
        lum = luminance(mean)
        entry["iconArea"] = {"rect": area, "color": rgb_hex(mean), "luminance": round(lum, 3),
                             "luminanceRange": [round(lums[len(lums) // 10], 3),
                                                round(lums[len(lums) * 9 // 10], 3)],
                             "tone": "light" if lum > 0.18 else "dark"}
        screens.append(entry)
    data["screens"] = screens
    data["backgrounds"] = _backgrounds(data)
    return data


def collect() -> dict:
    data = analyze(probe())
    data["probedAt"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    return data


# ── library ────────────────────────────────────────────────────────────────

def _merge(colors: list) -> list:
    out, labs = [], []
    for c in colors:
        lab = oklab(hex_rgb(c))
        if all(_dist(lab, o) >= MERGE_DISTANCE for o in labs):
            out.append(c.upper())
            labs.append(lab)
    return out


def _backgrounds(data: dict) -> list:
    if not data:
        return list(FALLBACK)
    colors = [s["iconArea"]["color"] for s in data.get("screens") or [] if s.get("iconArea")]
    if not colors and (data.get("background") or {}).get("color") and \
            (data.get("background") or {}).get("type") == "solid":
        colors.append(data["background"]["color"])
    apps = (data.get("theme") or {}).get("apps")
    if apps in EXPLORER_BG:
        colors.append(EXPLORER_BG[apps])
    return _merge(colors) or list(FALLBACK)


def _root(root) -> Path:
    return paths.resolve_root(root) if root else paths.root()


def load(root=None) -> dict:
    """The saved environment of the icons folder, else a live probe (not saved); {} if neither."""
    f = _root(root) / SAVED
    if f.is_file():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    try:
        return collect()
    except Exception:  # no Windows, no PowerShell, no Pillow: nothing is known
        return {}


def backgrounds(root=None) -> list:
    data = load(root)
    return list(data.get("backgrounds") or _backgrounds(data))


def accent(root=None) -> str | None:
    return ((load(root).get("accent") or {}).get("color")) or None


def save(data: dict, root) -> Path:
    f = Path(root) / SAVED
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return f


def summary(data: dict) -> str:
    w = data.get("windows") or {}
    t = data.get("theme") or {}
    a = data.get("accent") or {}
    b = data.get("background") or {}
    lines = [f"{w.get('name')} {w.get('version') or ''} (build {w.get('build')}.{w.get('ubr')})".replace("  ", " "),
             f"Theme: apps {t.get('apps')}, system {t.get('system')}; accent {a.get('color')}"
             f"{' (automatic)' if a.get('automatic') else ''}; transparency {'on' if data.get('transparency') else 'off'}",
             f"Background: {b.get('type') or 'unknown'}, position {b.get('position')}, solid color {b.get('color')}"]
    for i, s in enumerate(data.get("screens") or [], 1):
        r = s["rect"]
        lines.append(f"Screen {i}{' (primary)' if s['primary'] else ''}: {r['width']}x{r['height']} at "
                     f"{r['x']},{r['y']}, {s.get('scale')} %; wallpaper {s.get('wallpaper') or 'none (solid color)'}")
        if s.get("error"):
            lines.append(f"  error: {s['error']}")
            continue
        lines.append("  dominant: " + ", ".join(f"{c['color']} {round(c['share'] * 100)} %" for c in s["dominant"]))
        ia = s["iconArea"]
        lines.append(f"  icon area ({ia['rect']['width']} px wide column): {ia['color']}, luminance "
                     f"{ia['luminance']} ({ia['tone']}; 10-90 % {ia['luminanceRange'][0]}-{ia['luminanceRange'][1]})")
    lines.append(f"Desktop icons {data.get('desktopIconSize')} px, pointer {data.get('cursorSize')} px")
    lines.append("Backgrounds to judge icons on: " + ", ".join(data.get("backgrounds") or _backgrounds(data)))
    for e in data.get("errors") or []:
        lines.append(f"Probe error: {e}")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", help="icons folder (default: see paths.py)")
    ap.add_argument("--scope", choices=("project", "global"), help="icons folder of the project or the global one")
    ap.add_argument("--json", action="store_true", help="print the whole result as JSON")
    ap.add_argument("--no-save", action="store_true", help="do not write _source/environment.json")
    args = ap.parse_args()
    root = paths.resolve_root(args.root, args.scope)
    try:
        data = collect()
    except RuntimeError as e:
        sys.exit(f"Cannot read the Windows environment: {e}")
    saved = None if args.no_save else save(data, root)
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return
    print(summary(data))
    if saved:
        print(f"Saved: {saved}")


if __name__ == "__main__":
    main()
