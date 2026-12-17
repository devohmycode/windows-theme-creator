# -*- coding: utf-8 -*-
"""A theme (a style described as data: references/themes.md) measured on pictures: one icon or
image, a folder of them (an icon theme, with or without NNxNN size folders), or a URL to one.

Usage (from the icons folder, or with --root):
    python theme_from_source.py create <image|folder|url> --name <name> [--global] [--yes]
                                [--license L] [--description D] [--force] [--no-preview]
    python theme_from_source.py preview <name> [--open] [--colors "#3E63DD,#E5484D"]
    python theme_from_source.py clone <lnk|exe|ico|png|folder> --name <name> [--rounds 12] [--global]
                                [--license L] [--description D] [--force] [--decor-image]
    python theme_from_source.py segment <lnk|exe|ico|png|folder> --out <folder>

clone reproduces the style of one model icon (an application, a shortcut, an icon file) in one
command: it extracts every size of the model, segments and measures each, traces its emblem,
writes the theme, then renders the model's own icon in it and corrects the theme until it matches
the model at 256, 48, 32 and 16 px within fixed thresholds (or says what stays outside), and
writes the proof clone.png. Exit code 4 when a threshold is still missed. style_clone.py tells
the steps; references/themes.md the thresholds.

segment writes the tile, emblem and decor masks of every size and a control sheet, nothing else.

create measures the pictures (.png .jpg .webp .bmp .gif .ico .svg): silhouette, outline, face
shading, drop shadow, palette, emblem; for a folder, whether the hue changes from icon to icon
(category colors) or not (one fixed color), and the tile they share. It writes
themes/<name>/theme.json, tile/<size>.png when the pictures share a tile, the analysed pictures in
reference/ and NOTICE.txt, then runs preview. A URL is downloaded only with --yes: without it the
command prints what it would fetch and exits with code 3, so that the user can be asked first.

preview renders the skill's example emblem (assets/emblems/text) on the four shapes in the theme,
in its measured color and two others, next to the reference pictures: themes/<name>/preview.png
and preview.html. It scores the likeness (palette ΔE in OKLab, silhouette IoU) and stores it in
theme.json "fit". Tune theme.json, then run preview again.
"""
from __future__ import annotations

import argparse
import base64
import html
import io
import json
import math
import os
import re
import shutil
import statistics
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ inside the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402
import themes  # noqa: E402
from engine import comparison_sheet, from_oklch, oklab_rgb, oklch, read_ico, render, tone  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".ico", ".svg"}
SIZE_DIR = re.compile(r"^(\d+)x(\d+)(@\d+x?)?$")
CONTENT_TYPES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/svg+xml": ".svg",
                 "image/x-icon": ".ico", "image/vnd.microsoft.icon": ".ico", "image/gif": ".gif", "image/bmp": ".bmp"}
MAX_DOWNLOAD = 20 * 1024 * 1024
ANALYSED = 16          # pictures of a folder measured (evenly spread over it)
TILE_PICTURES = 32     # pictures per size whose median makes the tile
REFERENCES = 12        # pictures of a folder copied into reference/
SAMPLE_COLORS = ("#3E63DD", "#E5484D")
VIEWS = (256, 96, 48, 32, 24, 16)
EXIT_ASK = 3


# ── Colors ──────────────────────────────────────────────────────────────────

_lab = {}


def lab_of(r: int, g: int, b: int) -> tuple:
    """OKLab of an 8-bit color (cached: pictures repeat their colors)."""
    key = (r << 16) | (g << 8) | b
    v = _lab.get(key)
    if v is None:
        v = oklab_rgb((r, g, b))
        _lab[key] = v
    return v


def lab_hex(h: str) -> tuple:
    return lab_of(*(int(h[k:k + 2], 16) for k in (1, 3, 5)))


def delta(p, q) -> float:
    return math.dist(p, q)


def hex_delta(a: str, b: str) -> float:
    return delta(lab_hex(a), lab_hex(b))


def lab_to_hex(L: float, a: float, b: float) -> str:
    return from_oklch(L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360)


def lightness(h: str) -> float:
    return lab_hex(h)[0]


def chroma(h: str) -> float:
    return oklch(h)[1]


def hue_gap(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def relative(color: str | None, base: str):
    """A measured color as a theme expression: a tone of the icon color ({"L", "chroma"}) when
    it has the base color's hue, so that a category color can take its place; the hex itself
    when it is neutral or of another hue."""
    if color is None:
        return None
    L, C, H = oklch(color)
    _, Cb, Hb = oklch(base)
    if C < 0.03 or Cb < 0.03 or hue_gap(H, Hb) > 30:
        return color
    return {"L": round(L, 3), "chroma": round(C / Cb, 2)}


def median_hex(rgb: bytes, pixels) -> str | None:
    """Median of each channel of the listed pixels (indices into an RGB byte string)."""
    pixels = list(pixels)
    if not pixels:
        return None
    return "#" + "".join(f"{round(statistics.median(rgb[3 * p + k] for p in pixels)):02X}" for k in range(3))


def clusters(rgb: bytes, k: int) -> list:
    """[(share, hex)] of the main colors of an RGB byte string (median cut), largest first."""
    count = len(rgb) // 3
    if not count:
        return []
    strip = Image.frombytes("RGB", (count, 1), rgb)
    q = strip.quantize(colors=k, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()
    out = [(c / count, "#{:02X}{:02X}{:02X}".format(*pal[3 * i:3 * i + 3])) for c, i in (q.getcolors(256) or [])]
    return sorted(out, reverse=True)


def palette(rgb: bytes, k: int = 8, limit: int = 6) -> list:
    """Dominant colors, those closer than 0.05 in OKLab merged: [{"hex", "share"}]."""
    merged = []
    for share, h in clusters(rgb, k):
        lab = lab_hex(h)
        for m in merged:
            if delta(m["lab"], lab) < 0.05:
                t = share / (m["share"] + share)
                m["lab"] = tuple(x + (y - x) * t for x, y in zip(m["lab"], lab))
                m["share"] += share
                break
        else:
            merged.append({"lab": lab, "share": share})
    merged.sort(key=lambda m: -m["share"])
    return [{"hex": lab_to_hex(*m["lab"]), "share": round(m["share"], 3)} for m in merged[:limit]]


def palette_distance(p: list, q: list) -> float:
    """Symmetric weighted mean of the distance from each color to the nearest one of the other
    palette (OKLab)."""
    def one_way(a, b):
        total = sum(c["share"] for c in a) or 1
        return sum(c["share"] * min(hex_delta(c["hex"], d["hex"]) for d in b) for c in a) / total
    if not p or not q:
        return 1.0
    return (one_way(p, q) + one_way(q, p)) / 2


# ── Pictures ────────────────────────────────────────────────────────────────

def is_url(src: str) -> bool:
    return bool(re.match(r"^https?://", src, re.I))


def real_file(path: Path) -> Path | None:
    """The picture behind a path; icon themes alias pictures with symbolic links that a Git
    checkout on Windows may leave as small text files (theme_import.resolved follows them)."""
    if path.suffix.lower() != ".png":
        return path
    from theme_import import resolved
    try:
        return resolved(path)
    except (ValueError, OSError):
        return None


def collect(src: Path) -> list:
    """Pictures of a file or a folder: [{"key", "frames": {size or 0: path}}]. In a folder, the
    pictures of size folders (16x16/apps/x.png, 256x256/apps/x.png) are one item with a frame per
    size; any other picture is an item of its own (size 0: read from the file)."""
    if src.is_file():
        return [{"key": src.name, "frames": {0: src}}]
    items = {}
    for f in sorted(src.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in EXTENSIONS:
            continue
        rel = f.relative_to(src).parts
        size, parts = 0, []
        for part in rel[:-1]:
            m = SIZE_DIR.match(part)
            if m and m.group(1) == m.group(2) and not size:
                size = int(m.group(1))
            else:
                parts.append(part)
        key = "/".join(parts + [f.stem])
        items.setdefault(key, {"key": key, "frames": {}})["frames"].setdefault(size, f)
    return list(items.values())


def representative(item: dict) -> Path:
    """256 px when there is one, else the largest size."""
    frames = item["frames"]
    if 256 in frames:
        return frames[256]
    return frames[max(frames)]


def svg_for(path: Path, n: int) -> str:
    root = ET.fromstring(path.read_text(encoding="utf-8"))
    if not root.get("viewBox"):
        w, h = (re.match(r"[\d.]+", root.get(k, "") or "") for k in ("width", "height"))
        if w and h:
            root.set("viewBox", f"0 0 {w.group()} {h.group()}")
    root.set("width", str(n))
    root.set("height", str(n))
    return ET.tostring(root, encoding="unicode")


def load_pictures(files: list, n: int = 256) -> dict:
    """{path: RGBA image} (SVGs rendered at n px in one batch, ICOs: their largest image);
    unreadable files are left out with a message."""
    out, svgs = {}, []
    for f in files:
        try:
            if f.suffix.lower() == ".svg":
                svgs.append((f, svg_for(f, n)))
            elif f.suffix.lower() == ".ico":
                frames = read_ico(f)
                out[f] = frames[max(frames)]
            else:
                with Image.open(f) as im:
                    im.seek(0)
                    out[f] = im.convert("RGBA")
        except Exception as e:     # a broken picture in a theme must not stop the analysis
            print(f"Skipped {f}: {e}")
    if svgs:
        for f, im in render([(f, n, svg) for f, svg in svgs]).items():
            out[f] = im
    return out


def frames_of(path: Path, im: Image.Image) -> dict:
    """{size: image} of a picture: every square image of an ICO, else the picture itself."""
    if path.suffix.lower() == ".ico":
        return read_ico(path)
    return {max(im.size): im}


def squared(im: Image.Image, n: int) -> Image.Image:
    """The picture centered on a transparent square canvas, resized to n px."""
    im = im.convert("RGBA")
    if im.width != im.height:
        side = max(im.size)
        canvas = Image.new("RGBA", (side, side))
        canvas.alpha_composite(im, ((side - im.width) // 2, (side - im.height) // 2))
        im = canvas
    return im if im.width == n else im.resize((n, n), Image.LANCZOS)


def cut_background(im: Image.Image) -> tuple:
    """An opaque picture loses a uniform background flooded from its corners: (image, cut?)."""
    if im.getchannel("A").getextrema()[0] < 250:
        return im, False
    rgb = im.convert("RGB")
    w, h = rgb.size
    corners = [rgb.getpixel(p) for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
    if max(max(abs(a - b) for a, b in zip(corners[0], c)) for c in corners) > 24:
        return im, False    # no common background: the picture fills its frame
    before = rgb.tobytes()
    marked = rgb.copy()
    for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        ImageDraw.floodfill(marked, p, (1, 254, 3), thresh=40)
    after = marked.tobytes()
    alpha = bytes(0 if before[3 * k:3 * k + 3] != after[3 * k:3 * k + 3] else 255 for k in range(w * h))
    out = im.copy()
    out.putalpha(Image.frombytes("L", (w, h), alpha))
    return out, True


def grown(mask: Image.Image, k: int, shrink: bool = False) -> Image.Image:
    f = ImageFilter.MinFilter(3) if shrink else ImageFilter.MaxFilter(3)
    for _ in range(k):
        mask = mask.filter(f)
    return mask


# ── Analysis of one picture ─────────────────────────────────────────────────

def superellipse_share(p: float) -> float:
    return math.gamma(1 + 1 / p) ** 2 / math.gamma(1 + 2 / p)


def silhouette(body: Image.Image, bbox: tuple) -> dict:
    """Box share, aspect, corner radius and the closest simple shape of the opaque silhouette."""
    x0, y0, x1, y1 = bbox
    w, h = x1 - x0, y1 - y0
    n = body.width
    px = body.load()
    gaps = []
    for cx, cy, sx, sy in ((x0, y0, 1, 1), (x1 - 1, y0, -1, 1), (x0, y1 - 1, 1, -1), (x1 - 1, y1 - 1, -1, -1)):
        t = 0
        while t < min(w, h) // 2 and not px[cx + sx * t, cy + sy * t]:
            t += 1
        gaps.append(t)
    # along a diagonal each step is sqrt(2) long, and an arc of radius r leaves r(sqrt(2) - 1) of it
    radius = statistics.median(gaps) * math.sqrt(2) / (math.sqrt(2) - 1)
    s = 96
    mask = body.crop(bbox).resize((s, s), Image.BILINEAR).point(lambda v: 255 if v >= 128 else 0).tobytes()
    area = sum(1 for v in mask if v)

    def iou(inside) -> float:
        both = union = 0
        for y in range(s):
            v = (y + 0.5) / s * 2 - 1
            for x in range(s):
                a, b = bool(mask[y * s + x]), inside((x + 0.5) / s * 2 - 1, v)
                both += a and b
                union += a or b
        return both / union if union else 0.0

    r = min(1.0, 2 * radius / min(w, h))      # radius in the [-1, 1] square
    def rounded(u, v):
        cx, cy = max(abs(u) - (1 - r), 0), max(abs(v) - (1 - r), 0)
        return cx * cx + cy * cy <= r * r
    fits = {"rounded": iou(rounded)}
    best_p, best = 2.0, -1.0
    for p in (2, 2.5, 3, 3.5, 4, 5, 6, 8, 12):
        score = iou(lambda u, v, p=p: abs(u) ** p + abs(v) ** p <= 1)
        if score > best:
            best_p, best = p, score
    fits["superellipse"] = best
    aspect = w / h
    symmetric = max(gaps) - min(gaps) <= max(3, 0.5 * statistics.median(gaps))
    if not symmetric or abs(aspect - 1) > 0.12 or max(fits.values()) < 0.965:
        kind = "free"
    elif fits["superellipse"] > fits["rounded"] + 0.003:
        kind = "circle" if best_p <= 2.25 else "squircle"
    else:
        kind = "square" if radius / min(w, h) < 0.06 else "rounded"
    return {"kind": kind, "tile_like": kind != "free", "box_share": round(w * h / (n * n), 3),
            "width_share": round(w / n, 3), "height_share": round(h / n, 3), "aspect": round(aspect, 3),
            "fill": round(area / (s * s), 3), "corner_radius": round(radius / min(w, h), 3),
            "superellipse_exponent": best_p, "fit_rounded": round(fits["rounded"], 3),
            "fit_superellipse": round(fits["superellipse"], 3)}


def measure(src: Image.Image, n: int = 256) -> dict:
    """Everything a theme is made of, measured on one picture (n x n analysis)."""
    im, cut = cut_background(squared(src, n))
    alpha = im.getchannel("A")
    body_img = alpha.point(lambda v: 255 if v > 200 else 0)
    bbox = body_img.getbbox()
    if not bbox:
        raise ValueError("nothing opaque in the picture")
    x0, y0, x1, y1 = bbox
    w, h = x1 - x0, y1 - y0
    A, body, rgb = alpha.tobytes(), body_img.tobytes(), im.convert("RGB").tobytes()
    count = sum(1 for v in body if v)
    total = n * n

    def lab(p):
        return lab_of(rgb[3 * p], rgb[3 * p + 1], rgb[3 * p + 2])

    sil = silhouette(body_img, bbox)

    # the face: the silhouette less a margin; its color row by row, the emblem is what differs
    face_img = grown(body_img, max(2, round(min(w, h) * 0.06)), shrink=True)
    face = face_img.tobytes()
    fpx = [p for p in range(total) if face[p]]
    if len(fpx) < 0.1 * count:
        fpx = [p for p in range(total) if body[p]]
    main = clusters(b"".join(rgb[3 * p:3 * p + 3] for p in fpx), 4)[0][1]
    main_lab = lab_hex(main)
    rows = {}
    for p in fpx:
        rows.setdefault(p // n, []).append(lab(p))
    row_lab = {y: tuple(statistics.median(c[k] for c in v) for k in range(3)) for y, v in rows.items()}
    emb = {p for p in fpx if delta(lab(p), row_lab[p // n]) > 0.10 and delta(lab(p), main_lab) > 0.10}
    if len(emb) < 0.005 * count:
        emb = set()
    plain = [p for p in fpx if p not in emb] or fpx
    ys = [p // n for p in plain]
    fy0, fy1 = min(ys), max(ys)
    fh = fy1 - fy0 + 1
    face_top = median_hex(rgb, (p for p in plain if p // n < fy0 + 0.2 * fh))
    face_bottom = median_hex(rgb, (p for p in plain if p // n > fy1 - 0.2 * fh))
    face_mid = median_hex(rgb, plain)
    shading = lightness(face_top) - lightness(face_bottom)

    def region(ya, yb, xa, xb):
        return [y * n + x for y in range(max(0, ya), min(n, yb)) for x in range(max(0, xa), min(n, xb)) if body[y * n + x]]

    # what theme_tile measures its face on: a band near the top of the tile
    band = median_hex(rgb, region(y0 + max(1, round(w * 0.03)), y0 + max(2, round(w * 0.09)), x0 + w // 4, x1 - w // 4))
    top_band = median_hex(rgb, region(y0, y0 + max(2, round(0.12 * h)), x0 + round(0.3 * w), x0 + round(0.7 * w)))
    lip = median_hex(rgb, region(y1 - max(2, round(0.05 * h)), y1, x0 + round(0.3 * w), x0 + round(0.7 * w)))
    back = top_band if top_band and hex_delta(top_band, face_top) > 0.06 else None
    lip = lip if lip and lightness(lip) < lightness(face_bottom) - 0.04 else None

    # outline: a band along the edge lighter or darker than just inside it, on every side
    e = max(1, round(n * 0.012))
    scans = {"left": [(x0, y, 1, 0) for y in range(y0 + round(0.3 * h), y0 + round(0.7 * h))],
             "right": [(x1 - 1, y, -1, 0) for y in range(y0 + round(0.3 * h), y0 + round(0.7 * h))],
             "top": [(x, y0, 0, 1) for x in range(x0 + round(0.3 * w), x0 + round(0.7 * w))],
             "bottom": [(x, y1 - 1, 0, -1) for x in range(x0 + round(0.3 * w), x0 + round(0.7 * w))]}
    edges, inners, lines, dls = {}, {}, {}, {}
    for side, starts in scans.items():
        edge, inner, side_lines = [], [], []
        for x, y, dx, dy in starts:
            k = 0
            while k < max(w, h) // 3 and not body[(y + dy * k) * n + x + dx * k]:
                k += 1
            line = [(y + dy * (k + j)) * n + x + dx * (k + j) for j in range(4 * e)
                    if 0 <= y + dy * (k + j) < n and 0 <= x + dx * (k + j) < n]
            edge += line[:e]
            inner += line[e:3 * e]
            side_lines.append(line)
        edges[side], inners[side], lines[side] = edge, inner, side_lines
        a, b = median_hex(rgb, edge), median_hex(rgb, inner)
        dls[side] = lightness(a) - lightness(b) if a and b else 0.0
    outline = None
    if all(abs(v) > 0.08 for v in dls.values()) and len({v > 0 for v in dls.values()}) == 1:
        color = median_hex(rgb, (p for v in edges.values() for p in v))
        inner_lab = lab_hex(median_hex(rgb, (p for v in inners.values() for p in v)))
        widths = []
        for side_lines in lines.values():
            for line in side_lines:
                k = 0
                while k < len(line) and delta(lab(line[k]), lab_hex(color)) < delta(lab(line[k]), inner_lab):
                    k += 1
                widths.append(k)
        outline = {"color": color, "width": round(max(1, statistics.median(widths)) * 256 / n, 1)}
    highlight = median_hex(rgb, edges["top"]) if not outline and dls["top"] > 0.06 else None

    # drop shadow: half-transparent pixels away from the silhouette, mostly below it
    near = grown(body_img, max(2, round(n / 64))).tobytes()
    mid_y = (y0 + y1) / 2
    soft = [p for p in range(total) if 8 < A[p] <= 200 and not near[p]]
    below = [p for p in soft if p // n > mid_y]
    above = len(soft) - len(below)
    shadow = None
    if len(below) > 0.01 * count and len(below) > 3 * above:
        alphas = sorted(A[p] for p in below)
        extent = max(p // n for p in below) - y1 + 1
        if extent > 0:
            shadow = {"color": median_hex(rgb, below), "opacity": round(min(0.6, alphas[int(0.9 * (len(alphas) - 1))] / 255 * 1.1), 2),
                      "dy": round(extent / n / 3, 3), "blur": round(extent / n / 3, 3)}

    # the emblem: its color, its shading, a shadow below it, a glow of its color around it
    emblem = None
    if emb:
        ep = sorted(emb)
        exs, eys = [p % n for p in ep], [p // n for p in ep]
        ey_mid = (min(eys) + max(eys)) / 2
        color = median_hex(rgb, ep)
        top = median_hex(rgb, (p for p in ep if p // n < ey_mid))
        bottom = median_hex(rgb, (p for p in ep if p // n >= ey_mid)) or top
        grad = abs(lightness(top) - lightness(bottom)) >= 0.03
        diffs = []
        s0, s1 = max(1, round(n / 128)), max(2, round(n / 48))
        for p in ep:
            if p + n in emb:
                continue
            for k in range(s0, s1 + 1):
                q = p + k * n
                if q < total and face[q] and q not in emb and q // n in row_lab:
                    diffs.append(lab(q)[0] - row_lab[q // n][0])
        below_emblem = statistics.median(diffs) if len(diffs) > 10 else 0.0
        emask = Image.new("L", (n, n))
        emask.putdata([255 if p in emb else 0 for p in range(total)])
        ring_in, ring_out = grown(emask, max(2, round(n / 64))).tobytes(), grown(emask, round(0.06 * n)).tobytes()
        far_mask = grown(emask, round(0.14 * n)).tobytes()
        ring = [p for p in plain if ring_out[p] and not ring_in[p]]
        far = [p for p in plain if not far_mask[p]]
        glow = None
        if ring and far:
            ring_c, far_c = median_hex(rgb, ring), median_hex(rgb, far)
            if (chroma(ring_c) - chroma(far_c) > 0.025 and chroma(color) > 0.04
                    and hue_gap(oklch(ring_c)[2], oklch(color)[2]) < 40):
                glow = ring_c
        emblem = {"color": color, "top": top, "bottom": bottom, "gradient": grad,
                  "share": round(max(max(exs) - min(exs) + 1, max(eys) - min(eys) + 1) / w, 3),
                  "area": round(len(ep) / count, 3), "light": lightness(color) > lightness(face_mid),
                  "shadow": round(below_emblem, 3) if below_emblem < -0.025 else None, "glow": glow}

    if chroma(face_mid) >= 0.04:
        base, role = face_mid, "face"
    elif emblem and chroma(emblem["color"]) >= 0.04:
        base, role = emblem["color"], "emblem"
    else:
        base, role = face_mid, "neutral"
    return {"size": n, "background_cut": cut, "silhouette": sil, "palette": palette(b"".join(
                rgb[3 * p:3 * p + 3] for p in range(total) if body[p])),
            "face": {"top": face_top, "bottom": face_bottom, "mid": face_mid, "band": band, "shading": round(shading, 3)},
            "back": back, "lip": lip, "outline": outline, "highlight": highlight, "shadow": shadow,
            "emblem": emblem, "base": base, "role": role}


def fragment(m: dict) -> dict:
    """The measurements of one picture as theme.json parts, relative to its base color."""
    base = m["base"]

    def r(c):
        return relative(c, base)

    face = m["face"]
    flat = abs(face["shading"]) < 0.015
    front = r(face["mid"]) if flat else [r(face["top"]), r(face["bottom"])]
    back = m["back"] or m["lip"] or tone(face["mid"], dL=-0.08)
    materials = {"back": r(back), "front": front, "paper": None, "highlight": r(m["highlight"]),
                 "shade": {"color": r(m["lip"]), "opacity": 0.6} if m["lip"] else None,
                 "stroke": {"color": r(m["outline"]["color"]), "width": m["outline"]["width"]} if m["outline"] else None}
    if lightness(face["mid"]) > 0.35:
        materials["paper"] = ["#FFFFFF", {"L": 0.92, "chroma": 0.25} if m["role"] != "neutral" else "#E6E6E6"]
    e = m["emblem"]
    if e:
        color = [r(e["top"]), r(e["bottom"])] if e["gradient"] else r(e["color"])
        emblem = {"paint": "glow" if e["glow"] else "mono", "color": color,
                  "share": round(min(0.8, max(0.35, e["share"])), 2), "shadow": None, "glow": None}
        if e["shadow"] is not None:
            emblem["shadow"] = {"color": r(tone(base, L=0.25)) if m["role"] != "neutral" else "#000000",
                                "opacity": round(min(0.6, max(0.2, -e["shadow"] * 4)), 2)}
        if e["glow"]:
            emblem["glow"] = {"color": r(e["glow"]), "opacity": 0.45}
        materials["light"] = r(e["top"])
    else:
        emblem = {"paint": "mono", "color": "#FFFFFF" if lightness(face["mid"]) < 0.6 else r(tone(face["mid"], L=0.3)),
                  "share": 0.62, "shadow": None, "glow": None}
    return {"base": base, "role": m["role"], "materials": materials, "emblem": emblem, "drop_shadow": m["shadow"],
            "tile_face": r(face["band"]) if face["band"] else r(face["top"])}


# ── Several pictures ────────────────────────────────────────────────────────

def merge(values: list):
    """Median of several measurements of the same thing: numbers, colors (OKLab), relative
    tones, gradients and objects, part by part. Absent in most pictures: absent."""
    present = [v for v in values if v is not None]
    if len(present) * 2 < len(values) or not present:
        return None
    kinds = {}
    for v in present:
        kind = ("hex" if isinstance(v, str) and v.startswith("#") else "list" if isinstance(v, list)
                else "tone" if isinstance(v, dict) and set(v) <= {"L", "chroma"} else
                "dict" if isinstance(v, dict) else "number" if isinstance(v, (int, float)) and not isinstance(v, bool)
                else "other")
        kinds.setdefault(kind, []).append(v)
    kind, group = max(kinds.items(), key=lambda kv: len(kv[1]))
    if kind == "number":
        return round(statistics.median(group), 3)
    if kind == "hex":
        labs = [lab_hex(v) for v in group]
        return lab_to_hex(*(statistics.median(c[k] for c in labs) for k in range(3)))
    if kind == "tone":
        return {k: round(statistics.median(v.get(k, 1.0) for v in group), 3 if k == "L" else 2) for k in ("L", "chroma")}
    if kind == "list" and len({len(v) for v in group}) == 1:
        return [merge([v[k] for v in group]) for k in range(len(group[0]))]
    if kind == "dict":
        keys = sorted({k for v in group for k in v})
        return {k: merge([v.get(k) for v in group]) for k in keys}
    return statistics.mode([json.dumps(v, sort_keys=True) for v in group]) and group[0]


def hue_spread(colors: list) -> float:
    """Circular standard deviation of the hues, in degrees."""
    if len(colors) < 2:
        return 0.0
    hs = [math.radians(oklch(c)[2]) for c in colors]
    x, y = sum(math.cos(h) for h in hs) / len(hs), sum(math.sin(h) for h in hs) / len(hs)
    r = min(1.0, math.hypot(x, y))
    return math.degrees(math.sqrt(-2 * math.log(r))) if r > 1e-9 else 180.0


def tile_templates(groups: dict) -> dict:
    """{size: (template, pictures used)}: theme_tile's median tile of the pictures of each size."""
    import theme_tile
    original = theme_tile.pictures
    out = {}
    try:
        for size, ims in sorted(groups.items()):
            # theme_tile.template reads its pictures through theme_tile.pictures (a theme's
            # apps and web folders): it is handed these pictures instead
            theme_tile.pictures = lambda _theme, _size, ims=ims: ims
            try:
                out[size] = theme_tile.template(None, size)
            except (ValueError, IndexError) as e:
                print(f"No tile at {size} px: {e}")
    finally:
        theme_tile.pictures = original
    return out


def pick(items: list, count: int) -> list:
    """count items spread evenly over the list (all of them when there are fewer)."""
    if len(items) <= count:
        return list(items)
    return [items[round(k * (len(items) - 1) / (count - 1))] for k in range(count)]


# ── create ──────────────────────────────────────────────────────────────────

def download(url: str, folder: Path) -> Path:
    req = urllib.request.Request(url, headers={"User-Agent": "icon-creator theme_from_source"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read(MAX_DOWNLOAD + 1)
            ctype = (resp.headers.get_content_type() or "").lower()
    except (urllib.error.URLError, OSError) as e:
        reason = getattr(e, "reason", e)
        sys.exit(f"{url}: download failed ({reason})")
    if len(data) > MAX_DOWNLOAD:
        sys.exit(f"{url}: larger than {MAX_DOWNLOAD // (1024 * 1024)} MB, not used")
    name = Path(urllib.parse.unquote(urllib.parse.urlparse(url).path)).name or "picture"
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    if Path(name).suffix.lower() not in EXTENSIONS:
        ext = CONTENT_TYPES.get(ctype)
        if not ext:
            sys.exit(f"{url}: not a picture (content type {ctype or 'unknown'})")
        name = Path(name).stem + ext
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / name
    out.write_bytes(data)
    print(f"Downloaded {url} -> {out} ({len(data) // 1024 or 1} KB)")
    return out


def describe_source(kind: str, origin: str, count: int) -> str:
    label = origin.rstrip("/\\").replace("\\", "/").split("/")[-1] or origin
    return f"measured on {label}" if count == 1 else f"measured on {count} pictures of {label}"


def create(a) -> int:
    root = paths.set_root(paths.resolve_root(a.root))
    name = a.name
    reserved = themes.builtin_styles()
    if not themes.NAME.match(name):
        sys.exit(f"--name {name}: lowercase letters, digits, - or _ (48 at most)")
    if name in reserved:
        sys.exit(f"--name {name}: a built-in style has that name; choose another")
    base_dir = (paths.user_dir() if a.global_ else root) / themes.THEMES_DIR
    dest = base_dir / name
    if dest.exists() and not a.force:
        sys.exit(f"{dest} already exists (--force replaces it)")
    if is_url(a.source) and not a.yes:
        print(f"Would download {a.source}\n  into {dest / 'reference'}\nAsk the user first, then rerun with --yes.")
        return EXIT_ASK
    work = base_dir / f".{name}.new"
    if work.exists():
        shutil.rmtree(work)
    (work / "reference").mkdir(parents=True)
    try:
        if is_url(a.source):
            kind, origin = "url", a.source
            src = download(a.source, work / "reference")
        else:
            src = Path(a.source).expanduser().resolve()
            if not src.exists():
                sys.exit(f"{src}: not found")
            kind, origin = ("folder" if src.is_dir() else "image"), str(src)
            if src.is_file() and src.suffix.lower() not in EXTENSIONS:
                sys.exit(f"{src}: not a picture ({', '.join(sorted(EXTENSIONS))})")
        items = [it for it in collect(src) if real_file(representative(it))]
        if not items:
            sys.exit(f"{src}: no pictures ({', '.join(sorted(EXTENSIONS))})")
        sample = pick(items, max(ANALYSED, TILE_PICTURES))
        analysed = pick(sample, ANALYSED)
        files = {it["key"]: real_file(representative(it)) for it in sample}
        pictures = load_pictures(list(files.values()))
        n = 256 if len(analysed) == 1 else 128
        measured = []
        for it in analysed:
            im = pictures.get(files[it["key"]])
            if im is None:
                continue
            try:
                measured.append((it, measure(im, n)))
            except ValueError as e:
                print(f"Skipped {it['key']}: {e}")
        if not measured:
            sys.exit("No picture could be measured")
        frags = [fragment(m) for _, m in measured]
        bases = [f["base"] for f in frags]
        chromatic = [b for b in bases if chroma(b) >= 0.04]
        spread = hue_spread(chromatic)
        if len(chromatic) * 2 < len(bases):
            mode = "fixed"
        elif len(measured) == 1:
            mode = "category"
        else:
            mode = "category" if spread > 25 else "fixed"
        base = merge(chromatic) if mode == "category" or chromatic else merge(bases)
        if mode == "fixed" and len(measured) > 1:
            # one color for the series: the pictures' parts measured against that one color
            for f, (_, m) in zip(frags, measured):
                f.update(fragment({**m, "base": base}))
        tile_like = [m["silhouette"]["tile_like"] for _, m in measured]
        shared_tile = sum(tile_like) * 2 > len(tile_like)

        # the tile they share: theme_tile's median per size, when the outlines agree
        tiles = {}
        if shared_tile:
            groups = {}
            for it in sample:
                for size, f in it["frames"].items():
                    real = real_file(f)
                    if real is None:
                        continue
                    if size == 0:
                        im = pictures.get(real)
                        if im is None:
                            continue
                        frames = frames_of(real, im)
                    else:
                        if real.suffix.lower() == ".svg":
                            continue
                        try:
                            with Image.open(real) as im:
                                frames = {size: im.convert("RGBA")}
                        except OSError:
                            continue
                    for s, fr in frames.items():
                        s = min(s, 256)
                        fr, _ = cut_background(squared(fr, s))
                        groups.setdefault(s, []).append(fr)
            groups = {s: ims[:TILE_PICTURES] for s, ims in groups.items() if s >= 16}
            largest = max(groups) if groups else None
            if largest:
                boxes = {}
                for im in groups[largest]:
                    box = im.getchannel("A").point(lambda v: 255 if v > 200 else 0).getbbox()
                    boxes[box] = boxes.get(box, 0) + 1
                if max(boxes.values()) * 10 >= 4 * len(groups[largest]):
                    tiles = tile_templates(groups)

        materials = merge([f["materials"] for f in frags])
        emblem = merge([f["emblem"] for f in frags])
        emblem["paint"] = statistics.mode([f["emblem"]["paint"] for f in frags])
        drop = merge([f["drop_shadow"] for f in frags])
        spec = {
            "name": name, "version": 1,
            "description": a.description or describe_source(kind, origin, len(items)),
            "source": {"kind": kind, "origin": origin, "license": a.license or "unknown", "pictures": len(items)},
            "color": "category" if mode == "category" else {"fixed": base},
            "base": base,
            "materials": materials,
            "emblem": emblem,
            "drop_shadow": drop,
            "from": dict(themes.DEFAULTS["from"]),
            "shapes": {},
        }
        if tiles:
            (work / "tile").mkdir()
            for size, (tpl, used) in tiles.items():
                tpl.save(work / "tile" / f"{size}.png")
            spec["tile"] = {"picture": "tile", "face": merge([f["tile_face"] for f in frags]), "depth": 1.0,
                            "shapes": {"tile": "emblem", "folder": "carrier", "file": "carrier", "drive": "carrier"},
                            "small": 24, "inner_face": {"L": 0.92, "chroma": 0.2} if mode == "category" else "#E6E6E6",
                            "inner_share": 0.76}
        sils = [m["silhouette"] for _, m in measured]
        spec["measured"] = {
            "pictures_measured": len(measured), "hue_spread": round(spread, 1),
            "chromatic_share": round(len(chromatic) / len(bases), 2),
            "base_role": statistics.mode(f["role"] for f in frags),
            "silhouette": {"kind": statistics.mode(s["kind"] for s in sils),
                           **{k: merge([s[k] for s in sils]) for k in ("box_share", "aspect", "corner_radius", "fill",
                                                                         "superellipse_exponent", "fit_rounded", "fit_superellipse")}},
            "face_shading": merge([m["face"]["shading"] for _, m in measured]),
            "outline": merge([m["outline"] for _, m in measured]),
            "emblem_area": merge([(m["emblem"] or {}).get("area") for _, m in measured]),
            "palette": measured[0][1]["palette"] if len(measured) == 1 else
            [{"hex": h, "share": None} for h in dict.fromkeys(p["hex"] for _, m in measured for p in m["palette"][:2])][:8],
            "tile_sizes": sorted(tiles),
        }
        themes.validate({**spec, "_dir": dest}, reserved)

        if kind != "url":
            refs = [files[it["key"]] for it in pick(sample, REFERENCES)] if kind == "folder" else [src]
            for f in refs:
                rel = f.name if kind == "image" else next(it["key"] for it in sample if files[it["key"]] == f)
                target = work / "reference" / (re.sub(r"[^A-Za-z0-9._-]", "_", rel.replace("/", "--")) +
                                               ("" if kind == "image" else f.suffix.lower()))
                shutil.copy2(f, target)
            spec["source"]["files"] = sorted(p.name for p in (work / "reference").iterdir())
        else:
            spec["source"]["files"] = [src.name]
        (work / "theme.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (work / "NOTICE.txt").write_text(
            f"Theme {name} was measured by icon-creator (theme_from_source.py) on:\n  {origin} ({kind}, "
            f"{len(items)} picture{'s' if len(items) > 1 else ''})\nLicense of the source: {a.license or 'unknown'}\n\n"
            "reference/ holds pictures of that source, and tile/ (when present) a tile computed from them: both keep "
            "the source's license, and icons built in this theme embed that tile. Check the license before sharing "
            "the theme or its icons outside this computer, and credit the source as it asks.\n", encoding="utf-8")
        if dest.exists():
            shutil.rmtree(dest)
        work.rename(dest)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    sil = spec["measured"]["silhouette"]
    print(f"Theme {name}: {dest}\n  color {('category (hue spread ' + str(spec['measured']['hue_spread']) + '°)') if mode == 'category' else 'fixed ' + base}, "
          f"base {base} ({spec['measured']['base_role']}); silhouette {sil['kind']} (corner {sil['corner_radius']}, "
          f"box {sil['box_share']}); emblem {emblem['paint']}; tile pictures: "
          f"{', '.join(map(str, sorted(tiles))) or 'none'}; {len(measured)} of {len(items)} pictures measured")
    if not a.no_preview:
        preview(root, name, open_=False)
    return 0


# ── preview ─────────────────────────────────────────────────────────────────

def png_uri(im: Image.Image) -> str:
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def at_views(frames: dict) -> dict:
    """{view: image} from a picture's frames: the exact size, else the next larger one reduced."""
    sizes = sorted(frames)
    out = {}
    for v in VIEWS:
        src = next((s for s in sizes if s >= v), sizes[-1])
        im = frames[src].convert("RGBA")
        out[v] = squared(im, v)
    return out


def masks_iou(a: Image.Image, b: Image.Image) -> float:
    ma = a.getchannel("A").point(lambda v: 255 if v > 128 else 0).tobytes()
    mb = b.getchannel("A").point(lambda v: 255 if v > 128 else 0).tobytes()
    both = sum(1 for x, y in zip(ma, mb) if x and y)
    union = sum(1 for x, y in zip(ma, mb) if x or y)
    return both / union if union else 0.0


def opaque_palette(im: Image.Image) -> list:
    rgb, alpha = im.convert("RGB").tobytes(), im.getchannel("A").tobytes()
    return palette(b"".join(rgb[3 * p:3 * p + 3] for p in range(len(alpha)) if alpha[p] > 200))


def preview(root: Path, name: str, open_: bool = False, colors=None) -> dict:
    import folder_icons as fi
    errors = []
    specs = themes.load_all(root, errors)
    if name not in specs:
        sys.exit(f"No theme named {name}" + (f" ({'; '.join(errors)})" if errors else ""))
    spec = specs[name]
    try:
        themes.validate(spec, set(fi.STYLES))
    except ValueError as e:
        sys.exit(str(e))
    fi.STYLES.update(themes.make(vars(fi), root))
    folder = Path(spec["_dir"])
    fixed = themes.fixed_color(spec)
    base = fixed or spec.get("base") or SAMPLE_COLORS[0]
    sample = [base] if fixed else list(dict.fromkeys([base] + list(colors or SAMPLE_COLORS)))
    emb = fi.find_emblem(root, "text")
    items = [((shape, c, v), v, fi.icon_svg(v, name, c, emb, shape, "Text")) for shape in themes.SHAPES
             for c in sample for v in VIEWS]

    ref_files = pick(sorted(p for p in (folder / "reference").rglob("*")
                            if p.is_file() and p.suffix.lower() in EXTENSIONS), 6) if (folder / "reference").is_dir() else []
    loaded = load_pictures(ref_files)
    rendered = render(items)

    refs, fits = [], []
    for f in ref_files:
        im = loaded.get(f)
        if im is None:
            continue
        frames = frames_of(f, im)
        big, _ = cut_background(squared(frames[max(frames)], 256))
        scores = {shape: masks_iou(big, rendered[(shape, base, 256)]) for shape in themes.SHAPES}
        shape = max(scores, key=scores.get)
        de = palette_distance(opaque_palette(big), opaque_palette(rendered[(shape, base, 256)]))
        refs.append((f, frames, big))
        fits.append({"file": f.name, "shape": shape, "silhouette_iou": round(scores[shape], 3), "palette_delta_e": round(de, 3)})
    fit = None
    if fits:
        iou = statistics.mean(x["silhouette_iou"] for x in fits)
        de = statistics.mean(x["palette_delta_e"] for x in fits)
        fit = {"score": round(100 * (0.5 * iou + 0.5 * max(0.0, 1 - de / 0.3))), "silhouette_iou": round(iou, 3),
               "palette_delta_e": round(de, 3), "shape": statistics.mode(x["shape"] for x in fits),
               "color": base, "references": fits}
        raw = json.loads((folder / "theme.json").read_text(encoding="utf-8"))
        raw["fit"] = fit
        (folder / "theme.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    sets = {}
    for f, frames, _ in refs:
        sets[f"reference: {f.name}"] = at_views(frames)
    for shape in themes.SHAPES:
        for c in sample:
            sets[f"{name}: {shape} {c}"] = {v: rendered[(shape, c, v)] for v in VIEWS}
    sheet = folder / "preview.png"
    comparison_sheet(sets, sheet)

    def cells(imgs, sizes=(256, 48, 32, 16)):
        return "".join(f'<img src="{png_uri(imgs[v])}" width="{v}" height="{v}" title="{v} px">' for v in sizes)

    rows = []
    for (f, frames, _), x in zip(refs, fits):
        best = {v: rendered[(x["shape"], base, v)] for v in VIEWS}
        rows.append(f'<tr><td><b>{html.escape(f.name)}</b><br>closest shape: {x["shape"]}<br>IoU {x["silhouette_iou"]}'
                    f' · ΔE {x["palette_delta_e"]}</td>'
                    + "".join(f'<td class="bg{k}">{cells(at_views(frames))}</td><td class="bg{k}">{cells(best)}</td>'
                              for k in range(3)) + "</tr>")
    shape_rows = "".join(
        f'<tr><td>{shape} {c}</td>' + "".join(f'<td class="bg{k}" colspan="2">{cells({v: rendered[(shape, c, v)] for v in VIEWS})}</td>'
                                              for k in range(3)) + "</tr>" for shape in themes.SHAPES for c in sample)
    score = (f'<p class="score">Fit score <b>{fit["score"]}</b> / 100 — silhouette IoU {fit["silhouette_iou"]}, '
             f'palette ΔE {fit["palette_delta_e"]} (OKLab), closest shape {fit["shape"]}</p>' if fit else
             "<p>No reference pictures: no score.</p>")
    page = f"""<!doctype html><meta charset="utf-8"><title>Theme {html.escape(name)}</title>
<style>body{{font:14px Segoe UI,sans-serif;margin:24px;background:#F4F4F4;color:#222}}
table{{border-collapse:collapse}}td{{padding:8px;vertical-align:bottom;border-top:1px solid #DDD}}
td img{{margin:0 6px;image-rendering:pixelated}}.bg0{{background:#FFF}}.bg1{{background:#E2C4B0}}
.bg2{{background:#191919;color:#AAA}}.score{{font-size:18px}}pre{{background:#FFF;padding:12px;overflow:auto}}
th{{text-align:left;font-weight:600;padding:8px}}</style>
<h1>Theme {html.escape(name)}</h1><p>{html.escape(spec.get('description', ''))} · {html.escape(str(folder))}</p>{score}
<h2>References next to the theme (white, beige wallpaper, dark Explorer)</h2>
<table><tr><th></th><th colspan="2">white: reference · theme</th><th colspan="2">beige</th><th colspan="2">dark</th></tr>{''.join(rows)}</table>
<h2>Every shape</h2><table>{shape_rows}</table>
<h2>Sheet</h2><img src="{png_uri(Image.open(sheet))}" style="max-width:100%">
<h2>theme.json</h2><pre>{html.escape((folder / 'theme.json').read_text(encoding='utf-8'))}</pre>
"""
    out = folder / "preview.html"
    out.write_text(page, encoding="utf-8")
    if fit:
        print(f"Fit {name}: score {fit['score']} (silhouette IoU {fit['silhouette_iou']}, palette ΔE "
              f"{fit['palette_delta_e']}, closest shape {fit['shape']})")
    print(f"Preview: {sheet}\n         {out}")
    if open_ and hasattr(os, "startfile"):
        os.startfile(out)
    return fit or {}


def main() -> None:
    ap = argparse.ArgumentParser(description="A theme measured on pictures, and its preview.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("create", help="measure pictures and write a theme")
    p.add_argument("source", help="a picture, a folder of pictures, or an http(s) URL to one")
    p.add_argument("--name", required=True, help="theme name (lowercase, not a built-in style)")
    p.add_argument("--root", help="icons folder (default: found as paths.py describes)")
    p.add_argument("--global", dest="global_", action="store_true",
                   help="write it into the user's themes (%%APPDATA%%/icon-creator/themes), for every icons folder")
    p.add_argument("--yes", action="store_true", help="download a URL (the user agreed)")
    p.add_argument("--license", help="license of the source (default: unknown)")
    p.add_argument("--description", help="one line describing the theme")
    p.add_argument("--force", action="store_true", help="replace a theme of the same name")
    p.add_argument("--no-preview", action="store_true", help="skip the preview and score")
    p = sub.add_parser("preview", help="render the theme next to its references, score it")
    p.add_argument("name")
    p.add_argument("--root", help="icons folder")
    p.add_argument("--open", action="store_true", help="open preview.html")
    p.add_argument("--colors", help="sample colors, comma-separated (default: #3E63DD,#E5484D)")
    p = sub.add_parser("clone", help="reproduce the style of one model icon, checked pixel by pixel")
    p.add_argument("source", help="a program, a shortcut (.lnk), an .ico, a picture, or a folder of <size>.png")
    p.add_argument("--name", required=True, help="theme name (lowercase, not a built-in style)")
    p.add_argument("--root", help="icons folder")
    p.add_argument("--global", dest="global_", action="store_true", help="into the user's themes (every icons folder)")
    p.add_argument("--rounds", type=int, default=12, help="comparison rounds at most (default 12)")
    p.add_argument("--license", help="license of the model (default: unknown)")
    p.add_argument("--description", help="one line describing the theme")
    p.add_argument("--force", action="store_true", help="replace a theme of the same name")
    p.add_argument("--decor-image", action="store_true",
                   help="draw a decor no primitive fits as the model's own decor cut out (this PC only)")
    p = sub.add_parser("segment", help="the tile, emblem and decor masks of a model, and a control sheet")
    p.add_argument("source")
    p.add_argument("--out", required=True, help="folder to write into")
    a = ap.parse_args()
    if a.cmd == "create":
        sys.exit(create(a))
    if a.cmd in ("clone", "segment"):
        import style_clone
        sys.exit(style_clone.clone(a) if a.cmd == "clone" else style_clone.segment_command(a))
    root = paths.set_root(paths.resolve_root(a.root))
    preview(root, a.name, a.open, [c.strip() for c in a.colors.split(",")] if a.colors else None)


if __name__ == "__main__":
    main()
