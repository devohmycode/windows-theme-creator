# -*- coding: utf-8 -*-
"""Icons of a series: a folder, an application tile, a file or a drive in the chosen style, with
an emblem, drawn size by size.

The icons folder (the one holding _source/series.json) is --root, else --scope project|global, else
ICON_CREATOR_ROOT, else the current folder or its Icons/ sub-folder when they hold a series, else
<Pictures>/Icons (see paths.py).
    python <skill>/scripts/folder_icons.py                     build the whole series
    python <skill>/scripts/folder_icons.py Text                build one icon of the series
    python <skill>/scripts/folder_icons.py Text --emblem text --color "#3E63DD" --shape file
                                                               add an icon to the series and build it
                                                               (shape: folder by default, tile, file, drive)
    python <skill>/scripts/folder_icons.py Text --prototype [STYLE ...]
                                                               build a prototype to show the user first
                                                               (nothing in the series changes)
    python <skill>/scripts/folder_icons.py Text --compare      sheet of the icon in every style
    python <skill>/scripts/folder_icons.py --style flat        switch the whole series to a style
    python <skill>/scripts/folder_icons.py --styles            list the styles
    python <skill>/scripts/folder_icons.py --new-emblem note   start an emblem from the template
    python <skill>/scripts/folder_icons.py --fit note          shrink master.svg's viewBox to its drawing
    python <skill>/scripts/folder_icons.py --sketch note [--shape file]
                                                               draft the 16/20/24 px patterns of an emblem
    python <skill>/scripts/folder_icons.py --override note all [--shape file]
                                                               write the overrides from 32 to 256 px (or one size)
    python <skill>/scripts/folder_icons.py Text --try tries.json
                                                               compare pattern variants without building
    python <skill>/scripts/folder_icons.py --templates <dir>   design templates (emblem zone)

Outputs: <Name>.ico ; _source/<Name>/preview.png ; _source/<Name>/svg/<Name>-<size>.svg
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ inside the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402
from engine import (FOLDER_SIZES, RENDERER_ENV, RENDERERS, build, comparison_sheet, from_oklch, hex_rgb, icon_sheet,  # noqa: E402
                    mix, num, oklch, png_supersample, render, renderer, source_for, tight_box, tone, write_ico)
from engine import TILE_SHARE, tile_margin, tile_shadow  # noqa: E402,F401  (styles read them from this namespace)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SKILL = Path(__file__).resolve().parent.parent
SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)

# ── Geometry shared by every style (whole pixels at every size) ─────────────

# size: left, right, tab top, back top, front top, bottom, tab end, back start, radius, paper top
# The folder fills the whole width and about 88 % of the height, like application icons: with the
# margins of the Windows folder icon it looked small and pale next to them on the desktop.
GEOMETRY = {
    16: (0, 16, 1, 3, 5, 15, 6, 8, 1.5, 4),
    20: (0, 20, 1, 3, 6, 19, 8, 10, 2, 4),
    24: (0, 24, 1, 4, 7, 23, 9, 12, 2, 5),
    32: (0, 32, 2, 5, 9, 30, 12, 15, 3, 6),
    40: (0, 40, 2, 6, 11, 38, 15, 19, 3.5, 7),
    48: (0, 48, 3, 8, 14, 45, 18, 23, 4, 9),
    64: (1, 63, 4, 10, 18, 61, 24, 31, 6, 12),
    96: (1, 95, 5, 15, 27, 91, 36, 47, 8, 18),
    256: (2, 254, 14, 40, 72, 242, 96, 124, 22, 48),
}

# Emblem zone on the front panel: width, height, vertical center (pixels).
# At 16, 20 and 24 px the zone falls on whole pixels: it frames the pixel patterns.
ZONE = {
    16: (10, 6, 10), 20: (12, 7, 12.5), 24: (14, 8, 15), 32: (20, 13, 19.5), 40: (26, 17, 24.5),
    48: (30, 19, 29.5), 64: (40, 27, 39.5), 96: (60, 40, 59), 256: (160, 106, 157),
}

STROKE_WIDTH = {16: 1, 20: 1, 24: 1, 32: 1, 40: 2, 48: 2, 64: 2, 96: 3, 256: 8}

# Masters drawn on a grid of cells (references/emblems.md): pixels per cell of the 16/20/24 px
# patterns (--sketch) and of the overrides (--override).
GRID_SCALE = {16: 1, 20: 1.25, 24: 1.5}
GRID_K = {32: 2, 40: 2, 48: 3, 64: 4, 96: 6, 256: 16}


def emblem_box(n: int, shape: str = "folder") -> tuple:
    """Box a freely drawn emblem is fitted into: the folder's zone (folder, drive); on a tile or
    a file, as wide as the zone and half the icon high (a square emblem: half the icon; a wide
    one keeps the width it has on a folder)."""
    if shape in ("tile", "file"):
        return ZONE[n][0], n / 2
    return ZONE[n][0], ZONE[n][1]


def zone_top_left(n: int, w: float, h: float) -> tuple:
    """Top-left corner, on whole pixels, of a w x h drawing centered in the emblem zone."""
    return math.floor((n - w) / 2), math.ceil(ZONE[n][2] - h / 2 - 0.5)


def gradient(ident, y0, y1, top, bottom, op_top=1, op_bottom=1) -> str:
    return (f'<linearGradient id="{ident}" x1="0" y1="{num(y0)}" x2="0" y2="{num(y1)}" '
            f'gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{top}" stop-opacity="{op_top}"/>'
            f'<stop offset="1" stop-color="{bottom}" stop-opacity="{op_bottom}"/></linearGradient>')


def rounded_rect(x0, y0, x1, y1, rt, rb) -> str:
    """Rectangle with top corners of radius rt and bottom corners of radius rb."""
    return (f"M{num(x0 + rt)},{num(y0)} H{num(x1 - rt)} A{num(rt)},{num(rt)} 0 0 1 {num(x1)},{num(y0 + rt)} "
            f"V{num(y1 - rb)} A{num(rb)},{num(rb)} 0 0 1 {num(x1 - rb)},{num(y1)} H{num(x0 + rb)} "
            f"A{num(rb)},{num(rb)} 0 0 1 {num(x0)},{num(y1 - rb)} V{num(y0 + rt)} "
            f"A{num(rt)},{num(rt)} 0 0 1 {num(x0 + rt)},{num(y0)} Z")


def back_path(n: int, inset: float = 0.0, geo=None, tab_corner=None) -> str:
    """Back of the folder with its tab; inset = half a stroke width, so that a stroke lands sharp.
    geo replaces the shared GEOMETRY row; tab_corner = (rx, ry) of the tab's top-left corner."""
    l, r, tab_top, back_top, _, bottom, a, b, rad, _ = geo or GEOMETRY[n]
    h = inset
    l, r, tab_top, back_top, bottom = l + h, r - h, tab_top + h, back_top + h, bottom - h
    rad = max(0.5, rad - h)
    if tab_corner:
        rx, ry = (max(0.5, v - h) for v in tab_corner)
    else:
        rx = ry = min(rad, back_top - tab_top)
    k = (b - a) * 0.55
    return (f"M{num(l + rx)},{num(tab_top)} H{num(a)} "
            f"C{num(a + k)},{num(tab_top)} {num(b - k)},{num(back_top)} {num(b)},{num(back_top)} "
            f"H{num(r - rad)} A{num(rad)},{num(rad)} 0 0 1 {num(r)},{num(back_top + rad)} "
            f"V{num(bottom - rad)} A{num(rad)},{num(rad)} 0 0 1 {num(r - rad)},{num(bottom)} "
            f"H{num(l + rad)} A{num(rad)},{num(rad)} 0 0 1 {num(l)},{num(bottom - rad)} "
            f"V{num(tab_top + ry)} A{num(rx)},{num(ry)} 0 0 1 {num(l + rx)},{num(tab_top)} Z")


def shadow_filter(ident, n, color, opacity) -> str:
    return (f'<filter id="{ident}" x="-25%" y="-25%" width="150%" height="160%">'
            f'<feDropShadow dx="0" dy="{num(n / 48)}" stdDeviation="{num(n / 64)}" '
            f'flood-color="{color}" flood-opacity="{opacity}"/></filter>')


def glow_filter(ident, n, color, strength) -> str:
    return (f'<filter id="{ident}" x="-30%" y="-30%" width="160%" height="160%">'
            f'<feGaussianBlur in="SourceAlpha" stdDeviation="{num(n / 40)}" result="blur"/>'
            f'<feFlood flood-color="{color}" flood-opacity="{strength}"/>'
            f'<feComposite in2="blur" operator="in" result="halo"/>'
            f'<feMerge><feMergeNode in="halo"/><feMergeNode in="SourceGraphic"/></feMerge></filter>')


# ── Emblems ─────────────────────────────────────────────────────────────────

def _fragment(el) -> str:
    """Shape or details without imposed colors: the style paints them.
    Fills are removed, except fill="none" which marks a stroke drawing; strokes take the
    group's color; a group keeps its other attributes (stroke width…)."""
    for sub in el.iter():
        if sub.get("fill") not in (None, "none"):
            del sub.attrib["fill"]
        if sub.get("stroke") not in (None, "none"):
            sub.set("stroke", "currentColor")
        if sub.get("style"):
            sub.set("style", re.sub(r"(^|;)\s*(fill|stroke)\s*:[^;]*", r"\1", sub.get("style")))
        sub.attrib.pop("id", None)
    return ET.tostring(el, encoding="unicode")


def read_emblem_svg(path: Path) -> dict:
    root = ET.parse(path).getroot()
    vb_raw = root.get("viewBox")
    if not vb_raw:
        raise ValueError(f"{path}: missing viewBox attribute")
    vb = [float(v) for v in vb_raw.replace(",", " ").split()]
    groups = {el.get("id"): el for el in root.iter() if el.get("id") in ("shape", "details")}
    if "shape" not in groups:
        raise ValueError(f'{path}: the element id="shape" is missing')
    box = root.get("data-box")
    return {
        "viewbox": vb,
        "shape": _fragment(groups["shape"]),
        "details": _fragment(groups["details"]) if "details" in groups else "",
        "box": tuple(float(v) for v in box.split()) if box else None,
    }


def pixel_drawing(pattern: dict) -> dict:
    """Pixel pattern: "#" = shape, any other character except "." and space = detail."""
    x0, y0 = pattern["origin"]
    shape, details = [], []
    for dy, line in enumerate(pattern["pattern"]):
        dx = 0
        while dx < len(line):
            char, end = line[dx], dx
            while end < len(line) and line[end] == char:
                end += 1
            if char not in ". ":
                (shape if char == "#" else details).append(
                    f'<rect x="{x0 + dx}" y="{y0 + dy}" width="{end - dx}" height="1"/>')
            dx = end
    width = max(len(line) for line in pattern["pattern"])
    return {"shape": "".join(shape), "details": "".join(details), "transform": "", "pixel": True,
            "box": (x0, y0, x0 + width, y0 + len(pattern["pattern"]))}


def is_grid(master: dict) -> bool:
    """A master drawn on a grid of cells: viewBox from 0 0, a whole number of cells, 12 at most."""
    x, y, w, h = master["viewbox"]
    return x == 0 and y == 0 and max(w, h) <= 12 and float(w).is_integer() and float(h).is_integer()


def vector_drawing(v: dict, n: int, box=None) -> dict:
    """Master drawing fitted into a box (default: the emblem zone), no distortion, centered in the zone."""
    x0, y0, w, h = v["viewbox"]
    zw, zh = box or ZONE[n][:2]
    cy = ZONE[n][2]
    s = min(zw / w, zh / h)
    tx, ty = n / 2 - (x0 + w / 2) * s, cy - (y0 + h / 2) * s
    return {"shape": v["shape"], "details": v["details"], "pixel": False, "scale": s, "tx": tx, "ty": ty,
            "transform": f"translate({num(tx)} {num(ty)}) scale({num(s)})", "box": (x0, y0, x0 + w, y0 + h)}


class Emblem:
    """Emblem folder: emblem.json (pixel patterns), master.svg (master), <size>.svg (overrides)."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.meta = json.loads((folder / "emblem.json").read_text(encoding="utf-8"))
        self.pixels = {int(k): v for k, v in self.meta.get("pixels", {}).items()}
        self.master = read_emblem_svg(folder / "master.svg")
        self.overrides = {int(p.stem): read_emblem_svg(p) for p in folder.glob("*.svg") if p.stem.isdigit()}

    def drawing(self, n: int, shape: str = "folder") -> dict:
        """The pattern, else the override, else the master fitted into the emblem box of the shape."""
        if n in self.pixels:
            return pixel_drawing(self.pixels[n])
        if n in self.overrides:
            o = self.overrides[n]
            zw, zh, cy = ZONE[n]
            box = o["box"] or (n / 2 - zw / 2, cy - zh / 2, n / 2 + zw / 2, cy + zh / 2)
            return {"shape": o["shape"], "details": o["details"], "transform": "", "pixel": False, "box": box}
        return vector_drawing(self.master, n, emblem_box(n, shape))


def find_emblem(root: Path, name: str) -> Emblem:
    for base in (root / "_source" / "emblems", SKILL / "assets" / "emblems"):
        if (base / name / "emblem.json").exists():
            return Emblem(base / name)
    sys.exit(f"Emblem not found: {name} (looked in _source/emblems and in the skill)")


# ── Painting the emblem ─────────────────────────────────────────────────────

def _within(transform: str, content: str) -> str:
    return f'<g transform="{transform}">{content}</g>' if transform else content


def paint_color(d, n, i, top, bottom, detail="#FFFFFF", shadow=None):
    """Colored emblem (gradient) with light details laid on top."""
    x0, y0, x1, y1 = d["box"]
    defs = [gradient(f"emb{i}", y0, y1, top, bottom)]
    shape = f'<g fill="url(#emb{i})" color="{bottom}">{d["shape"]}</g>'
    if n >= 64 and not d["pixel"]:
        defs.append(gradient(f"embr{i}", y0, y0 + (y1 - y0) * 0.5, "#FFFFFF", "#FFFFFF", 0.38, 0))
        # sheen on fills only: a transparent color leaves strokes untouched
        shape += f'<g fill="url(#embr{i})" color="transparent">{d["shape"]}</g>'
    group = _within(d["transform"], shape)
    if shadow and n >= 64 and not d["pixel"]:
        defs.append(shadow_filter(f"embs{i}", n, shadow, 0.4))
        group = f'<g filter="url(#embs{i})">{group}</g>'
    group += _within(d["transform"], f'<g fill="{detail}" color="{detail}">{d["details"]}</g>')
    return "".join(defs), group


def paint_mono(d, n, i, color, shadow=None, glow=None):
    """Single-color emblem with knocked-out details (the folder shows through)."""
    content = _within(d["transform"], f'<g fill="#FFFFFF" color="#FFFFFF">{d["shape"]}</g>'
                                      f'<g fill="#000000" color="#000000">{d["details"]}</g>')
    defs = [f'<mask id="embm{i}" maskUnits="userSpaceOnUse" x="0" y="0" width="{n}" height="{n}">{content}</mask>']
    glyph = f'<rect width="{n}" height="{n}" fill="{color}" mask="url(#embm{i})"/>'
    if shadow and n >= 48 and not d["pixel"]:
        defs.append(shadow_filter(f"embs{i}", n, *shadow))
        glyph = f'<g filter="url(#embs{i})">{glyph}</g>'
    if glow and n >= 48 and not d["pixel"]:
        defs.append(glow_filter(f"embg{i}", n, *glow))
        glyph = f'<g filter="url(#embg{i})">{glyph}</g>'
    return "".join(defs), glyph


def pixel_box(d) -> tuple:
    """Box of a drawing in icon pixels (vector drawings carry their own coordinate system)."""
    x0, y0, x1, y1 = d["box"]
    if not d["transform"]:
        return x0, y0, x1, y1
    s, tx, ty = d["scale"], d["tx"], d["ty"]
    return x0 * s + tx, y0 * s + ty, x1 * s + tx, y1 * s + ty


def paint_glow(d, n, i, top, bottom, glow=None, shadow=None):
    """Luminous emblem: diagonal gradient (light at the top left), knocked-out details, a soft
    round glow of its color behind it, kept inside the front panel, and from 48 px a dark drop
    shadow. glow, shadow = (color, opacity)."""
    x0, y0, x1, y1 = pixel_box(d)
    content = _within(d["transform"], f'<g fill="#FFFFFF" color="#FFFFFF">{d["shape"]}</g>'
                                      f'<g fill="#000000" color="#000000">{d["details"]}</g>')
    defs = [f'<linearGradient id="embd{i}" x1="{num(x0)}" y1="{num(y0)}" x2="{num(x1)}" y2="{num(y1)}" '
            f'gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{top}"/>'
            f'<stop offset="1" stop-color="{bottom}"/></linearGradient>',
            f'<mask id="embm{i}" maskUnits="userSpaceOnUse" x="0" y="0" width="{n}" height="{n}">{content}</mask>']
    body = ""
    if glow:
        cx, cy, r = (x0 + x1) / 2, (y0 + y1) / 2, 0.75 * max(x1 - x0, y1 - y0)
        defs.append(f'<radialGradient id="embh{i}" cx="{num(cx)}" cy="{num(cy)}" r="{num(r)}" '
                    f'gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{glow[0]}" stop-opacity="{glow[1]}"/>'
                    f'<stop offset="0.55" stop-color="{glow[0]}" stop-opacity="{num(glow[1] * 0.35)}"/>'
                    f'<stop offset="1" stop-color="{glow[0]}" stop-opacity="0"/></radialGradient>')
        body += (f'<g clip-path="url(#clip{i})"><rect width="{n}" height="{n}" fill="url(#embh{i})"/></g>')
    glyph = f'<rect width="{n}" height="{n}" fill="url(#embd{i})" mask="url(#embm{i})"/>'
    if shadow and n >= 48 and not d["pixel"]:
        defs.append(shadow_filter(f"embs{i}", n, *shadow))
        glyph = f'<g filter="url(#embs{i})">{glyph}</g>'
    return "".join(defs), body + glyph


# ── Folder ──────────────────────────────────────────────────────────────────

def folder_layers(n, i, back, front=None, paper=None, highlight=None, shade=None, stroke=None,
                  stroke_glow=None, glass=None, geo=None, front_radius=None, tab_corner=None):
    """Draws the folder. back, front, paper: plain color or (top, bottom) for a gradient.
    highlight: color of the light line at the top of the front. shade: (color, opacity) at its bottom.
    stroke: (color, width) of an outline. stroke_glow: (color, strength) of a halo around it.
    glass: dict(veil=(op_top, op_bottom), blur=px, edge=opacity) for a frosted glass front.
    geo, front_radius, tab_corner: a style's own folder shape (the emblem zones stay shared)."""
    l, r, tab_top, _, front_top, bottom, _, _, rad, paper_top = geo or GEOMETRY[n]
    defs, body = [], []

    def paint(name, value, y0, y1):
        if isinstance(value, tuple):
            defs.append(gradient(f"{name}{i}", y0, y1, *value))
            return f"url(#{name}{i})"
        return value

    e = stroke[1] if stroke else 0
    h = e / 2
    outline = f' stroke="{stroke[0]}" stroke-width="{e}" stroke-linejoin="round"' if stroke else ""
    rt = front_radius if front_radius is not None else (rad if n < 48 else rad * 0.75)
    front_d = rounded_rect(l + h, front_top + h, r - h, bottom - h, max(0.5, rt - h), max(0.5, rad - h))
    back_d = back_path(n, h, geo, tab_corner)
    margin = max(1, round(n * 12 / 256))
    paper_bottom = bottom - rad if not glass else front_top + (bottom - front_top) * 0.12

    defs.append(f'<path id="backp{i}" d="{back_d}" fill="{paint("back", back, tab_top, bottom)}"{outline}/>')
    body.append(f'<use href="#backp{i}"/>')
    if paper:
        defs.append(f'<rect id="paperp{i}" x="{l + margin}" y="{paper_top}" width="{r - l - 2 * margin}" '
                    f'height="{num(paper_bottom - paper_top)}" rx="{num(max(0.5, n * 8 / 256))}" '
                    f'fill="{paint("paper", paper, paper_top, front_top)}"/>')
        body.append(f'<use href="#paperp{i}"/>')
    defs.append(f'<clipPath id="clip{i}"><path d="{front_d}"/></clipPath>')
    if glass:
        defs.append(f'<filter id="blur{i}" x="-10%" y="-10%" width="120%" height="120%">'
                    f'<feGaussianBlur stdDeviation="{num(glass.get("blur", n / 36))}"/></filter>')
        defs.append(gradient(f"veil{i}", front_top, bottom, "#FFFFFF", "#FFFFFF", *glass["veil"]))
        below = f'<use href="#backp{i}"/>' + (f'<use href="#paperp{i}"/>' if paper else "")
        body.append(f'<g clip-path="url(#clip{i})"><g filter="url(#blur{i})">{below}</g>'
                    f'<rect x="{l}" y="{front_top}" width="{r - l}" height="{bottom - front_top}" fill="url(#veil{i})"/></g>')
        edge = max(1.0, n / 128)
        body.append(f'<path d="{rounded_rect(l + edge / 2, front_top + edge / 2, r - edge / 2, bottom - edge / 2, max(0.5, rt - edge / 2), max(0.5, rad - edge / 2))}" '
                    f'fill="none" stroke="#FFFFFF" stroke-opacity="{glass.get("edge", 0.4)}" stroke-width="{num(edge)}"/>')
    else:
        body.append(f'<path d="{front_d}" fill="{paint("front", front, front_top, bottom)}"{outline}/>')
    thick = max(1.0, n * 3 / 256)
    effects = []
    if highlight:
        effects.append(f'<rect x="{l}" y="{num(front_top + e)}" width="{r - l}" height="{num(thick)}" fill="{highlight}"/>')
    if shade:
        effects.append(f'<rect x="{l}" y="{num(bottom - e - thick)}" width="{r - l}" height="{num(thick)}" '
                       f'fill="{shade[0]}" opacity="{shade[1]}"/>')
    if effects:
        body.append(f'<g clip-path="url(#clip{i})">{"".join(effects)}</g>')
    if stroke and glass is None and e and stroke_glow:
        defs.append(glow_filter(f"strokeglow{i}", n, *stroke_glow))
        body.insert(0, f'<g filter="url(#strokeglow{i})" opacity=".9"><path d="{back_d}" fill="none"{outline}/></g>')
    return "".join(defs), "".join(body)


# ── Shapes other than the folder: application tile, file, drive ─────────────
# They take the materials of the style (back, front, highlight, outline…) like the folder, and
# the same emblems: an emblem is drawn once and moved to the middle of their face.

SHAPES = ("folder", "tile", "file", "drive")

# Tile (application, shortcut, system object): a rounded square spanning 95 % of the cell, as the
# application icons beside it do (margin: engine.tile_margin).
# size: margin, lip (band of the back left visible above the face), corner radius
TILE_GEOMETRY = {
    16: (1, 1, 3), 20: (1, 1, 4), 24: (1, 1, 5), 32: (1, 2, 6), 40: (1, 2, 8),
    48: (1, 3, 9), 64: (2, 4, 12), 96: (2, 6, 19), 256: (6, 16, 50),
}

# File: an upright sheet with its top-right corner folded, as high as the tile (engine.tile_margin
# above and below).
# size: left, right, top, bottom, lip, folded corner, corner radius
FILE_GEOMETRY = {
    16: (2, 14, 1, 15, 1, 4, 1.5), 20: (3, 17, 1, 19, 1, 5, 2), 24: (3, 21, 1, 23, 1, 6, 2),
    32: (3, 29, 1, 31, 2, 9, 3), 40: (4, 36, 1, 39, 2, 11, 3.5), 48: (5, 43, 1, 47, 3, 13, 4),
    64: (7, 57, 2, 62, 4, 17, 6), 96: (9, 87, 2, 94, 6, 26, 8), 256: (27, 229, 6, 250, 16, 67, 22),
}

# Drive: a flat box seen from the front, as wide as the tile (engine.tile_margin on each side), a
# light at its bottom right.
# Its face is as high as the folder's emblem zone needs: it takes the folders' emblems.
# size: top, bottom, lip, corner radius, light (x, y, side)
DRIVE_GEOMETRY = {
    16: (3, 13, 1, 2, (14, 11, 1)), 20: (4, 16, 1, 2.5, (17, 14, 1)), 24: (5, 19, 1, 3, (20, 15, 2)),
    32: (6, 26, 2, 4, (27, 21, 2)), 40: (8, 32, 2, 5, (34, 27, 2)), 48: (9, 39, 3, 6, (41, 32, 3)),
    64: (12, 52, 4, 8, (55, 43, 4)), 96: (18, 78, 6, 12, (82, 64, 6)), 256: (48, 208, 16, 32, (220, 172, 14)),
}


def centered(d, n, cy):
    """The drawing moved so that its box is centered on (n / 2, cy). A drawing made on whole
    pixels (pixel pattern, override) moves by whole pixels, so that it stays sharp."""
    x0, y0, x1, y1 = pixel_box(d)
    dx, dy = n / 2 - (x0 + x1) / 2, cy - (y0 + y1) / 2
    if not d["transform"]:
        dx, dy = math.ceil(dx - 0.5), math.ceil(dy - 0.5)
        return {**d, "transform": f"translate({dx} {dy})", "scale": 1, "tx": dx, "ty": dy}
    tx, ty = d["tx"] + dx, d["ty"] + dy
    return {**d, "tx": tx, "ty": ty, "transform": f"translate({num(tx)} {num(ty)}) scale({num(d['scale'])})"}


def _file_outline(l, r, top, bottom, fold, rad) -> str:
    """The file's sheet: a rounded rectangle whose top-right corner is cut by the fold."""
    return (f"M{num(l + rad)},{num(top)} H{num(r - fold)} L{num(r)},{num(top + fold)} V{num(bottom - rad)} "
            f"A{num(rad)},{num(rad)} 0 0 1 {num(r - rad)},{num(bottom)} H{num(l + rad)} "
            f"A{num(rad)},{num(rad)} 0 0 1 {num(l)},{num(bottom - rad)} V{num(top + rad)} "
            f"A{num(rad)},{num(rad)} 0 0 1 {num(l + rad)},{num(top)} Z")


def shape_layers(shape, n, i, back, front=None, paper=None, highlight=None, shade=None, stroke=None,
                 stroke_glow=None, glass=None, flap=None, light=None, **_folder_only):
    """Draws a tile, a file or a drive with the materials a style gives folder_layers (paper and
    the folder-only arguments are ignored), plus flap = color of the file's folded corner (default:
    a lighter back) and light = (color, halo color or None) of the drive's light.
    Returns defs, body and the vertical center of the face, where the emblem goes."""
    defs, layers = [], []

    def paint(name, value, y0, y1):
        if isinstance(value, tuple):
            defs.append(gradient(f"{name}{i}", y0, y1, *value))
            return f"url(#{name}{i})"
        return value

    e = stroke[1] if stroke else 0
    h = e / 2   # half a stroke: the outline lands sharp
    outline = f' stroke="{stroke[0]}" stroke-width="{e}" stroke-linejoin="round"' if stroke else ""
    if shape == "file":
        l, r, top, bottom, lip, fold, rad = FILE_GEOMETRY[n]
        rr = max(0.5, rad - h)
        back_d = _file_outline(l + h, r - h, top + h, bottom - h, fold, rr)
        face_d = _file_outline(l + h, r - h, top + lip + h, bottom - h, fold, rr)
        fr = max(0.5, rad / 2)   # the folded corner: a triangle, its inner corner rounded
        x, y = r - h - fold, top + h
        flap_d = (f"M{num(x)},{num(y)} L{num(r - h)},{num(y + fold)} H{num(x + fr)} "
                  f"A{num(fr)},{num(fr)} 0 0 1 {num(x)},{num(y + fold - fr)} Z")
        cy = (top + lip + bottom) / 2 + fold * 0.2   # middle of the free part of the face, below the fold
    else:
        if shape == "tile":
            m, lip, rad = TILE_GEOMETRY[n]
            l, r, top, bottom = m, n - m, m, n - m
            cy = (n + lip) / 2
        else:
            top, bottom, lip, rad, _ = DRIVE_GEOMETRY[n]
            l, r = tile_margin(n), n - tile_margin(n)
            cy = (top + lip + bottom) / 2
        rr = max(0.5, rad - h)
        back_d = rounded_rect(l + h, top + h, r - h, bottom - h, rr, rr)
        face_d = rounded_rect(l + h, top + lip + h, r - h, bottom - h, rr, rr)
    face_top = top + lip

    defs.append(f'<path id="backp{i}" d="{back_d}" fill="{paint("back", back, top, bottom)}"{outline}/>')
    layers.append(f'<use href="#backp{i}"/>')
    if shape == "file":   # the face follows the fold of the sheet
        defs.append(f'<clipPath id="sheet{i}"><path d="{back_d}"/></clipPath>'
                    f'<clipPath id="clip{i}" clip-path="url(#sheet{i})"><path d="{face_d}"/></clipPath>')
    else:
        defs.append(f'<clipPath id="clip{i}"><path d="{face_d}"/></clipPath>')
    if glass:
        defs.append(f'<filter id="blur{i}" x="-10%" y="-10%" width="120%" height="120%">'
                    f'<feGaussianBlur stdDeviation="{num(glass.get("blur", n / 36))}"/></filter>')
        defs.append(gradient(f"veil{i}", face_top, bottom, "#FFFFFF", "#FFFFFF", *glass["veil"]))
        edge = max(1.0, n / 128)
        layers.append(f'<g clip-path="url(#clip{i})"><g filter="url(#blur{i})"><use href="#backp{i}"/></g>'
                      f'<rect x="{l}" y="{face_top}" width="{r - l}" height="{bottom - face_top}" fill="url(#veil{i})"/>'
                      f'<path d="{face_d}" fill="none" stroke="#FFFFFF" stroke-opacity="{glass.get("edge", 0.4)}" '
                      f'stroke-width="{num(2 * edge)}"/></g>')
    else:
        face = f'<path d="{face_d}" fill="{paint("front", front, face_top, bottom)}"{outline}/>'
        layers.append(f'<g clip-path="url(#sheet{i})">{face}</g>' if shape == "file" else face)
    thick = max(1.0, n * 3 / 256)
    effects = []
    if highlight:
        effects.append(f'<rect x="{l}" y="{num(face_top + e)}" width="{r - l}" height="{num(thick)}" fill="{highlight}"/>')
    if shade:
        effects.append(f'<rect x="{l}" y="{num(bottom - e - thick)}" width="{r - l}" height="{num(thick)}" '
                       f'fill="{shade[0]}" opacity="{shade[1]}"/>')
    if effects:
        layers.append(f'<g clip-path="url(#clip{i})">{"".join(effects)}</g>')
    if shape == "file":
        base = back[0] if isinstance(back, tuple) else back
        lighter = (mix(base, "#FFFFFF", 0.3), base) if base.startswith("#") else "rgba(255,255,255,0.35)"
        fill = paint("flap", flap or lighter, top, top + fold)
        layers.append(f'<path d="{flap_d}" fill="{fill}"{outline}/>')
    if shape == "drive" and light:
        lx, ly, side = DRIVE_GEOMETRY[n][4]
        color, halo = light
        if halo and n >= 48:   # a halo around the light, as around a luminous emblem
            defs.append(f'<radialGradient id="led{i}" cx="{num(lx + side / 2)}" cy="{num(ly + side / 2)}" '
                        f'r="{num(side * 2.4)}" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{halo}" '
                        f'stop-opacity="0.6"/><stop offset="1" stop-color="{halo}" stop-opacity="0"/></radialGradient>')
            layers.append(f'<g clip-path="url(#clip{i})"><rect width="{n}" height="{n}" fill="url(#led{i})"/></g>')
        layers.append(f'<rect x="{lx}" y="{ly}" width="{side}" height="{side}" rx="{num(side / 2 if n >= 32 else 0)}" '
                      f'fill="{color}"/>')
    if stroke and stroke_glow and not glass:
        defs.append(glow_filter(f"strokeglow{i}", n, *stroke_glow))
        layers.insert(0, f'<g filter="url(#strokeglow{i})" opacity=".9"><path d="{back_d}" fill="none"{outline}/></g>')
    return "".join(defs), "".join(layers), cy


def carrier(shape, n, i, d, light=None, flap=None, **materials):
    """Draws what carries the emblem (the folder or another shape) with a style's materials and
    returns its defs, its body and the emblem moved onto its face."""
    if shape == "folder":
        df, bf = folder_layers(n, i, **materials)
        return df, bf, d
    df, bf, cy = shape_layers(shape, n, i, flap=flap, light=light, **materials)
    return df, bf, centered(d, n, cy)


# ── Styles ──────────────────────────────────────────────────────────────────
# A style is a function (n, color, drawing, ident, shape) -> (defs, body): it chooses the
# materials, carrier() draws the folder or the other shape with them, a paint_* function the emblem.

def style_flat(n, c, d, i, shape="folder"):
    ink = tone(c, L=0.34)
    df, bf, d = carrier(shape, n, i, d, back=tone(c, L=0.48), front=tone(c, L=0.62), light=(ink, None))
    de, be = paint_mono(d, n, i, ink)
    return df + de, bf + be


# Folder shape of the obsidian style, measured on a reference application icon (256 px SVG): front panel from y = 52,
# radii of 30 (32 for the front's top corners), long rounded tab (corner 56 x 28, slope 70 to 112).
# size: left, right, tab top, back top, front top, bottom, tab end, back start, radius, (no paper)
OBSIDIAN_GEOMETRY = {
    16: (0, 16, 1, 2, 3, 15, 4, 7, 2, 0),
    20: (0, 20, 1, 3, 4, 19, 5, 9, 2.5, 0),
    24: (0, 24, 1, 3, 5, 23, 7, 10, 3, 0),
    32: (0, 32, 2, 4, 7, 30, 9, 14, 4, 0),
    40: (0, 40, 2, 5, 8, 38, 11, 17, 4.5, 0),
    48: (0, 48, 2, 7, 10, 46, 13, 21, 5.5, 0),
    64: (0, 64, 3, 9, 13, 61, 18, 28, 7.5, 0),
    96: (0, 96, 5, 13, 20, 91, 26, 42, 11, 0),
    256: (0, 256, 13, 35, 52, 243, 70, 112, 30, 0),
}
OBSIDIAN_FRONT_RADIUS = {16: 2, 20: 2.5, 24: 3, 32: 4, 40: 5, 48: 6, 64: 8, 96: 12, 256: 32}
OBSIDIAN_BACK, OBSIDIAN_FRONT, OBSIDIAN_EDGE = ("#4A4A4F", "#3F3F44"), ("#2C2C31", "#060607"), "#5A5A5F"
OBSIDIAN_FLAP = ("#7C7C82", "#58585D")


def style_obsidian(n, c, d, i, shape="folder"):
    """Charcoal back, near-black glossy front with a light top edge, luminous emblem in the color
    with a soft round glow (from 24 px) and a dark drop shadow (from 48 px). Folder shape and
    colors measured on a reference application icon."""
    df, bf, d = carrier(shape, n, i, d, back=OBSIDIAN_BACK, front=OBSIDIAN_FRONT,
                        highlight=OBSIDIAN_EDGE if n >= 20 else None, geo=OBSIDIAN_GEOMETRY[n],
                        front_radius=OBSIDIAN_FRONT_RADIUS[n], tab_corner=(56 * n / 256, 28 * n / 256),
                        flap=OBSIDIAN_FLAP, light=(tone(c, L=0.80, chroma=1.3), tone(c, L=0.60, chroma=1.6)))
    # saturated, not pastel: lighter than ~0.78 most hues lose their chroma in sRGB
    if n >= 32:
        top, bottom = tone(c, L=0.76, chroma=1.3), tone(c, L=0.60, chroma=1.5)
    else:
        top, bottom = tone(c, L=0.74, chroma=1.3), tone(c, L=0.62, chroma=1.5)
    glow = (tone(c, L=0.60, chroma=1.6), 0.45 if n >= 32 else 0.25) if n >= 24 else None
    de, be = paint_glow(d, n, i, top, bottom, glow, shadow=(tone(c, L=0.22, chroma=0.8), 0.6))
    return df + de, bf + be


# ── shared tile geometry ───────────────────────────────

def rgba(color, alpha):
    r, g, b = (round(v * 255) for v in hex_rgb(color))
    return f"rgba({r},{g},{b},{num(alpha)})"


def face_of(shape, n, geo=None):
    """Face of a shape at n px, where the emblem lies: left, right, top, bottom, emblem center y."""
    if shape == "folder":
        l, r, _, _, front_top, bottom = (geo or GEOMETRY[n])[:6]
        return l, r, front_top, bottom, ZONE[n][2]
    if shape == "tile":
        m, lip, _ = TILE_GEOMETRY[n]
        return m, n - m, m + lip, n - m, (n + lip) / 2
    if shape == "drive":
        top, bottom, lip, _, _ = DRIVE_GEOMETRY[n]
        return tile_margin(n), n - tile_margin(n), top + lip, bottom, (top + lip + bottom) / 2
    l, r, top, bottom, lip, fold, _ = FILE_GEOMETRY[n]
    return l, r, top + lip, bottom, (top + lip + bottom) / 2 + fold * 0.2


def filtered(fid, content, primitives, height="120%"):
    """The content drawn through a filter (sRGB, so that flood colors stay exact): (defs, body)."""
    return (f'<filter id="{fid}" x="-10%" y="-10%" width="120%" height="{height}" '
            f'color-interpolation-filters="sRGB">{primitives}</filter>', f'<g filter="url(#{fid})">{content}</g>')


STYLES = {
    "flat": ("flat fills, no gradient or effect, tone-on-tone emblem", style_flat),
    "obsidian": ("charcoal and black glossy folder, luminous emblem in the color", style_obsidian),
}

# The material style lowpoly lives in its
# own module; they use this module's helpers, passed as its namespace.
import styles_material  # noqa: E402
STYLES.update(styles_material.make(globals()))
# captiva, after the Captiva icon theme; its mapped icons are the theme's own pictures (theme_import)
import styles_captiva  # noqa: E402
from theme_import import import_icon  # noqa: E402
STYLES.update(styles_captiva.make(globals()))
# squircle, after the Captiva theme's original preview; it draws folders, files and drives at a
# smaller size of their own on its tile: style -> {size: (inner size, scale)}
import styles_squircle  # noqa: E402
STYLES.update(styles_squircle.make(globals()))
INNER_SIZE = dict(styles_squircle.INNER_SIZE)
import styles_round  # noqa: E402
STYLES.update(styles_round.make(globals()))
import styles_advanced  # noqa: E402
STYLES.update(styles_advanced.make(globals()))
# graphic styles (artdeco, longshadow, linocut, ukiyo, stamp): looks of posters and prints
import styles_graphic  # noqa: E402
STYLES.update(styles_graphic.make(globals()))
# object styles (clapper): the tile drawn as a real object, a clapperboard
import styles_objects  # noqa: E402
STYLES.update(styles_objects.make(globals()))
# Conventional folder styles. The native vector sets also handle the folder shape.
import styles_folders  # noqa: E402
STYLES.update(styles_folders.make(globals()))
FOLDER_STYLES = frozenset(styles_folders.NAMES)
# hue sweeps: eight styles draw the color across three neighboring hues (after every registration)
import styles_hues  # noqa: E402
styles_hues.apply(STYLES, globals())
import styles_drawn  # noqa: E402
STYLES.update(styles_drawn.make(globals()))
import styles_material_lab  # noqa: E402
STYLES.update(styles_material_lab.make(globals()))
import eclat  # noqa: E402
import finishes  # noqa: E402
import styles_vitrail3d  # noqa: E402
STYLES.update(styles_vitrail3d.make(globals()))
import styles_atelier  # noqa: E402
STYLES.update(styles_atelier.make(globals()))
BLENDER_STYLES = set(styles_material_lab.STYLES) | set(eclat.STYLES)
OBJECT_STYLES = BLENDER_STYLES | set(styles_atelier.STYLES)


# Style modules own the renderer list. Only named presets enter automatic builds.
PRESETS = ("artdeco3d-laque", "forge-anodisation-laque", *(s + "-laque" for s in eclat.LACQUER))
CATALOG = tuple(sorted((*STYLES, *PRESETS)))


def archived(root, key):
    return not (root / key).is_dir() and (root / "_archive" / key).is_dir()


def offered_styles(root):
    """Include saved catalog styles before their first build. Never revive archived folders."""
    if (root / "_archive").is_dir():
        saved = set(load_series(root).get("styles", ()))
        available = {key for key in CATALOG if key in saved and not archived(root, key)}
        for path in root.iterdir():
            if path.name in STYLES or path.name in PRESETS:
                if path.is_dir() and any(path.glob("*.ico")):
                    available.add(path.name)
        return sorted(available)
    return list(CATALOG)


def series_folders(root, series):
    folders = series.get("styles")
    if not folders:
        return None
    active = [key for key in folders if known_style(key) and not archived(root, key)]
    if not active:
        sys.exit("No supported, unarchived styles remain. Select active styles with --style-folders.")
    return active


def prepare_objects(root, jobs, imports, force=False):
    """Prepare models and native Atelier drawings once for builds, comparisons and prototype sheets."""
    return finishes.prepare(sys.modules[__name__], root, jobs, imports, force)


def prepare_models(root, jobs, imports, force=False):
    """Render the distinct source scenes, including any needed for optical layers."""
    jobs = list(jobs)
    objects = styles_material_lab.prepare(root, jobs, imports, force)
    objects.update(styles_atelier.prepare(globals(), root, jobs, imports))
    objects.update(styles_vitrail3d.prepare(root, jobs, imports, force))
    return objects


def known_style(key):
    return key in STYLES or finishes.split(key) is not None


def style_description(key):
    return finishes.description(key) if finishes.split(key) else STYLES[key][0]


def icon_svg(n: int, style: str, color: str, emb: Emblem, shape: str = "folder", name: str = "",
             *, material_map: bool = False) -> str:
    """One size of an icon: the style draws the shape (folder, tile, file or drive) and the emblem.
    The drawing carries the icon's name (d["icon"]) for styles that look something up per icon.
    An icon meant for a folder (shape "folder", the default) is drawn as an application tile, the
    emblem alone on the style's tile, except in FOLDER_STYLES and the native vector sets."""
    if shape == "folder" and style not in FOLDER_STYLES and style not in styles_drawn.STYLES:
        shape = "tile"
    d = {**emb.drawing(n, shape), "icon": name}
    if material_map:
        if style != "pcb":
            raise ValueError(f"No material map for {style}")
        d["material_map"] = True
    if style in styles_atelier.STYLES and hasattr(emb, "folder"):
        d["emblem"] = emb.folder.name
    inner = INNER_SIZE.get(style, {}).get(n)
    if inner and shape != "tile":   # the shape's own drawing at the smaller size, for the style to set on its tile
        d = {**d, "inner": emb.drawing(inner[0], shape)}
    defs, content = STYLES[style][1](n, color, d, f"-{n}", shape)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{n}" height="{n}" viewBox="0 0 {n} {n}">'
            f'<defs>{defs}</defs>{content}</svg>')


# ── Series, building, comparison ────────────────────────────────────────────

def load_series(root: Path) -> dict:
    f = root / "_source" / "series.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    return {"style": "obsidian", "sizes": list(FOLDER_SIZES), "icons": {}}


def save_series(root: Path, series: dict) -> None:
    f = root / "_source" / "series.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(series, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


BUILD_CACHE = Path("_source") / ".build-cache.json"


def _load_build_cache(root: Path) -> dict:
    f = root / BUILD_CACHE
    if f.is_file():
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, ValueError):
            pass
    return {}


def _save_build_cache(root: Path, cache: dict) -> None:
    f = root / BUILD_CACHE
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(cache, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def _build_fingerprint(sizes, svg_texts: dict[int, str], preview: bool) -> str:
    h = hashlib.sha256()
    h.update(json.dumps({"sizes": list(sizes), "preview": preview, "renderer": renderer()}).encode("utf-8"))
    for n in sorted(svg_texts):
        h.update(f"\0{n}\0".encode("utf-8"))
        h.update(svg_texts[n].encode("utf-8"))
    return h.hexdigest()


def build_icons(root: Path, jobs: list[tuple[str, str, dict, Path | None, bool]], sizes,
                force: bool = False, png: int | None = None) -> list[Path]:
    """Builds one or more icons in a single batched engine.render() call, skipping icons whose
    generated SVGs and output files are unchanged unless force is True. With png, also writes
    <out>/PNG/<Name>.png: the largest drawing rendered at png px, for a gallery (an up-to-date
    icon still gets its PNG when the file is missing)."""
    cache = _load_build_cache(root)
    cache_dirty = False
    emblems: dict[str, Emblem] = {}
    render_items = []
    png_items = []
    pending = []
    results: list[Path] = []
    objects = prepare_objects(
        root, ((s, n, e) for n, s, e, _, _ in jobs), load_series(root).get("imports", {}), force)

    for job_idx, (name, style, entry, out, preview) in enumerate(jobs):
        out_dir = out or root
        ico = out_dir / f"{name}.ico"
        results.append(ico)
        sheet = (root / "_source" / name / "preview.png") if preview else None
        obj = objects.get((style, name))
        if obj:
            fp = _build_fingerprint(sizes, {0: f"{style}/{obj.folder.name}/{png}"}, preview)
        else:
            emb_name = entry["emblem"]
            if emb_name not in emblems:
                emblems[emb_name] = find_emblem(root, emb_name)
            emb = emblems[emb_name]
            shape = entry.get("shape", "folder")
            svg_texts = {n: icon_svg(n, style, entry["color"], emb, shape, name) for n in GEOMETRY}
            fp = _build_fingerprint(sizes, svg_texts, preview)
        try:
            cache_key = ico.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            cache_key = str(ico.resolve())
        png_file = out_dir / "PNG" / f"{name}.png"
        up_to_date = not force and cache.get(cache_key) == fp and ico.is_file() and (not sheet or sheet.is_file())
        if png and (not up_to_date or not png_file.is_file()):
            if obj:
                png_file.parent.mkdir(parents=True, exist_ok=True)
                obj.frames([png])[png].save(png_file, optimize=True)
            else:
                png_items.append((png_file, (job_idx, "png"), png, svg_texts[max(svg_texts)]))
        if up_to_date:
            print(f"{ico}  (up to date, style {style})")
            continue
        if preview:
            svg_dir = root / "_source" / name / "svg"
            svg_dir.mkdir(parents=True, exist_ok=True)
            for n in GEOMETRY:
                text = obj.svg(n) if obj else svg_texts[n]
                (svg_dir / f"{name}-{n}.svg").write_text(text, encoding="utf-8")
        if not obj:
            for t in sizes:
                render_items.append(((job_idx, t), t, source_for(t, svg_texts)))
        pending.append((job_idx, name, style, ico, sheet, cache_key, fp))

    if pending:
        rendered = render(render_items)
        for job_idx, name, style, ico, sheet, cache_key, fp in pending:
            obj = objects.get((style, name))
            images = obj.frames(sizes) if obj else {t: rendered[(job_idx, t)] for t in sizes}
            ico.parent.mkdir(parents=True, exist_ok=True)
            write_ico(ico, images)
            if sheet:
                sheet.parent.mkdir(parents=True, exist_ok=True)
                icon_sheet(images, sheet)
            cache[cache_key] = fp
            cache_dirty = True
            print(f"{ico}  ({ico.stat().st_size // 1024} KB, style {style})" + (f" ; preview: {sheet}" if sheet else ""))
    if png_items:
        pictures = render([(key, n, svg) for _, key, n, svg in png_items], png_supersample(png))
        for png_file, key, _, _ in png_items:
            png_file.parent.mkdir(parents=True, exist_ok=True)
            pictures[key].save(png_file, optimize=True)
        print(f"{len(png_items)} PNG of {png} px (PNG/ next to the icons)")

    if cache_dirty:
        _save_build_cache(root, cache)
    return results


def build_icon(root: Path, name: str, style: str, entry: dict, sizes, out: Path | None = None,
               preview: bool = True, force: bool = False, png: int | None = None) -> Path:
    """Builds <out>/<Name>.ico (out: the icons folder, or a style's folder). With preview, the SVG
    of every size and the control sheet go to _source/<Name>/; without, no sheet is written.
    With png, also <out>/PNG/<Name>.png at png px."""
    return build_icons(root, [(name, style, entry, out, preview)], sizes, force=force, png=png)[0]


def sheet_backgrounds(root: Path) -> tuple:
    """White, then the user's desktop and File Explorer backgrounds (environment.py) when known."""
    from prototype import _rgb, user_backgrounds
    found = [_rgb(c) for c in user_backgrounds(root)]
    return tuple([(255, 255, 255)] + [c for c in found if c != (255, 255, 255)])


def compare(root: Path, name: str, entry: dict, styles=None) -> Path:
    emb = find_emblem(root, entry["emblem"])
    views = (16, 24, 32, 48, 96, 256)
    if not styles:
        styles = offered_styles(root)
        import emblem_3d
        try:
            emblem_3d.blender_exe()
        except SystemExit:
            print("Blender unavailable. Skipping modeled styles in the general comparison.")
            styles = [s for s in styles if s.partition("-")[0] not in BLENDER_STYLES]
        if any(s.partition("-")[0] in eclat.STYLES for s in styles):
            try:
                styles_vitrail3d.cutter(root)
            except RuntimeError as err:
                print(f"Skipping Eclat styles in the general comparison. {err}")
                styles = [s for s in styles if s.partition("-")[0] not in eclat.STYLES]
    if not styles:
        sys.exit("No active styles available for comparison.")
    shape = entry.get("shape", "folder")
    objects = prepare_objects(
        root, ((s, name, entry) for s in styles), load_series(root).get("imports", {}))
    rendered = render([((s, n), n, icon_svg(n, s, entry["color"], emb, shape, name))
                       for s in styles if (s, name) not in objects for n in views])
    sets = {}
    for s in styles:
        obj = objects.get((s, name))
        sets[f"{s}: {style_description(s)}"] = obj.frames(views) if obj else {n: rendered[(s, n)] for n in views}
    out = root / "_source" / name / "styles.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    comparison_sheet(sets, out, backgrounds=sheet_backgrounds(root))
    print(f"Style comparison: {out}")
    return out


def sketch(root: Path, name: str, force: bool, shape: str = "folder", threshold: float = 0.5) -> None:
    """Drafts the pixel patterns (16, 20, 24 px) by thresholding the master: a grid master at 1,
    1.25 and 1.5 pixel per cell (exact at 16 px), a free one fitted into the emblem box of the
    shape. A starting point to retouch, except a grid master at 16 px."""
    emb = find_emblem(root, name)
    x0, y0, w, h = emb.master["viewbox"]
    grid = is_grid(emb.master)
    items, dims = [], {}
    for n in (16, 20, 24):
        s = GRID_SCALE[n] if grid else min(b / v for b, v in zip(emblem_box(n, shape), (w, h)))
        pw, ph = max(1, round(w * s)), max(1, round(h * s))
        dims[n], m = (pw, ph), max(pw, ph)
        move = f"translate({num(-x0 * s)} {num(-y0 * s)}) scale({num(s)})"
        for layer in ("shape", "details"):
            items.append(((n, layer), m, f'<svg xmlns="{SVG_NS}" width="{m}" height="{m}" viewBox="0 0 {m} {m}">'
                                         f'<g transform="{move}"><g fill="#000" color="#000">{emb.master[layer]}</g>'
                                         f'</g></svg>'))
    rendered = render(items)
    patterns, t = {}, threshold * 255
    for n in (16, 20, 24):
        pw, ph = dims[n]
        layer_shape, layer_details = rendered[(n, "shape")], rendered[(n, "details")]
        lines = []
        for y in range(ph):
            line = ""
            for x in range(pw):
                a_s, a_d = layer_shape.getpixel((x, y))[3], layer_details.getpixel((x, y))[3]
                line += "+" if a_d >= t and a_s >= t else ("#" if a_s >= t else ".")
            lines.append(line)
        ox, oy = zone_top_left(n, pw, ph)
        patterns[str(n)] = {"origin": [ox, oy], "pattern": lines}
        print(f"{n} px ({pw} x {ph}), origin ({ox}, {oy}):\n  " + "\n  ".join(lines))
    if emb.pixels and not force:
        print("Existing patterns kept (--force to replace them).")
        return
    emb.meta["pixels"] = patterns
    (emb.folder / "emblem.json").write_text(json.dumps(emb.meta, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")
    print(f"Patterns written to {emb.folder / 'emblem.json'}: retouch them pixel by pixel.")


def new_emblem(root: Path, name: str) -> None:
    """Copies the template emblem to _source/emblems/<name> and renames it."""
    dst = root / "_source" / "emblems" / name
    if dst.exists():
        sys.exit(f"{dst} already exists: choose another emblem name.")
    shutil.copytree(SKILL / "assets" / "emblems" / "_template", dst)
    meta = json.loads((dst / "emblem.json").read_text(encoding="utf-8"))
    meta.update(name=name, description="(describe the drawing)", license="original work", pixels={})
    (dst / "emblem.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Emblem created: {dst}\nNext: redraw master.svg (generous viewBox), then --fit {name}, "
          f"--sketch {name}, and retouch the patterns in emblem.json.")


def fit(root: Path, name: str) -> None:
    """Shrinks the viewBox of master.svg to what it actually draws (the zone fitting relies on it)."""
    emb = find_emblem(root, name)
    path = emb.folder / "master.svg"
    text = path.read_text(encoding="utf-8")
    x, y, w, h = tight_box(text, emb.master["viewbox"])
    path.write_text(re.sub(r'''viewBox=(["'])[^"']*\1''', f'viewBox="{num(x)} {num(y)} {num(w)} {num(h)}"',
                           text, count=1), encoding="utf-8")
    print(f"{path}: viewBox = {num(x)} {num(y)} {num(w)} {num(h)}")


OVERRIDE_SIZES = (32, 40, 48, 64, 96, 256)


def make_override(root: Path, name: str, size: str, shape: str = "folder", force: bool = False) -> None:
    """Writes <size>.svg, or one per size from 32 to 256 with "all". A grid master is placed at a
    whole number of pixels per cell, its box on whole pixels: ready to use. A free master is
    fitted into the emblem box of the shape: a starting point to redraw on whole pixels."""
    emb = find_emblem(root, name)
    sizes = OVERRIDE_SIZES if size == "all" else (int(size),)
    x0, y0, w, h = emb.master["viewbox"]
    grid = is_grid(emb.master)
    for n in sizes:
        if n not in ZONE:
            sys.exit(f"No emblem zone for {n} px (sizes: {', '.join(map(str, ZONE))})")
        out = emb.folder / f"{n}.svg"
        if out.exists() and not force:
            print(f"{out.name} exists: kept (--force to replace it)")
            continue
        s = GRID_K[n] if grid else min(b / v for b, v in zip(emblem_box(n, shape), (w, h)))
        bw, bh = w * s, h * s
        bx, by = zone_top_left(n, bw, bh) if grid else (round((n - bw) / 2), round(ZONE[n][2] - bh / 2))
        move = f"translate({num(bx - x0 * s)} {num(by - y0 * s)}) scale({num(s)})"
        note = (f"master.svg at {num(s)} pixels per cell, on whole pixels" if grid else
                "fitted from master.svg: redraw the edges on whole pixels, then rebuild")
        out.write_text(
            f'<svg xmlns="{SVG_NS}" viewBox="0 0 {n} {n}" data-box="{num(bx)} {num(by)} {num(bx + bw)} {num(by + bh)}">\n'
            f'  <!-- Override for {n} px: {note}. -->\n'
            f'  <g id="shape"><g transform="{move}">{emb.master["shape"]}</g></g>\n'
            f'  <g id="details"><g transform="{move}">{emb.master["details"]}</g></g>\n</svg>\n', encoding="utf-8")
        print(f"Override written: {out} ({num(bw)} x {num(bh)} px at ({num(bx)}, {num(by)}))")


def try_variants(root: Path, name: str, entry: dict, style: str, variants_file: str) -> Path:
    """Renders the icon with candidate pixel patterns, without touching the .ico or emblem.json.
    The JSON maps a label to patterns: {"label": {"16": {"origin": [x, y], "pattern": [...]}, ...}}."""
    emb = find_emblem(root, entry["emblem"])
    if style in OBJECT_STYLES:
        sys.exit("This style draws its own compact artwork. Use --prototype to inspect small sizes.")
    variants = {"current": {}, **json.loads(Path(variants_file).read_text(encoding="utf-8"))}
    views = (48, 32, 24, 20, 16)
    items = []
    for label, patterns in variants.items():
        v = copy.copy(emb)
        v.pixels = {**emb.pixels, **{int(k): p for k, p in patterns.items()}}
        items += [((label, n), n, icon_svg(n, style, entry["color"], v, entry.get("shape", "folder")))
                  for n in views]
    rendered = render(items)
    out = root / "_source" / name / "tries.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    comparison_sheet({label: {n: rendered[(label, n)] for n in views} for label in variants}, out,
                     views=views, zooms=((16, 8), (20, 8), (24, 8)), backgrounds=sheet_backgrounds(root))
    print(f"Variants: {out}")
    return out


def templates(out: Path) -> None:
    """One SVG per size: neutral folder, emblem zone in dashed red, pixel grid."""
    out.mkdir(parents=True, exist_ok=True)
    for n in GEOMETRY:
        l, r, tab_top, _, front_top, bottom, _, _, rad, _ = GEOMETRY[n]
        zw, zh, cy = ZONE[n]
        grid = "".join(f'<path d="M{k},0V{n}M0,{k}H{n}"/>' for k in range(n + 1)) if n <= 48 else ""
        side = n * 16 if n <= 48 else n * 2
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{side}" height="{side}" viewBox="0 0 {n} {n}">'
               f'<path d="{back_path(n)}" fill="#C9CED6"/>'
               f'<path d="{rounded_rect(l, front_top, r, bottom, rad, rad)}" fill="#E3E7ED"/>'
               f'<rect x="{num(n / 2 - zw / 2)}" y="{num(cy - zh / 2)}" width="{zw}" height="{zh}" fill="none" '
               f'stroke="#E5484D" stroke-width="{num(max(0.06, n / 400))}" stroke-dasharray="{num(n / 64)}"/>'
               f'<g stroke="#000" stroke-opacity=".12" stroke-width="{num(n / 600)}">{grid}</g></svg>')
        (out / f"zone-{n}.svg").write_text(svg, encoding="utf-8")
    print(f"Templates written to {out}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Windows icons (.ico) of a series, size by size.")
    ap.add_argument("names", nargs="*", help="icons to build (default: the whole series)")
    ap.add_argument("--root", help="icons folder (default: see paths.py)")
    ap.add_argument("--scope", choices=("project", "global"),
                    help="icons folder of the project (<current folder>/Icons) or the global one (<Pictures>/Icons)")
    ap.add_argument("--style", help="style or theme to use (and keep for the series); with style folders: "
                                    "build only that style")
    ap.add_argument("--style-folders", metavar="STYLES",
                    help="produce the series in several styles, each in its folder <root>/<style>/: a "
                         "comma-separated list, or all; kept in series.json (nothing is built)")
    ap.add_argument("--emblem", help="emblem of a new icon (or to change)")
    ap.add_argument("--color", help="icon color, e.g. #3E63DD")
    ap.add_argument("--shape", choices=SHAPES,
                    help="what carries the emblem: folder (default), tile (application), file or drive; "
                         "with --sketch and --override: the shape the emblem is drawn for")
    ap.add_argument("--prototype", nargs="*", metavar="STYLE",
                    help="build the named icons into _source/prototypes/ in the main style, or in the styles "
                         "named, and open the sheet (one icon, one style) or a comparison page; the series "
                         "and the style folders are left untouched")
    ap.add_argument("--no-open", action="store_true", help="with --prototype: do not open the result")
    ap.add_argument("--compare", nargs="*", metavar="STYLE",
                    help="sheet of the icons in every style, or in the styles named")
    ap.add_argument("--try", dest="try_file", metavar="VARIANTS_JSON",
                    help="compare candidate pixel patterns for one icon (nothing is overwritten)")
    ap.add_argument("--new-emblem", metavar="EMBLEM", help="start an emblem from the template")
    ap.add_argument("--fit", metavar="EMBLEM", help="shrink master.svg's viewBox to its drawing")
    ap.add_argument("--sketch", metavar="EMBLEM", help="draft the 16/20/24 px patterns of an emblem")
    ap.add_argument("--threshold", type=float, default=0.5,
                    help="with --sketch: coverage that makes a pixel (default 0.5; lower keeps thin lines)")
    ap.add_argument("--force", action="store_true", help="with --sketch, --override, or building: replace/rebuild even when up to date")
    ap.add_argument("--override", nargs=2, metavar=("EMBLEM", "SIZE"),
                    help="write the override of one size, or of every size from 32 to 256 with SIZE = all")
    ap.add_argument("--templates", metavar="DIR", help="write the design templates")
    catalog_options = ap.add_mutually_exclusive_group()
    catalog_options.add_argument("--effects", action="store_true", help="list available effects")
    catalog_options.add_argument("--styles", action="store_true", help="list the styles")
    catalog_options.add_argument("--list", action="store_true", help="list the icons in series.json and their build status")
    ap.add_argument("--json", action="store_true", help="with --styles, --effects or --list: machine-readable JSON output")
    ap.add_argument("--png", nargs="?", type=int, const=512, metavar="SIZE",
                    help="also write <folder>/PNG/<Name>.png, SIZE px (default 512), for a gallery")
    ap.add_argument("--renderer", choices=RENDERERS,
                    help="SVG renderer: auto or browser (Edge/Chrome, the default), or resvg (resvg-py, on request)")
    finishes.add_arguments(ap)
    a = ap.parse_args()
    options, strengths = finishes.arguments(a, ap)
    with eclat.controls(**options), finishes.intensity(strengths):
        return execute(a)


def execute(a) -> None:
    if a.renderer:
        os.environ[RENDERER_ENV] = a.renderer
    if a.png is not None and a.png < 16:
        sys.exit("--png: give a size of 16 px or more")
    root = paths.set_root(paths.resolve_root(a.root, a.scope))
    if not a.effects:
        import themes
        STYLES.update(themes.make(globals(), root))
    if a.style and not known_style(a.style):
        sys.exit(f"Unknown style or theme: {a.style} (list them with --styles)")

    if a.styles or a.effects:
        if a.effects:
            catalog = [("eclat", "stained glass, light reflections and metal joints"),
                       *finishes.EFFECTS.items()]
        else:
            catalog = [(key, style_description(key)) for key in offered_styles(root)]
        if a.json:
            print(json.dumps([{"name": name, "description": desc} for name, desc in catalog], indent=2))
        else:
            for name, desc in catalog:
                print(f"{name:9} {desc}")
        return
    if a.list:
        series = load_series(root)
        folders = series_folders(root, series)
        main_style = series.get("style", "obsidian")
        if folders and main_style not in folders:
            main_style = folders[0]
        active_styles = folders or [main_style]
        items = []
        for name, entry in series.get("icons", {}).items():
            shape = entry.get("shape", "folder")
            built = [s for s in active_styles if ((root / s / f"{name}.ico") if folders else (root / f"{name}.ico")).is_file()]
            items.append({
                "name": name,
                "emblem": entry.get("emblem"),
                "color": entry.get("color"),
                "shape": shape,
                "built": built,
                "missing": [s for s in active_styles if s not in built],
            })
        if a.json:
            print(json.dumps({"root": str(root), "style": main_style, "styles": active_styles, "icons": items}, indent=2))
        else:
            print(f"Icons folder: {paths.describe_root(root)}  (style: {main_style}"
                  + (f", folders: {', '.join(folders)}" if folders else "") + ")")
            if not items:
                print("No icons in series.json.")
            for it in items:
                status = f"{len(it['built'])}/{len(active_styles)} built"
                print(f"  {it['name']:20} {it['shape']:6} {it['emblem'] or '?':14} {it['color'] or '?':9} {status}")
        return
    if a.templates:
        templates(Path(a.templates))
        return
    if a.new_emblem:
        new_emblem(root, a.new_emblem)
        return
    if a.fit:
        fit(root, a.fit)
        return
    if a.sketch:
        sketch(root, a.sketch, a.force, a.shape or "folder", a.threshold)
        return
    if a.override:
        make_override(root, a.override[0], a.override[1], a.shape or "folder", a.force)
        return

    series = load_series(root)
    if a.style_folders:
        wanted = offered_styles(root) if a.style_folders == "all" else [s.strip() for s in a.style_folders.split(",")]
        if not wanted:
            sys.exit("No active styles available.")
        unknown = [s for s in wanted if not known_style(s)]
        if unknown:
            sys.exit(f"Unknown styles: {', '.join(unknown)} (list them with --styles)")
        main_style = series.get("style", wanted[0])
        if not known_style(main_style) or archived(root, main_style) or (a.style_folders == "all" and main_style not in wanted):
            main_style = wanted[0]
        series["style"] = main_style
        series["styles"] = [main_style] + [s for s in wanted if s != main_style]
        save_series(root, series)
        print(f"Style folders: {', '.join(series['styles'])} (main style: {main_style}, its previews in "
              f"_source/<Name>/). Build them with folder_icons.py [names] [--style <one of them>].")
        return
    changed = False
    for name in a.names:
        entry = series["icons"].setdefault(name, {})
        for key, val in (("emblem", a.emblem), ("color", a.color)):
            if val and entry.get(key) != val:
                entry[key] = val
                changed = True
        if a.shape and entry.get("shape", "folder") != a.shape:
            if a.shape == "folder":
                entry.pop("shape", None)   # the default is not written
            else:
                entry["shape"] = a.shape
            changed = True
        if "emblem" not in entry or "color" not in entry:
            sys.exit(f"{name}: give --emblem and --color to add it to the series")
        find_emblem(root, entry["emblem"])  # stops here, before a broken entry is saved
    names = a.names or list(series["icons"])
    if not names:
        sys.exit("Empty series: add an icon with  <Name> --emblem <emblem> --color <#RRGGBB>")
    print(f"Icons folder: {paths.describe_root(root)}")
    if a.prototype is not None:
        unknown = [s for s in a.prototype if not known_style(s)]
        if unknown:
            sys.exit(f"Unknown styles: {', '.join(unknown)} (list them with --styles)")
        if not a.names:
            sys.exit("--prototype needs the names of the icons to try")
        import prototype
        styles = a.prototype or [a.style or series.get("style", "obsidian")]
        prototype.run(sys.modules[__name__], root, {n: series["icons"][n] for n in names}, styles,
                      series.get("sizes", list(FOLDER_SIZES)), open_it=not a.no_open)
        return
    if a.try_file:
        if len(names) != 1:
            sys.exit("--try works on one icon: give its name")
        try_variants(root, names[0], series["icons"][names[0]], a.style or series.get("style", "obsidian"), a.try_file)
        return
    if a.compare is not None:
        unknown = [s for s in a.compare if not known_style(s)]
        if unknown:
            sys.exit(f"Unknown styles: {', '.join(unknown)} (list them with --styles)")
        for name in names:
            compare(root, name, series["icons"][name], a.compare or None)
        if changed:
            save_series(root, series)
        return
    sizes = series.get("sizes", list(FOLDER_SIZES))
    folders = series_folders(root, series)   # style folders: <root>/<style>/<Name>.ico for each style
    export = finishes.split(a.style) or (folders and a.style in styles_atelier.STYLES)
    if export and a.style not in (folders or []):
        # Export a finish or an unregistered Atelier style without changing existing series.
        build_icons(root, [(name, a.style, series["icons"][name], root / a.style, False)
                           for name in names], sizes, force=a.force, png=a.png)
        return
    if folders:
        if a.style and a.style not in folders:
            sys.exit(f"{a.style} is not among the series' styles ({', '.join(folders)}): add it with --style-folders")
        if changed:
            save_series(root, series)
        main_style = series.get("style", folders[0])
        if main_style not in folders:
            main_style = folders[0]
        imports = series.get("imports", {})
        draw_jobs = []
        for style in ([a.style] if a.style else folders):
            native = style in styles_drawn.STYLES or style in OBJECT_STYLES or finishes.split(style)
            mapped = {} if native else imports.get(style, {}).get("icons", {})
            for name in names:
                if name in mapped:      # the picture of a third-party theme, converted (theme_import.py)
                    import_icon(root, name, style, imports[style], sizes, root / style, a.png)
                else:
                    draw_jobs.append((name, style, series["icons"][name], root / style, style == main_style))
        if draw_jobs:
            build_icons(root, draw_jobs, sizes, force=a.force, png=a.png)
        return
    if not a.style and not known_style(series.get("style", "obsidian")):
        sys.exit("Unavailable series style. Choose a replacement with --style.")
    if a.style and a.style != series.get("style"):
        series["style"] = a.style
        changed = True
    if changed:
        save_series(root, series)
    style = series.get("style", "obsidian")
    build_icons(root, [(name, style, series["icons"][name], None, True) for name in names], sizes, force=a.force,
                png=a.png)


if __name__ == "__main__":
    main()
