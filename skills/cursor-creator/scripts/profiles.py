"""Adapt the standard cursor shapes to an icon collection or a theme-designer profile."""
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

from PIL import Image, ImageColor

from cursor_engine import luminance
from cursor_styles import Look


def collections(root: Path) -> list[str]:
    return sorted(d.name for d in root.iterdir()
                  if d.is_dir() and not d.name.startswith((".", "_"))
                  and (any(d.glob("*.ico")) or any((d / "PNG").glob("*.png")))) if root.is_dir() else []


def slug(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    key = re.sub("[^a-z0-9]+", "-", plain.lower()).strip("-")
    if not key or re.fullmatch(r"con|prn|aux|nul|com[0-9]|lpt[0-9]", key):
        raise ValueError("Choose a profile name usable as a Windows folder name")
    return key


def sample(folder: Path) -> str:
    """Bounded, evenly spaced sampling. Discard transparent edges and prefer colored regions."""
    files = (sorted((folder / "PNG").glob("*.png")) or sorted(folder.glob("*.png"))
             or sorted(folder.glob("*.ico")))
    bins = Counter()
    count = min(len(files), 16)
    for i in range(count):
        try:
            with Image.open(files[i * len(files) // count]) as src:
                im = src.convert("RGBA")
                im.thumbnail((64, 64))
                for n, (r, g, b, a) in im.getcolors(4096):
                    if a >= 208:
                        bins[(r // 16, g // 16, b // 16)] += n
        except OSError:
            continue
    if not bins:
        raise ValueError(f"No usable opaque PNG or ICO pixels in {folder}")
    colored = {k: n for k, n in bins.items() if max(k) - min(k) >= 3 and 5 <= max(k) <= 15}
    if sum(colored.values()) < .03 * sum(bins.values()):
        return "#D5D5D5"
    best = max(colored, key=lambda k: colored[k] * (max(k) - min(k)) * max(k))
    return "#" + "".join(f"{16 * c + 8:02X}" for c in best)


def profile(icons, theme, mode, body):
    if theme:
        data = json.loads(theme.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or not isinstance(data.get("name"), str):
            raise ValueError("Expected a named theme-designer profile")
        mode = mode or data.get("preferred", "dark")
        variants = data.get("variants")
        if mode not in ("light", "dark") or not isinstance(variants, dict) or not isinstance(variants.get(mode), dict):
            raise ValueError("Expected a light or dark theme variant")
        colors = variants[mode]
        dark, light = ("canvas", "text") if mode == "dark" else ("text", "canvas")
        ink, paper, accent = (colors.get(k) for k in (dark, light, "accent"))
        if not all(isinstance(c, str) and re.fullmatch("#[0-9a-fA-F]{6}", c) for c in (ink, paper, accent)):
            raise ValueError("Expected #RRGGBB for canvas, text and accent")
        style, key = slug(data["name"]), "theme-" + mode
        body = body or mode
        if body != mode:
            key += "-" + body
    else:
        body = body or "dark"
        style, key = slug(icons.resolve().name), "sampled-" + body
        ink, paper, accent = "#14171D", "#FAFAFA", sample(icons)
    if (luminance(ImageColor.getrgb(paper)) + .05) / (luminance(ImageColor.getrgb(ink)) + .05) < 7:
        ink, paper = "#101010", "#FAFAFA"
    fill, line = (ink, paper) if body == "dark" else (paper, ink)
    rim = "#000000" if luminance(ImageColor.getrgb(accent)) > .18 else "#FFFFFF"
    return style, key, Look(fill, line, accent=accent, accent_line=rim, tone=body)
