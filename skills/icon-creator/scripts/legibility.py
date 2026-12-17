# -*- coding: utf-8 -*-
"""Legibility of an icon or a one-color pictogram at the sizes Windows shows (48 px on the
desktop, 16 px in menus), measured instead of eyeballed.

The ink is the drawing: the opaque pixels of a pictogram on a transparent background, or, on an
icon whose drawing sits on a tile, the pixels that differ from the tile's color. At each size the
ink is binarized and split into connected components; the measures are:
- specks: ink components too small to read (area below 0.15 % of the canvas);
- lost detail: the outline length (relative to the ink's area) at the reference size (256 px)
  over the same at the small size: ragged or speckled shapes have far more outline than survives;
- thin cuts: share of the outline at the reference size that borders a gap narrower than about
  0.9 px at 48 px, a gap that turns grey or closes on the desktop;
- closed holes: enclosed background areas of at least 2 px at the small size that are clear at
  the reference size and no longer have one clear pixel at the small size;
- blur: share of half-transparent pixels among the visible ones (thin lines, sub-pixel edges);
- isolated pixels when the drawing is under 26 px across (16 to 24 px, a tile's emblem at 32 px):
  single ink pixels; the detail measures above apply to larger drawings only;
- contrast (icons only): engine.contrast_share on the given backgrounds.
They combine into a verdict, pass / warn / fail, with readable reasons.

    from legibility import check_svg, check_svgs, check_image, check_ico
    report = check_svg("Logo.svg")            # renders 256, 48 and 16 px with engine.render
    report.verdict, report.reasons, report.metrics
    check_ico("Logo.ico", backgrounds=[(255, 255, 255), (25, 25, 25)])

Pure Python and Pillow; rendering goes through engine.render (headless Edge).
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import _luminance, contrast_share, pixels as _pixels, read_ico, render  # noqa: E402

from PIL import Image, ImageChops, ImageFilter  # noqa: E402

REFERENCE = 256
DEFAULT_SIZES = (48, 16)
ICO_SIZES = (48, 32, 24, 20, 16)

# Calibrated on one-color pictograms: hand-drawn ones pass, traced or shaded conversions that
# turn into speckles at 48 px fail (see references/redraw.md).
SPECK_SHARE = 0.0015          # ink component below this share of the canvas = speck
SPECKS_WARN, SPECKS_FAIL = 1, 2
LOST_WARN, LOST_FAIL = 1.30, 1.50
THIN_GAP_PX48 = 0.9           # gaps narrower than this at 48 px count as thin cuts
THIN_WARN = 0.45
CLOSED_WARN, CLOSED_FAIL = 1, 3
BLUR_WARN, BLUR_FAIL = 0.45, 0.60
ISOLATED_WARN = 2             # per small size
# A drawing at least this many pixels across is judged on its detail; a smaller one (16 to 24 px,
# or the emblem of a 32 px tile) only on stray pixels: at that size every logo loses detail.
DETAIL_MIN_PX = 26
CONTRAST_MIN = 0.5            # Microsoft's rule: half of the icon at 3:1
INK_CONTRAST_MIN = 3.0        # drawing against its tile


@dataclass
class Report:
    name: str
    verdict: str = "pass"
    reasons: list = field(default_factory=list)
    metrics: dict = field(default_factory=dict)

    def __str__(self) -> str:
        return f"{self.name:24} {self.verdict.upper():4}  " + ("; ".join(self.reasons) or "legible")

    def as_dict(self) -> dict:
        return {"name": self.name, "verdict": self.verdict, "reasons": self.reasons, "metrics": self.metrics}


# ── Ink ────────────────────────────────────────────────────────────────────

def _lum(r: int, g: int, b: int) -> float:
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def tile_color(im: Image.Image):
    """(luminance, tolerance) of the tile the drawing sits on, or None for a drawing on
    transparency. The tile is read on a band just inside the opaque silhouette's edge (its margin,
    which a pictogram drawn on transparency fills with ink); it is a tile when that band is of one
    tone, give or take a gradient, and clearly different opaque pixels lie inside it."""
    im = im.convert("RGBA")
    side = im.width
    opaque = im.getchannel("A").point(lambda v: 255 if v >= 250 else 0)
    if _count(opaque) < 0.3 * side * side:
        return None
    k1, k2 = max(3, round(side * 0.02) | 1), max(5, round(side * 0.06) | 1)
    band = ImageChops.subtract(opaque.filter(ImageFilter.MinFilter(k1)), opaque.filter(ImageFilter.MinFilter(k2)))
    lums = [_lum(r, g, b) for (r, g, b, a) in _pixels(im)]
    on, inside = band.tobytes(), opaque.filter(ImageFilter.MinFilter(k2)).tobytes()
    rim = sorted(v for v, b in zip(lums, on) if b)
    if len(rim) < 20:
        return None
    base = rim[len(rim) // 2]
    tol = max(abs(rim[int(0.1 * (len(rim) - 1))] - base), abs(rim[int(0.9 * (len(rim) - 1))] - base)) + 12
    if tol > 60:
        return None
    inner = [v for v, b in zip(lums, inside) if b]
    if sum(1 for v in inner if abs(v - base) > tol + 40) < 0.02 * max(1, len(inner)):
        return None
    return base, tol


def ink_strength(im: Image.Image, tile=None) -> Image.Image:
    """Grey image, 255 where the drawing is fully present. tile: (luminance, tolerance) from
    tile_color(), the same for every size of an icon (measured once on its largest image)."""
    im = im.convert("RGBA")
    if tile is None:
        return im.getchannel("A")
    base, tol = tile
    data = _pixels(im)
    far = sorted(abs(_lum(r, g, b) - base) for r, g, b, a in data if a >= 250)
    span = max(tol + 40.0, far[int(0.98 * (len(far) - 1))] if far else 255.0) - tol
    out = Image.new("L", im.size)
    out.putdata([round(a * min(1.0, max(0.0, abs(_lum(r, g, b) - base) - tol) / span))
                 for r, g, b, a in data])
    return out


def _binary(strength: Image.Image) -> Image.Image:
    return strength.point(lambda v: 255 if v >= 128 else 0)


def _count(mask: Image.Image) -> int:
    return mask.histogram()[255]


def components(mask: Image.Image, eight: bool = True) -> list:
    """Connected components of the white pixels: [(pixel indices, touches the border)]."""
    w, h = mask.size
    on = bytearray(1 if v else 0 for v in mask.tobytes())
    seen = bytearray(w * h)
    steps = [(-1, 0), (1, 0), (0, -1), (0, 1)] + ([(-1, -1), (1, -1), (-1, 1), (1, 1)] if eight else [])
    found = []
    for start in range(w * h):
        if not on[start] or seen[start]:
            continue
        seen[start] = 1
        stack, pixels, border = [start], [], False
        while stack:
            p = stack.pop()
            pixels.append(p)
            x, y = p % w, p // w
            if x in (0, w - 1) or y in (0, h - 1):
                border = True
            for dx, dy in steps:
                X, Y = x + dx, y + dy
                if 0 <= X < w and 0 <= Y < h:
                    q = Y * w + X
                    if on[q] and not seen[q]:
                        seen[q] = 1
                        stack.append(q)
        found.append((pixels, border))
    return found


def _outline(mask: Image.Image) -> Image.Image:
    return ImageChops.subtract(mask, mask.filter(ImageFilter.MinFilter(3)))


def _outline_ratio(mask: Image.Image) -> float:
    area = _count(mask)
    return _count(_outline(mask)) / area ** 0.5 if area else 0.0


# ── Measures ───────────────────────────────────────────────────────────────

def measure(images: dict, tile=None) -> dict:
    """images: {size: RGBA image}, the largest serving as reference (256 px expected)."""
    ref_size = max(images)
    if tile == "auto":
        tile = tile_color(images[ref_size])
    strength = {t: ink_strength(im, tile) for t, im in images.items()}
    ref = _binary(strength[ref_size])
    m = {"mode": "tile" if tile is not None else "alpha", "reference": ref_size}
    if not _count(ref):
        m["empty"] = True
        return m
    if tile is not None:
        full = [_lum(r, g, b) for (r, g, b, a), v in zip(_pixels(images[ref_size]), strength[ref_size].tobytes())
                if v >= 250]
        if full:
            ink, base = sorted(full)[len(full) // 2], tile[0]
            lo, hi = sorted((_luminance((ink,) * 3), _luminance((base,) * 3)))
            m["ink_contrast"] = round((hi + 0.05) / (lo + 0.05), 2)

    k = max(3, round(ref_size * THIN_GAP_PX48 / 48) | 1)
    edge = _outline(ref)
    thin = ImageChops.subtract(ref.filter(ImageFilter.MaxFilter(k)).filter(ImageFilter.MinFilter(k)), ref)
    m["thin_cuts"] = round(_count(ImageChops.multiply(edge, thin.filter(ImageFilter.MaxFilter(3))))
                           / max(1, _count(edge)), 3)
    ref_ratio = _outline_ratio(ref)
    holes = [p for p, border in components(ImageChops.invert(ref), eight=False) if not border]

    for t in sorted(images):
        if t == ref_size:
            continue
        s = strength[t]
        mask = _binary(s)
        if not _count(mask):
            m.setdefault("vanished", []).append(t)
            continue
        ink = components(mask)
        visible = [v for v in s.tobytes() if v > 50]
        box = mask.getbbox()
        drawn = max(box[2] - box[0], box[3] - box[1])
        size_m = {
            "drawn": drawn,
            "components": len(ink),
            "specks": sum(1 for p, _ in ink if len(p) < SPECK_SHARE * t * t),
            "blur": round(sum(1 for v in visible if v < 205) / max(1, len(visible)), 3),
        }
        if drawn >= DETAIL_MIN_PX:
            size_m["lost_detail"] = round(ref_ratio / max(1e-6, _outline_ratio(mask)), 3)
            sv, scale, big = s.tobytes(), t / ref_size, 2 * (ref_size / t) ** 2
            closed = significant = 0
            for pixels in holes:
                if len(pixels) < big:
                    continue
                significant += 1
                cells = {int((p // ref_size) * scale) * t + int((p % ref_size) * scale) for p in pixels}
                if min(sv[c] for c in cells) >= 128:
                    closed += 1
            size_m["holes"], size_m["closed_holes"] = significant, closed
        else:
            pinholes = [p for p, border in components(ImageChops.invert(mask), eight=False)
                        if not border and len(p) == 1]
            size_m["isolated"] = sum(1 for p, _ in ink if len(p) == 1)
            size_m["pinholes"] = len(pinholes)
        m[t] = size_m
    return m


def judge(m: dict, contrast: dict | None = None) -> tuple:
    """(verdict, reasons) from measure()'s metrics and optional {background: share at 48 px}."""
    fails, warns = [], []
    if m.get("empty"):
        return "fail", ["draws nothing"]
    for t in m.get("vanished", []):
        fails.append(f"nothing left at {t} px")
    for t in sorted(k for k in m if isinstance(k, int)):
        s = m[t]
        if "lost_detail" in s:
            if s["specks"] >= SPECKS_FAIL:
                fails.append(f"{s['specks']} specks at {t} px")
            elif s["specks"] >= SPECKS_WARN:
                warns.append(f"1 speck at {t} px")
            lost = s["lost_detail"]
            if lost >= LOST_FAIL:
                fails.append(f"ragged: {lost:.1f}x more outline at {m['reference']} px than survives at {t} px")
            elif lost >= LOST_WARN:
                warns.append(f"fine detail lost at {t} px ({lost:.2f}x)")
            if s["closed_holes"] >= CLOSED_FAIL:
                fails.append(f"{s['closed_holes']} of {s['holes']} holes close at {t} px")
            elif s["closed_holes"] >= CLOSED_WARN:
                warns.append(f"{s['closed_holes']} hole{'s' if s['closed_holes'] > 1 else ''} close at {t} px")
            if s["blur"] >= BLUR_FAIL:
                fails.append(f"blurry at {t} px ({s['blur']:.0%} half-transparent)")
            elif s["blur"] >= BLUR_WARN:
                warns.append(f"soft at {t} px ({s['blur']:.0%} half-transparent)")
        elif s.get("isolated", 0) >= ISOLATED_WARN:
            warns.append(f"{s['isolated']} isolated pixels at {t} px")
    if m.get("ink_contrast", INK_CONTRAST_MIN) < INK_CONTRAST_MIN:
        warns.append(f"drawing against its tile: contrast {m['ink_contrast']:.1f}:1")
    if m.get("thin_cuts", 0) >= THIN_WARN:
        warns.append(f"thin cuts: {m['thin_cuts']:.0%} of the outline borders a gap under "
                     f"{THIN_GAP_PX48} px at 48 px")
    for bg, share in (contrast or {}).items():
        if share < CONTRAST_MIN:
            warns.append(f"contrast 3:1 on {bg}: {share:.0%} of the icon")
    verdict = "fail" if fails else "warn" if warns else "pass"
    return verdict, fails + warns


def _contrast(images: dict, backgrounds) -> dict:
    t = 48 if 48 in images else max(images)
    return {("#%02X%02X%02X" % bg): round(contrast_share(images[t], bg), 3) for bg in backgrounds}


# ── Entry points ───────────────────────────────────────────────────────────

def check_image(images: dict, name: str = "image", tile="auto", backgrounds=()) -> Report:
    """Report for {size: RGBA image} (an .ico's frames, renders). The largest image is the
    reference; give it 256 px for the lost-detail and thin-cut measures to mean what they say."""
    m = measure(images, tile)
    contrast = _contrast(images, backgrounds) if backgrounds else None
    if contrast:
        m["contrast"] = contrast
    verdict, reasons = judge(m, contrast)
    return Report(name, verdict, reasons, m)


def check_ico(path, sizes=None, backgrounds=()) -> Report:
    """An .ico file: its largest frame as reference and its frames of ICO_SIZES (or `sizes`).
    backgrounds: RGB tuples to check Microsoft's contrast rule on, at 48 px."""
    frames = read_ico(Path(path))
    ref = max(frames)
    keep = {t: im for t, im in frames.items() if t == ref or t in (sizes or ICO_SIZES)}
    return check_image(keep, Path(path).stem, "auto", backgrounds)


def _svg_name(svg, i: int) -> str:
    text = str(svg)
    return f"svg{i}" if text.lstrip().startswith("<") else Path(text).stem


def check_svgs(svgs: list, sizes=DEFAULT_SIZES, tile=None, backgrounds=()) -> list:
    """Reports for many SVGs (paths or text), rendered in one engine.render call.
    tile=None measures the alpha (one-color pictogram); "auto" detects a tile."""
    all_sizes = sorted(set(sizes) | {REFERENCE})
    shots = render([((i, t), t, svg) for i, svg in enumerate(svgs) for t in all_sizes])
    return [check_image({t: shots[(i, t)] for t in all_sizes}, _svg_name(svg, i), tile, backgrounds)
            for i, svg in enumerate(svgs)]


def check_svg(path_or_text, sizes=DEFAULT_SIZES, tile=None, backgrounds=()) -> Report:
    return check_svgs([path_or_text], sizes, tile, backgrounds)[0]


def check_picture(path, sizes=DEFAULT_SIZES, backgrounds=()) -> Report:
    """A PNG (or other picture): reduced to the reference and the sizes with Lanczos, which is
    close to how Windows scales a single large image down."""
    im = Image.open(path).convert("RGBA")
    images = {t: im.resize((t, t), Image.Resampling.LANCZOS) for t in set(sizes) | {REFERENCE}}
    return check_image(images, Path(path).stem, "auto", backgrounds)


def check_files(paths, sizes=None, backgrounds=()) -> list:
    """Reports for .svg, .ico and pictures, the SVGs rendered together (as one-color pictograms;
    backgrounds apply to .ico files and pictures)."""
    reports, svgs = {}, []
    for p in paths:
        suffix = Path(p).suffix.lower()
        if suffix == ".svg":
            svgs.append(p)
        elif suffix == ".ico":
            reports[p] = check_ico(p, sizes, backgrounds)
        else:
            reports[p] = check_picture(p, sizes or DEFAULT_SIZES, backgrounds)
    if svgs:
        for p, r in zip(svgs, check_svgs(svgs, sizes or DEFAULT_SIZES)):
            reports[p] = r
    return [reports[p] for p in paths]
