"""Sample local artwork, build portable design profiles and preview them offline."""
import argparse
import base64
import json
import re
from copy import deepcopy
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

ASSETS = Path(__file__).resolve().parents[1] / "assets"
SCHEMA = json.loads((ASSETS / "theme.schema.json").read_text("utf-8"))
EXTENSIONS = {".ico", ".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rgb(code):
    return bytes.fromhex(code[1:])


def hex_color(values):
    return "#" + bytes(values).hex().upper()


def mix(a, b, fraction):
    return hex_color(round(x + (y-x)*fraction) for x, y in zip(rgb(a), rgb(b)))


def luminance(code):
    channels = [v / 255 for v in rgb(code)]
    linear = [v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in channels]
    return sum(a*b for a, b in zip(linear, (.2126, .7152, .0722)))


def contrast(a, b):
    low, high = sorted([luminance(a), luminance(b)])
    return (high+.05)/(low+.05)


def readable(code, background, target, goal=4.5):
    for i in range(101):
        value = mix(code, target, i / 100)
        if contrast(value, background) >= goal:
            return value
    raise ValueError("No readable foreground for this background.")


def variant(palette, accent, dark):
    black, white = "#000000", "#FFFFFF"
    ordered = sorted(palette, key=luminance)
    darkest, brightest = ordered[0], ordered[-1]
    base, ink = (black, white) if dark else (white, black)
    shade, light = (darkest, brightest) if dark else (brightest, darkest)
    canvas = mix(mix(base, shade, .14), ink, .065 if dark else .02)
    surface = mix(canvas, ink, .06) if dark else mix(canvas, white, .84)
    hardest = surface if dark else canvas
    text = readable(mix(ink, light, .25), hardest, ink, 7)
    muted = readable(mix(hardest, text, .69), hardest, ink)
    accent = readable(accent, hardest, ink, 3)
    on_accent = max((white, black), key=lambda x: contrast(x, accent))
    return dict(canvas=canvas, surface=surface, text=text, muted=muted,
                border=mix(surface, text, .24), accent=accent, onAccent=on_accent)


def files(source):
    if source.is_file() and source.suffix.lower() in EXTENSIONS:
        return [source]
    paths = {}
    if source.is_dir():
        for parent in (source / "PNG", source):
            if parent.is_dir():
                for p in sorted(parent.iterdir()):
                    if p.is_file() and p.suffix.lower() in (".png", ".ico"):
                        paths.setdefault(p.stem.casefold(), p)
    if not paths:
        raise ValueError("Expected a local reference image or folder of PNG/ICO icons.")
    items = [paths[key] for key in sorted(paths)]
    count = min(len(items), 24)
    return [items[round(i*(len(items)-1)/max(1, count-1))] for i in range(count)]


def thumb(path, size):
    with Image.open(path) as image:
        if image.format == "ICO":
            image = image.ico.getimage(max(image.ico.sizes()))
        result = ImageOps.exif_transpose(image).convert("RGBA")
        result.thumbnail(size, Image.Resampling.LANCZOS)
        return result


def inspect(source):
    if source is None:
        return dict(kind="description", samples=0, colors=[]), []
    paths = files(source)
    icons = source.is_dir() or source.suffix.lower() == ".ico"
    samples, pixels = [], []
    for path in paths:
        sample = thumb(path, (112, 112) if icons else (360, 360))
        data = (sample.get_flattened_data() if hasattr(sample, "get_flattened_data")
                else sample.getdata())
        visible = [(r, g, b) for r, g, b, a in data if a >= 96]
        if visible:
            samples.append(sample)
            pixels.extend(visible)
    if not samples:
        raise ValueError("The reference contains no visible colors.")
    strip = Image.new("RGB", (len(pixels), 1))
    strip.putdata(pixels)
    colors = strip.quantize(colors=8).convert("RGB").getcolors()
    return dict(kind="icons" if icons else "image", samples=len(samples),
                colors=[hex_color(c) for _, c in sorted(colors, reverse=True)]), samples


def shape(value, rule=SCHEMA, path="theme"):
    """Validate the exact JSON Schema subset used by the bundled contract."""
    if "$ref" in rule:
        rule = SCHEMA["$defs"][rule["$ref"].split("/")[-1]]
    if "const" in rule:
        if value != rule["const"]:
            raise ValueError(f"{path}: unsupported version")
        return
    kind = rule["type"]
    if type(value) is not {"string": str, "object": dict, "array": list, "integer": int}[kind]:
        raise ValueError(f"{path}: expected {kind}")
    if kind == "object":
        missing = set(rule["required"]) - value.keys()
        extra = value.keys() - rule["properties"].keys()
        if missing or extra:
            raise ValueError(f"{path}: missing {sorted(missing)}, unexpected {sorted(extra)}")
        for key, child in value.items():
            shape(child, rule["properties"][key], path + "." + key)
    elif kind == "array":
        if not rule["minItems"] <= len(value) <= rule["maxItems"]:
            raise ValueError(f"{path}: invalid color count")
        for i, child in enumerate(value):
            shape(child, rule["items"], f"{path}[{i}]")
        if len(set(c.upper() for c in value)) != len(value):
            raise ValueError(f"{path}: duplicate colors")
    elif kind == "integer":
        if not rule["minimum"] <= value <= rule["maximum"]:
            raise ValueError(f"{path}: out of range")
    elif (len(value) > rule.get("maxLength", 500) or value not in rule.get("enum", [value])
          or not re.search(rule.get("pattern", r"\S"), value)):
        raise ValueError(f"{path}: invalid text or color")


def validate(profile):
    shape(profile)
    result = {}
    source = profile["source"]
    if (source["kind"] == "description") != (source["samples"] == 0) or (
            bool(source["samples"]) != bool(source["colors"])):
        raise ValueError("Inconsistent source metadata.")
    for mode, colors in profile["variants"].items():
        if any((luminance(colors[bg]) < .18) != (mode == "dark") for bg in ("surface", "canvas")):
            raise ValueError(f"{mode}: canvas and surface must match the variant.")
        ratios = {}
        pairs = [(fg, bg, 3 if fg == "accent" else 4.5)
                 for fg in ("text", "muted", "accent") for bg in ("surface", "canvas")]
        for fg, bg, goal in pairs + [("onAccent", "accent", 4.5)]:
            ratio = contrast(colors[fg], colors[bg])
            if ratio < goal:
                raise ValueError(f"{mode}: {fg} on {bg} is {ratio:.2f}, expected at least {goal}")
            ratios[f"{fg}/{bg}"] = round(ratio, 2)
        result[mode] = ratios
    return result


def build(brief, source):
    if not isinstance(brief, dict):
        raise ValueError("Expected a design brief object.")
    profile = deepcopy(brief)
    if "version" in profile or "source" in profile:
        raise ValueError("Use a brief without generated version or source fields.")
    profile.update(version="1.0", source=source)
    profile.setdefault("preferred", "dark")
    palette = profile.setdefault("palette", source["colors"])
    shape(palette, SCHEMA["properties"]["palette"], "palette")
    accent = profile.pop("accent", max(palette, key=lambda x: max(rgb(x))-min(rgb(x))))
    shape(accent, SCHEMA["$defs"]["variant"]["properties"]["accent"], "accent")
    variants = profile.setdefault("variants", {})
    if not isinstance(variants, dict) or not all(isinstance(v, dict) for v in variants.values()):
        raise ValueError("Expected a variants object.")
    for mode in ("light", "dark"):
        variants[mode] = {**variant(palette, accent, mode == "dark"), **variants.get(mode, {})}
    validate(profile)
    return profile


def embedded(image, photo=False):
    data = BytesIO()
    if photo and image.getextrema()[3] == (255, 255):
        image.convert("RGB").save(data, "JPEG", quality=90)
        fmt = "jpeg"
    else:
        image.save(data, "PNG")
        fmt = "png"
    return "data:image/" + fmt + ";base64," + base64.b64encode(data.getvalue()).decode()


def export(briefs, source, wallpaper, output):
    evidence, samples = inspect(source)
    profiles = [build(read(b), evidence) for b in briefs]
    if len({p["name"].casefold() for p in profiles}) != len(profiles):
        raise ValueError("Choose distinct names for the comparison.")
    if not wallpaper and evidence["kind"] == "image":
        wallpaper = source
    data = dict(themes=profiles, ratios=[validate(p) for p in profiles],
                icons=[embedded(i) for i in samples] if evidence["kind"] == "icons" else [],
                artwork=embedded(thumb(wallpaper, (1440, 960)), True) if wallpaper else None)
    template = (ASSETS / "preview.html").read_text(encoding="utf-8")
    page = template.replace("/*DATA*/", json.dumps(data, ensure_ascii=True).replace("<", r"\u003c"))
    output.mkdir(parents=True, exist_ok=False)
    for i, profile in enumerate(profiles, 1):
        parent = output if len(profiles) == 1 else output / f"{i:02}"
        parent.mkdir(exist_ok=True)
        target = parent / "theme.json"
        target.write_text(json.dumps(profile, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
        print(target)
    (output / "index.html").write_text(page, encoding="utf-8")
    print(output / "index.html")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("inspect").add_argument("source", type=Path)
    commands.add_parser("check").add_argument("profile", type=Path)
    create = commands.add_parser("build")
    create.add_argument("briefs", type=Path, nargs="+")
    create.add_argument("--source", type=Path)
    create.add_argument("--wallpaper", type=Path, help="Local scene for the preview only")
    create.add_argument("--output", type=Path, required=True, help="New directory")
    args = parser.parse_args()
    try:
        if args.action == "inspect":
            print(json.dumps(inspect(args.source)[0], indent=2))
        elif args.action == "check":
            print(json.dumps(validate(read(args.profile)), indent=2))
        else:
            export(args.briefs, args.source, args.wallpaper, args.output)
    except (OSError, ValueError, TypeError, Image.DecompressionBombError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
