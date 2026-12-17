"""Infer a portable material from pixels, independent of collection names and locations."""
import base64
import colorsys
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from statistics import median

from PIL import Image, ImageChops, ImageFilter, ImageStat

from cursor_engine import luminance, replace_file
from profiles import slug
from pattern_geometry import validate_pattern

DETAILS = ("subtle", "balanced", "rich")
METHODS = ("auto", "palette", "procedural", "extract", "hybrid", "texture")
TILE = 32


def hex_color(rgb):
    return "#" + "".join(f"{round(c):02X}" for c in rgb)


def sources(folder, size=160):
    files = (sorted((folder / "PNG").glob("*.png")) or sorted(folder.glob("*.png"))
             or sorted(folder.glob("*.ico")))
    count = min(16, len(files))
    for i in range(count):
        try:
            with Image.open(files[i * len(files) // count]) as src:
                src.thumbnail((size, size))
                yield src.convert("RGBA")
        except OSError:
            continue


def patches(im):
    """Rank small, opaque, low-edge samples. Reject flat fills and emblem boundaries."""
    gray = im.convert("L")
    edges = ImageChops.difference(gray, gray.filter(ImageFilter.GaussianBlur(1.2)))
    alpha = im.getchannel("A")
    side = min(im.size) // 8
    if side < 6:
        return
    for y in range(side // 2, im.height - side, side):
        for x in range(side // 2, im.width - side, side):
            box = (x, y, x + side, y + side)
            if alpha.crop(box).getextrema()[0] < 235 or edges.crop(box).getextrema()[1] > 28:
                continue
            tile = gray.crop(box)
            stat = ImageStat.Stat(tile)
            lo, hi = tile.getextrema()
            if 3 <= stat.stddev[0] <= 25 and hi - lo < 88:
                yield stat.stddev[0], tile


def encode_tile(tile):
    # Store only a small luminance field. Recolor it in the target palette.
    tile = tile.resize((TILE, TILE), Image.Resampling.LANCZOS)
    stat = ImageStat.Stat(tile)
    mean, gain = stat.mean[0], min(4, 38 / max(1, stat.stddev[0]))
    return base64.b64encode(tile.point(lambda c: 128 + (c - mean) * gain).tobytes()).decode("ascii")


def external_tiles(path, layout):
    with Image.open(path) as src:
        src.thumbnail((1024, 1024))
        im = src.convert("RGBA")
    if layout == 2 and max(im.size) / min(im.size) > 1.1:
        raise ValueError("A 2x2 material atlas must be square")
    if min(im.size) < TILE * layout:
        raise ValueError("Provide at least 32 pixels per texture tile in each direction")
    tiles = []
    for j in range(layout):
        for i in range(layout):
            w, h = im.width / layout, im.height / layout
            part = im.crop(((i + .05) * w, (j + .05) * h, (i + .95) * w, (j + .95) * h))
            if part.getchannel("A").getextrema()[0] < 240:
                raise ValueError("Provide an opaque texture or sheet")
            tiles.append(encode_tile(part.convert("L")))
    return tiles


def analyze(folder, method="auto", detail="balanced", texture=None, layout=1, body="dark"):
    # Saturated surface colors and pale pictogram colors have different jobs.
    hues, bins, lights, darks = Counter(), Counter(), Counter(), Counter()
    samples, seams, variations = [], [], []
    total = used = 0
    for im in sources(folder):
        best = max(patches(im), key=lambda p: p[0], default=None)
        if best:
            samples.append(best)
        small = im.resize((64, 64), Image.Resampling.BOX)
        pixels = small.load()
        lines = opaque = 0
        for y in range(1, 63):
            for x in range(1, 63):
                r, g, b, a = pixels[x, y]
                if a < 208:
                    continue
                opaque += 1
                rgb = (r, g, b)
                key = tuple((v // 16) * 16 + 8 for v in rgb)
                bins[key] += 1
                if max(rgb) < 85:
                    darks[key] += 1
                    # Count thin internal valleys between brighter regions in two directions.
                    if any(min(max(pixels[x - dx, y - dy][:3]), max(pixels[x + dx, y + dy][:3]))
                           > max(rgb) + 60 for dx, dy in ((1, 0), (0, 1))):
                        lines += 1
                if min(rgb) >= 122 and max(rgb) > 209:
                    lights[key] += 1
                if max(rgb) - min(rgb) > 65 and max(rgb) > 105 and min(rgb) < 120:
                    h = colorsys.rgb_to_hsv(r, g, b)[0]
                    hues[round(h * 24) % 24] += 2 if max(abs(x - 32), abs(y - 32)) > 18 else 1
        if opaque:
            used += 1
            total += opaque
            seams.append(lines / opaque)
            variations.append(ImageStat.Stat(small.convert("L"), small.getchannel("A")).stddev[0])
    if not total:
        raise ValueError(f"No usable opaque PNG or ICO pixels in {folder}")
    neutral = sum(hues.values()) < .035 * total
    if neutral:
        primary, secondary = ((30, 34, 41), (77, 82, 90)) if body == "dark" else ((246, 245, 241), (180, 185, 190))
    else:
        # Prefer the densest hue neighborhood, then its most common saturated shade.
        center = max(hues, key=lambda h: 2 * hues[h] + hues[(h - 1) % 24] + hues[(h + 1) % 24])
        def score(rgb):
            h, s, v = colorsys.rgb_to_hsv(*rgb)
            dist = abs((h * 24 - center + 12) % 24 - 12)
            return bins[rgb] ** .5 * s ** 2 * v / (1 + dist ** 2)
        primary = max(bins, key=score)
        h, s, v = colorsys.rgb_to_hsv(*primary)
        side = 1 if sum(hues[(center + i) % 24] for i in (1, 2, 3)) > sum(
            hues[(center - i) % 24] for i in (1, 2, 3)) else -1
        secondary = colorsys.hsv_to_rgb((h + side * .085) % 1, s * .87, min(250, v * 1.3))
    highlight = lights.most_common(1)[0][0] if lights else (246, 244, 238)
    ink = darks.most_common(1)[0][0] if darks else (16, 20, 28)
    if luminance(ink) > .055:
        ink = (16, 20, 28)
    samples.sort(key=lambda t: -t[0])
    tiles = [encode_tile(t) for _, t in samples[:4]]
    if method == "auto":
        method = "texture" if texture else ("hybrid" if tiles else "procedural")
    if texture:
        if method not in ("hybrid", "texture", "extract"):
            raise ValueError("Choose texture, hybrid or extract with --texture")
        tiles = external_tiles(texture, layout)
    elif method == "texture":
        raise ValueError("--method texture requires --texture")
    if method == "procedural":
        tiles = []
    if not tiles and method in ("extract", "hybrid"):
        raise ValueError("No clean texture samples. Try --method auto or provide --texture")
    segmented = median(seams) > .009 and not neutral
    grain = median(v for v, _ in samples) if samples else 0
    strength = min(1, round(grain / 18, 3))
    shine = round(min(.92, .12 + strength * .44 + (.33 if segmented else 0)), 3)
    pattern = "cells" if segmented else ("grain" if strength > .15 else "smooth")
    return {
        "version": 1, "name": slug(folder.resolve().name), "method": method,
        "detail": detail, "body": body, "sampleCount": used,
        "palette": dict(primary=hex_color(primary), secondary=hex_color(secondary),
                        highlight=hex_color(highlight), outline=hex_color(ink)),
        "structure": dict(pattern=pattern, density=.55, irregularity=.67, seamWidth=.65),
        "surface": dict(roughness=round(1 - shine, 3), gloss=shine,
                        textureStrength=.64 if texture else round(.18 + .44 * strength, 3),
                        metallic=.22 if segmented else .06, transmission=.53 if segmented else .08),
        "geometry": dict(bevel=.68 if segmented else .34, depth=round(min(.9, median(variations) / 100), 3)),
        "lighting": dict(direction="top-left", reflection=shine, shadow=.30),
        "textureSource": "external" if texture else ("icons" if tiles else "none"),
        "tiles": tiles,
    }


def tile_bytes(text):
    if not isinstance(text, str) or len(text) > 1400:
        raise ValueError("Invalid material tile")
    data = base64.b64decode(text, validate=True)
    if len(data) != TILE ** 2:
        raise ValueError("Expected 32x32 luminance samples")
    return data


def validate_material(m):
    """Validate all values before inserting any colors into SVG or forming a path."""
    if not isinstance(m, dict) or type(m.get("version")) is not int or m["version"] != 1:
        raise ValueError("Expected material profile version 1")
    if (not isinstance(m.get("name"), str) or len(m["name"]) > 64 or
            slug(m["name"]) != m["name"]):
        raise ValueError("Expected a safe material name")
    def check_fields(obj, keys):
        if not isinstance(obj, dict) or set(obj) != set(keys.split()):
            raise ValueError(f"Expected material fields {keys}")
    pattern = {k: m[k] for k in ("motifs", "ornament") if k in m}
    if pattern:
        validate_pattern(pattern)
    check_fields({k: v for k, v in m.items() if k not in pattern},
                 "version name method detail body sampleCount palette structure surface geometry lighting textureSource tiles")
    if type(m["sampleCount"]) is not int or not 1 <= m["sampleCount"] <= 16:
        raise ValueError("Invalid sample count")
    if m["method"] not in METHODS[2:] or m["body"] not in ("light", "dark") or m["detail"] not in DETAILS:
        raise ValueError("Invalid material method, body or detail")
    check_fields(m["palette"], "primary secondary highlight outline")
    for color in m["palette"].values():
        if not isinstance(color, str) or not re.fullmatch("#[0-9a-fA-F]{6}", color):
            raise ValueError("Expected #RRGGBB material colors")
    for section, keys in (("structure", "pattern density irregularity seamWidth"),
                          ("surface", "roughness gloss textureStrength metallic transmission"),
                          ("geometry", "bevel depth"), ("lighting", "direction reflection shadow")):
        check_fields(m[section], keys)
        for key, value in m[section].items():
            if key in ("pattern", "direction"):
                continue
            if type(value) not in (float, int) or not 0 <= value <= 1:
                raise ValueError(f"{section}.{key} must be in [0, 1]")
    if m["structure"]["pattern"] not in ("smooth", "grain", "cells", "weave", "stripes"):
        raise ValueError("Unknown surface pattern")
    if m["lighting"]["direction"] not in ("top-left", "top-right", "bottom-left", "bottom-right"):
        raise ValueError("Unknown light direction")
    if not isinstance(m["tiles"], list) or len(m["tiles"]) > 4:
        raise ValueError("Expected at most four tiles")
    for tile in m["tiles"]:
        tile_bytes(tile)
    if (m["textureSource"] not in ("external", "icons", "none") or
            bool(m["tiles"]) != (m["method"] != "procedural") or
            bool(m["tiles"]) != (m["textureSource"] != "none") or
            (m["method"] == "texture" and m["textureSource"] != "external")):
        raise ValueError("Material method and texture source disagree")
    return m


def load_material(path):
    return validate_material(json.loads(Path(path).read_text(encoding="utf-8-sig")))


def save_material(path, m):
    if path.suffix.lower() != ".json":
        raise ValueError("Choose a .json material destination")
    replace_file(path, (json.dumps(validate_material(m), indent=2) + "\n").encode("utf-8"))


def summary(m):
    digest = hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest()
    return {**{k: v for k, v in m.items() if k != "tiles"}, "tileCount": len(m["tiles"]), "sha256": digest}


def texture_prompt(m):
    p = m["palette"]
    return (f"One square, opaque, borderless 2x2 material atlas with four equal panels. "
            f"Macro surfaces only, continuous within each panel, no text, objects, symbols or gutters. "
            f"Top left {p['primary']}, top right {p['secondary']}, bottom left {p['highlight']}, "
            f"bottom right {p['outline']}. Surface pattern {m['structure']['pattern']}, "
            f"gloss {m['surface']['gloss']}, roughness {m['surface']['roughness']}, "
            f"light from {m['lighting']['direction']}. Preserve fine luminance variations.")


def atlas_brief(m, route_file, destination):
    """Prepare a text-only, single-atlas request for the optional wallpaper API client."""
    route = json.loads(route_file.read_text(encoding="utf-8-sig"))
    fields = {"api", "provider", "model", "unit", "resolution"}
    if (not isinstance(route, dict) or set(route) - fields - {"ratio", "price"} or
            any(not isinstance(route.get(k), str) or not route[k].strip() for k in fields)):
        raise ValueError("Expected a single API route with provider, model, resolution and unit")
    if route["api"] in ("runway", "openai"):
        if route["resolution"] != "1024x1024" or "ratio" in route:
            raise ValueError("Select an API model with a square 1024x1024 preset")
    elif route["api"] in ("gemini", "elevenlabs", "higgsfield"):
        if route.get("ratio") != "1:1":
            raise ValueError("An atlas needs a 1:1 ratio")
    else:
        raise ValueError("Unknown API route")
    if destination.suffix.lower() != ".json" or destination.exists():
        raise ValueError("Choose a new JSON path for the brief")
    brief = dict(mode="express", subject="Cursor material atlas", prompt=texture_prompt(m),
                 size="1024x1024", total=1, routes=[route])
    replace_file(destination, (json.dumps(brief, indent=2, allow_nan=False) + "\n").encode())
