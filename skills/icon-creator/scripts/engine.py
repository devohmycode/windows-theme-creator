# -*- coding: utf-8 -*-
"""Shared engine of the icon-creator skill.

- renders SVG to PNG with headless Microsoft Edge (or Chrome), 4x supersampled;
- writes and reads .ico files (32-bit BMP below 256 px, PNG at 256 px);
- control sheets (light and dark backgrounds, zoomed views, comparisons);
- OKLCH colors (shades of one color, perceptual mixes);
- contrast (Microsoft rule: at least half of the icon at 3:1 on light and dark backgrounds);
- verification by Windows itself (LoadImage) through verify_windows.ps1.
"""
from __future__ import annotations

import importlib.util
import io
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent

try:
    from PIL import Image, ImageDraw, ImageFont
    from PIL.IcoImagePlugin import IcoFile
except ImportError:
    sys.exit("Pillow is missing. Check the setup and install what is missing with:\n"
             f"  pwsh -NoProfile -File \"{HERE / 'doctor.ps1'}\"")

FOLDER_SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 256)
TILE_SHARE = 0.95            # every style's tile spans 95 % of the cell, as application icons do
APP_SIZES = (16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 80, 96, 256)
SUPERSAMPLE = 4
SUPERSAMPLE_LARGE = 2         # sizes > 64 px need 2x supersampling, fitting 4x more items per sheet
SUPERSAMPLE_LARGE_FROM = 65
SHEET_MAX = 4096              # max width and height (px) of a 2D-packed browser capture sheet
SHEET_GAP = 8
CAPTURE_ATTEMPTS = 3     # browser launches per batch before giving up
CAPTURE_PATIENCE = 25    # seconds to wait for a screenshot before launching again
LIGHT_BG = (255, 255, 255)
DARK_BG = (25, 25, 25)  # close to File Explorer's dark theme background
BROWSERS = (
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(os.environ.get("LOCALAPPDATA", "~")) / "Google" / "Chrome" / "Application" / "chrome.exe",
)
BROWSER_ENV = "ICON_CREATOR_BROWSER"
RENDERER_ENV = "ICON_CREATOR_RENDERER"
RENDERERS = ("auto", "resvg", "browser")


def tile_margin(n: int) -> int:
    """Margin in whole pixels on each side of the tile of an n px icon: the rest of TILE_SHARE,
    at least 1 px (1 px from 16 to 48 px, 2 px at 64 and 96, 6 px at 256)."""
    return max(1, round(n * (1 - TILE_SHARE) / 2))


def tile_shadow(n: int) -> tuple:
    """(offset down, blur) of a soft shadow under a tile that stays inside its margin."""
    m = tile_margin(n)
    return 0.4 * m, 0.35 * m


def num(v: float) -> str:
    """Compact SVG number."""
    return f"{v:.3f}".rstrip("0").rstrip(".")


# ── SVG rendering ──────────────────────────────────────────────────────────

def browser() -> Path:
    if os.environ.get(BROWSER_ENV):
        return Path(os.environ[BROWSER_ENV])
    for p in BROWSERS:
        if p.exists():
            return p
    for name in ("msedge", "chrome"):
        found = shutil.which(name)
        if found:
            return Path(found)
    sys.exit(f"Microsoft Edge or Google Chrome not found: SVG rendering needs one of them "
             f"(or set {BROWSER_ENV} to a Chromium browser). Run {HERE / 'doctor.ps1'} for help.")


def supersample_for(size: int, supersample: int | None = None) -> int:
    """Supersampling factor for a given icon size: 4x up to 64 px, 2x above, unless overridden."""
    if supersample is not None:
        return max(1, int(supersample))
    return SUPERSAMPLE_LARGE if size >= SUPERSAMPLE_LARGE_FROM else SUPERSAMPLE


def _pack_batches(items: list, supersample: int | None = None,
                  max_side: int = SHEET_MAX, gap: int = SHEET_GAP) -> list[tuple[int, int, list]]:
    """Packs SVGs into 2D shelf-packed sheets (<= max_side x max_side) sorted tallest-first.

    Returns [(sheet_w, sheet_h, [(key, n, k, x, y, svg_text), ...]), ...].
    """
    prepared = []
    for idx, (key, n, svg) in enumerate(items):
        text = svg if str(svg).lstrip().startswith("<") else Path(svg).read_text(encoding="utf-8")
        k = supersample_for(n, supersample)
        prepared.append((n * k, idx, key, n, k, text))
    prepared.sort(key=lambda it: (-it[0], it[1]))

    batches: list[tuple[int, int, list]] = []
    placed: list = []
    x = y = row_h = sheet_w = 0

    def flush():
        nonlocal placed, x, y, row_h, sheet_w
        if placed:
            batches.append((max(1, sheet_w), max(1, y + row_h), placed))
            placed, x, y, row_h, sheet_w = [], 0, 0, 0, 0

    for side, _, key, n, k, text in prepared:
        if placed and x > 0 and x + side > max_side:
            y += row_h + gap
            x = 0
            row_h = 0
        if placed and y + side > max_side:
            flush()
        placed.append((key, n, k, x, y, text))
        sheet_w = max(sheet_w, x + side)
        row_h = max(row_h, side)
        x += side + gap
    flush()
    return batches


def _capture(sheet_w: int, sheet_h: int, placed: list, folder: Path) -> dict:
    """Renders a 2D-packed sheet of SVGs in one browser screenshot, then crops and reduces."""
    parts, specs = [], {}
    for i, (key, n, k, x, y, svg) in enumerate(placed):
        f = folder / f"s{i}.svg"
        f.write_text(svg, encoding="utf-8")
        side = n * k
        parts.append(f'<img src="{f.as_uri()}" width="{side}" height="{side}" '
                     f'style="position:absolute;left:{x}px;top:{y}px">')
        specs[key] = ((x, y, x + side, y + side), k)
    page = folder / "page.html"
    page.write_text('<!doctype html><meta charset="utf-8"><style>html,body{margin:0;'
                    'background:transparent;overflow:hidden}</style>' + "".join(parts), encoding="utf-8")
    # About one launch in forty never writes its screenshot (Edge, several batches in parallel);
    # a fresh launch with a new profile then succeeds, so wait a while and try again rather than
    # waiting the whole deadline. A batch normally takes 2 to 13 s.
    for attempt in range(1, CAPTURE_ATTEMPTS + 1):
        shot = folder / f"shot{attempt}.png"
        # The browser's output goes to a file, not a pipe: batches launch in parallel threads, and
        # a browser process of one batch can inherit the pipe of another, whose run() then waits
        # for that process to end (minutes, seen with --compare); a file never blocks.
        with open(folder / f"browser{attempt}.log", "wb") as log:
            subprocess.run([
                str(browser()), "--headless=new", "--disable-gpu", "--hide-scrollbars",
                "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                f"--user-data-dir={folder / f'profile{attempt}'}", "--force-device-scale-factor=1",
                "--force-color-profile=srgb", "--default-background-color=00000000",
                f"--window-size={sheet_w},{sheet_h}", f"--screenshot={shot}", page.as_uri(),
            ], check=True, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, timeout=120)
        last = attempt == CAPTURE_ATTEMPTS
        sheet = _wait_for_image(shot, 60 if last else CAPTURE_PATIENCE, required=last)
        if sheet is not None:
            break
    out = {}
    for key, (box, k) in specs.items():
        crop = sheet.crop(box)
        out[key] = crop if k == 1 else crop.convert("RGBa").reduce(k).convert("RGBA")
    return out


def _wait_for_image(path: Path, seconds: float = 60, required: bool = True) -> Image.Image | None:
    """The screenshot, once it is there and complete. The browser's launcher can return at once
    and leave the capture to a process that goes on in the background (seen with Edge: exit code 0
    after 0.1 s, the file a few seconds later), so the file may not exist yet, or be half written.
    Past the deadline: exits, or returns None when not required (the caller tries again)."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            with Image.open(path) as image:
                return image.convert("RGBA")
        except (OSError, SyntaxError):   # missing or incomplete
            if time.monotonic() > deadline:
                if not required:
                    return None
                sys.exit(f"The browser did not write its screenshot within {seconds:.0f} s: {path}")
            time.sleep(0.2)


def has_resvg() -> bool:
    """True when the optional resvg-py Rust SVG renderer is installed."""
    return importlib.util.find_spec("resvg_py") is not None


def renderer(mode: str | None = None) -> str:
    """Resolves the SVG rendering backend: 'resvg' or 'browser'. 'auto' is the browser: resvg
    renders some styles differently (generated textures, some files' folded corners)
    and was slower than a warm browser on this skill's icons, so it is used only when asked."""
    choice = (mode or os.environ.get(RENDERER_ENV) or "auto").strip().lower()
    if choice not in RENDERERS:
        raise ValueError(f"Unknown renderer {choice!r} (expected one of {', '.join(RENDERERS)})")
    if choice == "resvg":
        if not has_resvg():
            sys.exit("resvg-py is not installed. Install it with:\n"
                     "  python -m pip install --user resvg-py\n"
                     f"or run: pwsh -NoProfile -File \"{HERE / 'doctor.ps1'}\" -Install resvg")
        return "resvg"
    if choice == "browser":
        return "browser"
    return "browser"


def _render_resvg(items: list, supersample: int | None = None) -> dict:
    """Renders SVGs in-process with resvg-py (Rust tiny-skia, analytical anti-aliasing)."""
    import resvg_py

    k = 1 if supersample is None else max(1, int(supersample))
    prepared = [
        (key, n, svg if str(svg).lstrip().startswith("<") else Path(svg).read_text(encoding="utf-8"))
        for key, n, svg in items
    ]

    def one(item):
        key, n, text = item
        side = n * k
        png = resvg_py.svg_to_bytes(svg_string=text, width=side, height=side, skip_system_fonts=True)
        with Image.open(io.BytesIO(png)) as raw:
            im = raw.convert("RGBA")
        if k > 1:
            im = im.convert("RGBa").reduce(k).convert("RGBA")
        return key, im

    if len(prepared) == 1:
        key, im = one(prepared[0])
        return {key: im}
    with ThreadPoolExecutor(max_workers=min(4, len(prepared))) as ex:
        return dict(ex.map(one, prepared))


def render(items: list, supersample: int | None = None, backend: str | None = None) -> dict:
    """Renders SVGs at their exact size.

    items: list of (key, size, svg), svg being SVG text or a file path.
    supersample: fixed factor, or None for the backend default (4x up to 64 px and 2x above
                 for browser; 1x analytical anti-aliasing for resvg).
    backend: 'auto' (default: the browser), 'resvg' (resvg-py, when asked), or 'browser'.
    Returns {key: RGBA image}.
    """
    if not items:
        return {}
    if renderer(backend) == "resvg":
        return _render_resvg(items, supersample)
    batches = _pack_batches(items, supersample)
    result = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        def run(i_batch):
            i, (sheet_w, sheet_h, placed) = i_batch
            d = Path(root, f"batch{i}")
            d.mkdir()
            return _capture(sheet_w, sheet_h, placed, d)
        if len(batches) == 1:
            result.update(run((0, batches[0])))
        else:
            with ThreadPoolExecutor(max_workers=min(4, len(batches))) as ex:
                for r in ex.map(run, enumerate(batches)):
                    result.update(r)
    return result


def tight_box(svg_text: str, viewbox: list, margin: float = 0.01) -> list:
    """Box of what an SVG actually draws, in viewBox units, measured on a 256 px rendering
    (margin = share of the viewBox size added on each side). Only what lies inside the current
    viewBox can be measured: start from a generous one."""
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    root = ET.fromstring(svg_text)
    root.set("width", "256")
    root.set("height", "256")
    image = render([("box", 256, ET.tostring(root, encoding="unicode"))])["box"]
    bbox = image.getchannel("A").getbbox()
    if not bbox:
        raise ValueError("the SVG draws nothing")
    x0, y0, x1, y1 = bbox
    sx, sy = viewbox[2] / 256, viewbox[3] / 256
    m = margin * max(viewbox[2], viewbox[3])
    return [viewbox[0] + x0 * sx - m, viewbox[1] + y0 * sy - m, (x1 - x0) * sx + 2 * m, (y1 - y0) * sy + 2 * m]


def source_for(size: int, sources: dict) -> object:
    """Source of a size: the exact size, else the smallest source above it (Windows' own rule)."""
    if size in sources:
        return sources[size]
    larger = [t for t in sources if t > size]
    return sources[min(larger)] if larger else sources[max(sources)]


# ── .ico files ─────────────────────────────────────────────────────────────

_VISIBLE_LUT = [0] + [255] * 255
_TRANSPARENT_LUT = [255] + [0] * 255


def dib_block(im: Image.Image) -> bytes:
    """One image as the block of an .ico or .cur entry: 32-bit BMP (BGRA bottom-up, straight
    alpha) followed by its AND mask (1 where alpha is 0), height doubled as the format wants."""
    im = im.convert("RGBA")
    w, h = im.size
    alpha = im.getchannel("A")
    visible = alpha.point(_VISIBLE_LUT)
    clean = Image.composite(im, Image.new("RGBA", im.size, (0, 0, 0, 0)), visible)
    colors = clean.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes("raw", "BGRA")
    row = (w + 31) // 32 * 4
    raw_row = (w + 7) // 8
    raw = alpha.transpose(Image.Transpose.FLIP_TOP_BOTTOM).point(_TRANSPARENT_LUT, mode="1").tobytes()
    if raw_row == row:
        mask = raw
    else:
        pad = b"\x00" * (row - raw_row)
        mask = b"".join(raw[i:i + raw_row] + pad for i in range(0, len(raw), raw_row))
    header = struct.pack("<IiiHHIIiiII", 40, w, h * 2, 1, 32, 0, len(colors) + len(mask), 0, 0, 0, 0)
    return header + colors + mask


def write_ico(path: Path, images: dict) -> None:
    """Multi-size ICO: 32-bit BMP (alpha + AND mask) below 256 px, PNG at 256 px."""
    sizes = sorted(images)
    blocks = []
    for t in sizes:
        im = images[t].convert("RGBA")
        if not (1 <= im.width <= 256 and 1 <= im.height <= 256):
            raise ValueError(f"ICO image dimensions must be between 1 and 256 px, got {im.width}x{im.height}")
        if im.width == 256 or im.height == 256:
            buf = io.BytesIO()
            im.save(buf, "PNG", optimize=True)
            blocks.append(buf.getvalue())
        else:
            blocks.append(dib_block(im))
    out = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    for t, block in zip(sizes, blocks):
        w, h = images[t].size
        out += struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, 1, 32, len(block), offset)
        offset += len(block)
    replace_file(Path(path), out + b"".join(blocks))


def replace_file(path: Path, data: bytes) -> None:
    """Writes data to path even when File Explorer is displaying it: Explorer maps the .ico files
    of the icons it shows, and a mapped file cannot be overwritten, but it can be renamed. The old
    file is moved aside and deleted as soon as Explorer releases it (or at the next build)."""
    for leftover in path.parent.glob(path.name + ".old*"):
        try:
            leftover.unlink()
        except OSError:
            pass
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    try:
        os.replace(tmp, path)
    except OSError:
        old = path.with_name(f"{path.name}.old{int(time.time())}")
        os.replace(path, old)
        os.replace(tmp, path)
        try:
            old.unlink()
        except OSError:
            pass


def read_ico(path: Path) -> dict:
    """{size: RGBA image} for each square image in the file."""
    with open(path, "rb") as f:
        ico = IcoFile(f)
        return {w: ico.getimage((w, h)).convert("RGBA") for (w, h) in sorted(ico.sizes()) if w == h}


def inspect_ico(path: Path) -> list:
    """ICO directory entries: (width, height, bits, format, bytes)."""
    data = Path(path).read_bytes()
    _, kind, count = struct.unpack_from("<HHH", data, 0)
    if kind != 1:
        raise ValueError("not an .ico file")
    entries = []
    for i in range(count):
        w, h, _, _, _, bits, size, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        fmt = "PNG" if data[offset:offset + 8] == b"\x89PNG\r\n\x1a\n" else "BMP"
        entries.append((w or 256, h or 256, bits, fmt, size))
    return entries


def png_supersample(size: int) -> int:
    """Supersampling for a large PNG, 1024 px of canvas at most: the browser fails to capture a
    4096 px screenshot, and filters (turbulence, blur) take a minute at 2048 px against 3 s at 1024."""
    return max(1, min(SUPERSAMPLE, 1024 // size))


def write_png(source, size: int, path: Path) -> Path:
    """An icon's largest drawing (SVG text or file) rendered at `size` px as a PNG: the SVG scales
    without loss, so the PNG may be larger than the .ico's 256 px."""
    image = render([("png", size, source)], png_supersample(size))["png"]
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, optimize=True)
    return path


def build(sources: dict, sizes, ico: Path, sheet: Path | None = None) -> dict:
    """Renders each size from its source (exact or next above), writes the .ico and the sheet."""
    images = render([(t, t, source_for(t, sources)) for t in sizes])
    Path(ico).parent.mkdir(parents=True, exist_ok=True)
    write_ico(ico, images)
    if sheet:
        Path(sheet).parent.mkdir(parents=True, exist_ok=True)
        icon_sheet(images, sheet)
    return images


# ── Control sheets ─────────────────────────────────────────────────────────

def _font(size: int = 13):
    try:
        return ImageFont.truetype("segoeui.ttf", size)  # Windows font, full character set
    except OSError:
        return ImageFont.load_default(size=size)


def icon_sheet(images: dict, path: Path) -> None:
    """Every size at 1x, then the small ones zoomed (sharp pixels), on light and dark backgrounds."""
    margin, font = 24, _font()
    sizes = sorted(images)
    zoom_bands = [[(t, z) for t, z in band if t in images]
                  for band in (((16, 8), (20, 8), (24, 8), (32, 6)), ((40, 4), (48, 4), (64, 3), (96, 2)))]
    bands = [[(t, 1) for t in sizes]] + [b for b in zoom_bands if b]
    heights = [max(t * z for t, z in b) + 2 * margin + 18 for b in bands]
    width = max(sum(t * z + margin for t, z in b) + margin for b in bands)
    im = Image.new("RGB", (width, 2 * sum(heights)), LIGHT_BG)
    d = ImageDraw.Draw(im)
    y = 0
    for bg in (LIGHT_BG, DARK_BG):
        for band, h in zip(bands, heights):
            d.rectangle([0, y, width, y + h], fill=bg)
            base, x = y + h - margin - 18, margin
            for t, z in band:
                ic = images[t] if z == 1 else images[t].resize((t * z, t * z), Image.Resampling.NEAREST)
                im.paste(ic, (x, base - t * z), ic)
                d.text((x, base + 4), f"{t}" + (f" x{z}" if z > 1 else ""), fill=(128, 128, 128), font=font)
                x += t * z + margin
            y += h
    im.save(path)


def comparison_sheet(sets: dict, path: Path, views=(256, 96, 48, 32, 24, 16), zooms=((16, 6), (32, 4)),
                     backgrounds=(LIGHT_BG, (0xE2, 0xC4, 0xB0), DARK_BG)) -> None:
    """One row per variant (style, color, pattern…): the views on each background, then the zoomed
    sizes. The default backgrounds are white, a light warm wallpaper (beige) and the dark Explorer;
    pass the user's own (environment.backgrounds()) to judge icons where they will live."""
    margin, font = 16, _font(14)
    views = [t for t in views if all(t in imgs for imgs in sets.values())]
    zooms = [(t, z) for t, z in zooms if all(t in imgs for imgs in sets.values())]
    w_bg = sum(t + margin for t in views) + margin
    w_zoom = sum(t * z + margin for t, z in zooms) + margin
    h_row = max(list(views) + [t * z for t, z in zooms]) + 2 * margin + 22
    width = len(backgrounds) * w_bg + w_zoom
    im = Image.new("RGB", (width, h_row * len(sets)), LIGHT_BG)
    d = ImageDraw.Draw(im)
    for row, (name, imgs) in enumerate(sets.items()):
        y0 = row * h_row
        for i, bg in enumerate(backgrounds):
            d.rectangle([i * w_bg, y0, (i + 1) * w_bg, y0 + h_row], fill=bg)
        base = y0 + h_row - margin
        for i in range(len(backgrounds)):
            x = i * w_bg + margin
            for t in views:
                im.paste(imgs[t], (x, base - t), imgs[t])
                x += t + margin
        x = len(backgrounds) * w_bg + margin
        for t, z in zooms:
            big = imgs[t].resize((t * z, t * z), Image.Resampling.NEAREST)
            im.paste(big, (x, base - t * z), big)
            x += t * z + margin
        d.text((margin, y0 + 6), name, fill=(110, 110, 110), font=font)
        d.line([0, y0, width, y0], fill=(200, 200, 200))
    im.save(path)


def _background(color: str) -> tuple:
    """RGB of a background and a legible color for text written on it."""
    rgb = tuple(round(c * 255) for c in hex_rgb(color))
    light = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2] > 128
    return rgb, ((85, 85, 85) if light else (170, 170, 170))


def review_sheet(icons: dict, path: Path, background: str = "#FFFFFF", columns: int = 3) -> None:
    """Several icons at once, their small sizes zoomed with sharp pixels (16 px x5, 20 x4, 24 x3,
    32 x2, 48 x1), the name below. icons: {name: {size: image}}."""
    views, gap, font = ((16, 5), (20, 4), (24, 3), (32, 2), (48, 1)), 6, _font(12)
    tall = max(t * z for t, z in views)
    cell_w, cell_h = sum(t * z for t, z in views) + gap * (len(views) + 1), tall + 30
    rgb, ink = _background(background)
    im = Image.new("RGB", (cell_w * min(columns, len(icons)), cell_h * -(-len(icons) // columns)), rgb)
    d = ImageDraw.Draw(im)
    for k, (name, imgs) in enumerate(icons.items()):
        cx, cy = (k % columns) * cell_w, (k // columns) * cell_h
        x = cx + gap
        for t, z in views:
            if t in imgs:
                big = imgs[t].resize((t * z, t * z), Image.Resampling.NEAREST)
                im.paste(big, (x, cy + 4 + (tall - t * z) // 2), big)
            x += t * z + gap
        d.text((cx + gap, cy + tall + 8), name, fill=ink, font=font)
    im.save(path)


def board_sheet(icons: dict, path: Path, backgrounds=("#FFFFFF", "#191919")) -> None:
    """Several icons as Windows shows them: 16 and 48 px at their real size with the name, then
    96 px, on each background (the user's desktop wallpaper, File Explorer's theme)."""
    cell, font = 124, _font(12)
    im = Image.new("RGB", (cell * len(icons), 2 * cell * len(backgrounds)), (255, 255, 255))
    d = ImageDraw.Draw(im)
    for row, color in enumerate(backgrounds):
        rgb, ink = _background(color)
        y = 2 * cell * row
        d.rectangle([0, y, cell * len(icons), y + 2 * cell], fill=rgb)
        for k, (name, imgs) in enumerate(icons.items()):
            x = k * cell
            for t, (dx, dy) in ((16, (22, 36)), (48, (52, 20)), (96, ((cell - 96) // 2, cell + (cell - 96) // 2))):
                if t in imgs:
                    im.paste(imgs[t], (x + dx, y + dy), imgs[t])
            d.text((x + (cell - d.textlength(name, font=font)) / 2, y + 84), name, fill=ink, font=font)
    im.save(path)


# ── Colors (OKLCH) ─────────────────────────────────────────────────────────

_LIN_TABLE = [(c / 255) / 12.92 if c <= 10 else (((c / 255) + 0.055) / 1.055) ** 2.4 for c in range(256)]


def _lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _delin(c: float) -> float:
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def hex_rgb(h: str) -> tuple:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def rgb_hex(rgb) -> str:
    return "#" + "".join(f"{round(min(1, max(0, c)) * 255):02X}" for c in rgb)


def oklab_rgb(rgb255) -> tuple:
    """8-bit RGB (0..255) to OKLab (L, a, b)."""
    r, g, b = (_LIN_TABLE[max(0, min(255, int(round(c))))] for c in rgb255[:3])
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def pixels(im: Image.Image) -> list:
    """Flat pixel list compatible with Pillow 12.1+ (get_flattened_data) and older versions."""
    flat = getattr(im, "get_flattened_data", None)
    return list(flat() if flat else im.getdata())


def oklab(h: str) -> tuple:
    r, g, b = (_lin(c) for c in hex_rgb(h))
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def _oklab_linear_rgb(L: float, a: float, b: float) -> tuple:
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
            -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)


def oklch(h: str) -> tuple:
    L, a, b = oklab(h)
    return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def from_oklch(L: float, C: float, hue: float) -> str:
    """OKLCH color → hex. A chroma the sRGB gamut cannot hold at this lightness and hue is
    lowered to the largest one it holds (bisection), so a lightness ramp keeps an even
    saturation."""
    L = min(1.0, max(0.0, L))
    cos_h, sin_h = math.cos(math.radians(hue)), math.sin(math.radians(hue))

    def inside(c: float) -> bool:
        return all(-1e-4 <= v <= 1 + 1e-4 for v in _oklab_linear_rgb(L, c * cos_h, c * sin_h))

    C = max(0.0, C)
    if not inside(C):
        low, high = 0.0, C            # low always fits, high never does
        for _ in range(24):
            mid = (low + high) / 2
            low, high = (mid, high) if inside(mid) else (low, mid)
        C = low
    return rgb_hex(_delin(min(1, max(0, c))) for c in _oklab_linear_rgb(L, C * cos_h, C * sin_h))


def tone(h: str, L: float | None = None, dL: float = 0.0, chroma: float = 1.0) -> str:
    """Same hue: lightness set (L) or shifted (dL), chroma multiplied."""
    l0, c0, h0 = oklch(h)
    return from_oklch(L if L is not None else l0 + dL, c0 * chroma, h0)


def mix(h1: str, h2: str, t: float) -> str:
    """Perceptual mix (OKLab): t = 0 gives h1, t = 1 gives h2."""
    a, b = oklab(h1), oklab(h2)
    L, A, B = (x + (y - x) * t for x, y in zip(a, b))
    return rgb_hex(_delin(min(1, max(0, c))) for c in _oklab_linear_rgb(L, A, B))


# ── Contrast ───────────────────────────────────────────────────────────────

def luminance(rgb255) -> float:
    """WCAG relative luminance of an 8-bit RGB tuple (0..255), from 0 (black) to 1 (white)."""
    r, g, b = (_lin(c / 255) for c in rgb255[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


_luminance = luminance


def contrast_share(im: Image.Image, bg: tuple, threshold: float = 3.0) -> float:
    """Share of the icon (weighted by opacity) whose contrast with the background reaches the threshold."""
    lb = _luminance(bg)
    total = good = 0.0
    data = im.convert("RGBA").tobytes()
    for i in range(0, len(data), 4):
        r, g, b, a = data[i:i + 4]
        if not a:
            continue
        t = a / 255
        px = tuple(c * t + f * (1 - t) for c, f in zip((r, g, b), bg))
        lp = _luminance(px)
        ratio = (max(lp, lb) + 0.05) / (min(lp, lb) + 0.05)
        total += t
        good += t * (ratio >= threshold)
    return good / total if total else 0.0


# ── Verification by Windows ────────────────────────────────────────────────

def _decode_with_windows_ctypes(ico: Path, sizes: list[int]) -> dict[int, Image.Image]:
    """Decodes each requested size using Windows' own LoadImageW + GetDIBits via ctypes."""
    import ctypes
    from ctypes import wintypes

    class ICONINFO(ctypes.Structure):
        _fields_ = [
            ("fIcon", wintypes.BOOL),
            ("xHotspot", wintypes.DWORD),
            ("yHotspot", wintypes.DWORD),
            ("hbmMask", wintypes.HBITMAP),
            ("hbmColor", wintypes.HBITMAP),
        ]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD),
            ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG),
            ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD),
            ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD),
            ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG),
            ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

    user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.GetIconInfo.argtypes = [wintypes.HICON, ctypes.POINTER(ICONINFO)]
    user32.GetIconInfo.restype = wintypes.BOOL
    user32.DestroyIcon.argtypes = [wintypes.HICON]
    user32.DestroyIcon.restype = wintypes.BOOL
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.ReleaseDC.restype = ctypes.c_int
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteObject.restype = wintypes.BOOL
    gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                ctypes.c_void_p, ctypes.POINTER(BITMAPINFOHEADER), wintypes.UINT]
    gdi32.GetDIBits.restype = ctypes.c_int

    full_path = str(Path(ico).resolve())
    decoded = {}
    dc = user32.GetDC(None)
    if not dc:
        raise RuntimeError("GetDC failed")
    try:
        for size in sizes:
            h = user32.LoadImageW(None, full_path, 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
            if not h:
                raise RuntimeError(f"LoadImageW failed for {size} px (win32 error {ctypes.get_last_error()})")
            info = ICONINFO()
            try:
                if not user32.GetIconInfo(h, ctypes.byref(info)):
                    raise RuntimeError(f"GetIconInfo failed for {size} px")
                bmi = BITMAPINFOHEADER(biSize=40, biWidth=size, biHeight=-size, biPlanes=1, biBitCount=32)
                buf = ctypes.create_string_buffer(size * size * 4)
                lines = gdi32.GetDIBits(dc, info.hbmColor, 0, size, buf, ctypes.byref(bmi), 0)
                if lines != size:
                    raise RuntimeError(f"GetDIBits read {lines} lines out of {size}")
                decoded[size] = Image.frombytes("RGBA", (size, size), buf.raw, "raw", "BGRA")
            finally:
                if info.hbmColor:
                    gdi32.DeleteObject(info.hbmColor)
                if info.hbmMask:
                    gdi32.DeleteObject(info.hbmMask)
                user32.DestroyIcon(h)
    finally:
        user32.ReleaseDC(None, dc)
    return decoded


def verify_with_windows(ico: Path) -> list:
    """Decodes every size with LoadImage (Windows) and compares with the images in the file.
    Returns [(size, maximum difference out of 255)]."""
    images = read_ico(ico)
    if sys.platform == "win32":
        decoded = _decode_with_windows_ctypes(ico, list(images))
        return [(t, max(abs(p - q) for p, q in zip(decoded[t].tobytes(), ref.tobytes())))
                for t, ref in images.items()]
    ps = shutil.which("pwsh") or shutil.which("powershell")
    if not ps:
        raise RuntimeError("PowerShell not found")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "verify_windows.ps1"),
                        "-Ico", str(Path(ico).resolve()), "-OutDir", tmp,
                        "-Sizes", ",".join(str(t) for t in images)],
                       check=True, capture_output=True, text=True, timeout=120)
        diffs = []
        for t, ref in images.items():
            raw = Path(tmp, f"{t}.raw").read_bytes()
            win = Image.frombytes("RGBA", (t, t), raw, "raw", "BGRA")
            diffs.append((t, max(abs(p - q) for p, q in zip(win.tobytes(), ref.tobytes()))))
    return diffs
