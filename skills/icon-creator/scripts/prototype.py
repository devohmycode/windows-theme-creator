# -*- coding: utf-8 -*-
"""Prototypes: an icon (or a few) built in one or more styles into _source/prototypes/, shown to the
user before the series is built, without touching the style folders or series.json.

One icon in one style: a PNG sheet (every view on the user's backgrounds, small sizes zoomed),
opened in the default image viewer. Several icons or styles: an HTML page laid out for comparison,
opened in the default browser. The .ico files sit next to them, so the user can also try one for
real. folder_icons.py --prototype calls run().
"""
from __future__ import annotations

import base64
import html
import io
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import comparison_sheet, hex_rgb, render, source_for, write_ico  # noqa: E402

VIEWS = (256, 96, 48, 32, 24, 16)
ZOOMS = ((16, 6), (24, 4), (32, 3))
FALLBACK_BACKGROUNDS = ["#FFFFFF", "#191919"]


def user_backgrounds(root: Path) -> list:
    """The backgrounds icons are judged on: the user's desktop and File Explorer when known."""
    try:
        import environment
        found = environment.backgrounds(root)
        return found or FALLBACK_BACKGROUNDS
    except Exception as error:  # the environment probe is optional: a prototype must still show
        print(f"(user backgrounds unknown: {error}; white and dark used)")
        return FALLBACK_BACKGROUNDS


def _rgb(color: str) -> tuple:
    return tuple(round(c * 255) for c in hex_rgb(color))


def _uri(im) -> str:
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def open_file(path: Path) -> None:
    if hasattr(os, "startfile"):
        os.startfile(str(path))  # noqa: S606 - opens a local file the script just wrote
    else:
        print(f"Open it: {path}")


def render_icons(fi, root: Path, jobs: list, sizes) -> dict:
    """{(style, name): {size: image}} for jobs [(style, name, entry)], every size of the .ico."""
    from theme_import import picture, theme_sizes
    imports = fi.load_series(root).get("imports", {})
    items, out = [], {}
    # Render each native source once, even when multiple requested sizes use it.
    native = {n: n for n in fi.GEOMETRY}
    sources_for = {t: source_for(t, native) for t in sizes}
    wanted = sorted(set(sources_for.values()))
    objects = fi.prepare_objects(root, jobs, imports)
    for style, name, entry in jobs:
        if (style, name) in objects:
            out[style, name] = objects[style, name].frames(sizes)
            continue
        spec = {} if style in fi.styles_drawn.STYLES else imports.get(style, {})
        if name in spec.get("icons", {}):
            theme = root / spec["theme"]
            available = theme_sizes(theme)
            out[(style, name)] = {t: picture(theme, spec["icons"][name], t, available)[0] for t in sizes}
            continue
        emb = fi.find_emblem(root, entry["emblem"])
        shape = entry.get("shape", "folder")
        sources = {n: fi.icon_svg(n, style, entry["color"], emb, shape, name) for n in wanted}
        items += [((style, name, t), t, sources[n]) for t, n in sources_for.items()]
    for (style, name, t), im in render(items).items():
        out.setdefault((style, name), {})[t] = im
    return out


def html_page(images: dict, descriptions: dict, backgrounds: list, title: str) -> str:
    styles = list(dict.fromkeys(style for style, _ in images))
    names = list(dict.fromkeys(name for _, name in images))
    rows = []
    for style in styles:
        cells = []
        for name in names:
            imgs = images.get((style, name))
            if not imgs:
                continue
            real = "".join(
                f'<div class="bg" style="background:{bg}">'
                + "".join(f'<img src="{_uri(imgs[t])}" width="{t}" height="{t}" alt="{t}">' for t in (16, 24, 32, 48) if t in imgs)
                + "</div>" for bg in backgrounds)
            zoom = "".join(f'<img class="px" src="{_uri(imgs[t])}" width="{t * z}" height="{t * z}" alt="{t} px x{z}">'
                           for t, z in ZOOMS if t in imgs)
            big = f'<img src="{_uri(imgs[256])}" width="128" height="128" alt="256">' if 256 in imgs else ""
            cells.append(f'<div class="icon"><h3>{html.escape(name)}</h3><div class="views">{big}'
                         f'<div>{real}</div><div class="zoom">{zoom}</div></div></div>')
        rows.append(f'<section><h2>{html.escape(style)}</h2><p>{html.escape(descriptions.get(style, ""))}</p>'
                    f'{"".join(cells)}</section>')
    return ("<!doctype html><html lang=\"en\"><meta charset=\"utf-8\">"
            f"<title>{html.escape(title)}</title><style>"
            "body{font-family:'Segoe UI',sans-serif;margin:24px;background:#F3F3F3;color:#1B1B1B}"
            "section{background:#FFF;border-radius:8px;padding:12px 16px;margin:0 0 16px}"
            "h2{margin:0 0 2px;font-size:18px}h3{margin:6px 0;font-size:13px;font-weight:600}"
            "p{margin:0 0 8px;color:#555;font-size:12px}.icon{display:inline-block;vertical-align:top;margin:0 18px 8px 0}"
            ".views{display:flex;gap:10px;align-items:center}.bg{display:flex;gap:8px;align-items:flex-end;"
            "padding:8px;border-radius:4px;margin:0 0 4px;box-shadow:inset 0 0 0 1px rgba(0,0,0,.12)}.zoom{display:flex;gap:6px;align-items:flex-end}"
            ".px{image-rendering:pixelated;background:repeating-conic-gradient(#DDD 0 25%,#FFF 0 50%) 0 0/8px 8px}"
            "</style>"
            f"<h1 style=\"font-size:20px\">{html.escape(title)}</h1>"
            "<p>Each icon at its real sizes (16, 24, 32, 48 px) on the user's backgrounds, the 256 px picture "
            "reduced to 128, and the small sizes enlarged with sharp pixels.</p>" + "".join(rows) + "</html>")


def run(fi, root: Path, entries: dict, styles: list, sizes, open_it: bool = True) -> Path:
    """Builds the prototypes of entries {name: entry} in styles; returns the sheet or page shown."""
    out_dir = root / "_source" / "prototypes"
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = [(style, name, entry) for style in styles for name, entry in entries.items()]
    images = render_icons(fi, root, jobs, sizes)
    for (style, name), imgs in images.items():
        ico = out_dir / style / f"{name}.ico"
        ico.parent.mkdir(parents=True, exist_ok=True)
        write_ico(ico, imgs)
    backgrounds = user_backgrounds(root)
    label = "-".join(entries) if len(entries) <= 3 else f"{len(entries)}-icons"
    if len(images) == 1:
        (style, name), imgs = next(iter(images.items()))
        shown = out_dir / f"{name}-{style}.png"
        comparison_sheet({f"{name} - {style}": imgs}, shown, views=[t for t in VIEWS if t in imgs],
                         zooms=ZOOMS, backgrounds=tuple(_rgb(b) for b in backgrounds))
    else:
        shown = out_dir / f"{label}.html"
        descriptions = {s: fi.style_description(s) for s in styles if fi.known_style(s)}
        shown.write_text(html_page(images, descriptions, backgrounds, f"Prototype: {', '.join(entries)}"),
                         encoding="utf-8")
    print(f"Prototype: {shown}\n  .ico files: {out_dir}  (backgrounds: {', '.join(backgrounds)})")
    if open_it:
        open_file(shown)
    return shown
