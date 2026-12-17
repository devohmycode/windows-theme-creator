"""Standalone subset of icon-creator for SVG rendering, DIB encoding and color math."""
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
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image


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
             f"(or set {BROWSER_ENV} to a Chromium browser).")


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
                     "or select the browser renderer.")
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


def replace_file(path: Path, data: bytes) -> None:
    """Replace a complete file atomically, leaving the previous version intact on failure."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(data)
            out.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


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
