"""Material Lab: resolve project vectors and render compact and full Blender scenes."""
from __future__ import annotations

import base64
import colorsys
import hashlib
import io
import re
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

import engine
import vector_art

HERE = Path(__file__).resolve().parent
NS = "http://www.w3.org/2000/svg"
STYLES = {
    "calibre": "watch dial with luminous indices and a knurled bezel",
    "iris": "camera shutter with a turned lens barrel",
    "forma": "porcelain key and offset thumb switch",
    "nixie": "glowing discharge tube in a nickel socket",
    "silicon": "microchip with gold contacts and wire bonds",
    "summit": "layered mountains under a bronze arch",
    "forge": "enamelled steel case with hazard stripes",
    "tide": "seascape of layered, curved waves",
    "apex": "alloy wheel, brake disc and rubber tread",
}
# Optical color choices of the original set, only while the project color matches.
ACCENTS = {
    ("Music", "#E5484D"): 0, ("GitHub", "#8B949E"): 1, ("Games", "#7B61FF"): 2,
    ("Docker", "#2496ED"): 3, ("Downloads", "#12A594"): 4, ("Settings", "#9AA7B5"): 5,
}
LOCAL_MARKS = {"GitHub": "simple-icons/github.svg", "Docker": "logos/docker-icon.svg"}


def palette(name, entry):
    color = entry["color"].upper()
    if (name, color) in ACCENTS:
        return ACCENTS[name, color]
    hue, sat, _ = colorsys.rgb_to_hsv(*bytes.fromhex(color.lstrip("#")))
    if sat < .18:
        return 5
    hue *= 360
    return next(index for limit, index in ((18, 0), (68, 2), (175, 4), (248, 3), (323, 1), (361, 0))
                if hue < limit)


def artwork(root, imports, style, name, entry):
    """Return a project SVG and whether it is a logo rather than a two-layer emblem."""
    # Older series store shared SVG sources under captivamono.
    for key in (style, "materiallab", "captivamono", "captivaink"):
        shared = key in {"captivamono", "captivaink"}
        if shared and name in LOCAL_MARKS:
            path = root / "_source/third-party" / LOCAL_MARKS[name]
            if path.is_file():
                return path, True
        spec = imports.get(key, {})
        ref = spec.get("art", {}).get(name)
        if not ref:
            continue
        kind, _, item = ref.partition(":")
        # Only inherit single-color logos. Full color illustrations need their project emblem.
        if shared and kind not in {"si", "logo"}:
            continue
        source = spec.get("art_sources", {}).get(kind)
        if source and item:
            filename = source["file"].format(name=item, slug=item.lower().replace(" ", "_"))
            path = root / source["dir"] / filename
            if path.suffix.lower() == ".svg" and path.is_file():
                if shared and kind == "logo":
                    text = path.read_text(encoding="utf-8-sig")
                    if not vector_art.vector_only(text) or re.search(r"<(?:mask|defs|use)\b", text):
                        continue
                return path, True
        if not shared:
            raise ValueError(f"{name}: expected an available SVG for {key} art {ref!r}")
    for base in (root / "_source", HERE.parent / "assets"):
        path = base / "emblems" / entry["emblem"] / "master.svg"
        if path.is_file():
            return path, False
    raise FileNotFoundError(f"{name}: missing SVG emblem {entry['emblem']}")


def layers(source, logo):
    text = source.read_text(encoding="utf-8-sig")
    if not vector_art.vector_only(text):
        raise ValueError(f"Expected a self-contained vector SVG: {source}")
    svg = ET.fromstring(text)
    if svg.tag.split("}")[-1] != "svg":
        raise ValueError(f"Not an SVG: {source}")
    if logo:
        return {"shape": text}
    parts = {}
    for key in ("shape", "details"):
        piece = ET.Element(f"{{{NS}}}svg", {"viewBox": svg.attrib["viewBox"]})
        for group in svg.iter(f"{{{NS}}}g"):
            if group.get("id") == key and len(group):
                group.set("fill", "#000000")
                piece.append(group)
        if len(piece):
            parts[key] = ET.tostring(piece, encoding="unicode")
    if not parts.get("shape"):
        raise ValueError(f"Missing shape group: {source}")
    return parts


def outline_strokes(items):
    """Blender's SVG importer discards stroke thickness. Trace only the generated
    alpha mask of each SVG layer, on the same square grid to keep inlays aligned."""
    try:
        import vtracer
    except ImportError:
        raise SystemExit("Stroke emblems require vtracer >= 1.0 (doctor.ps1 -Feature mono).")
    if not hasattr(vtracer, "convert_pixels"):
        raise SystemExit("Stroke emblems require vtracer >= 1.0 with convert_pixels.")
    config = vtracer.Config(clustering="color-cluster", hierarchical="stacked", mode="spline",
                            filter_speckle=8, color_precision=6, layer_difference=24, max_colors=2)
    for path, image in engine.render(items, supersample=1).items():
        mask = Image.new("RGBA", image.size)
        mask.putalpha(image.getchannel("A").point(lambda x: 255 if x >= 128 else 0))
        svg = vtracer.convert_pixels(mask.tobytes(), *image.size, config)
        if "<path " not in svg:
            raise ValueError(f"No filled contours in SVG layer {path}")
        path.write_text(svg, encoding="utf-8")


def digest(*parts):
    return hashlib.sha256(b"\0".join(parts)).hexdigest()[:24]


def vectors(cache, sources, force):
    result, trace = {}, {}
    for source, logo in sources:
        parts = layers(source, logo)
        key = digest(b"outline-v1", *[part.encode() for part in parts.values()])
        folder = cache / "vectors" / key
        folder.mkdir(parents=True, exist_ok=True)
        strokes = any(re.search(r"\bstroke(?:-width)?\s*[=:]", text) for text in parts.values())
        files = {}
        for role, svg in parts.items():
            path = folder / f"{role}.svg"
            files[role] = str(path)
            if path.is_file() and path.stat().st_size and not force:
                continue
            if strokes:
                trace[path] = (path, 512, svg)
            else:
                path.write_text(svg, encoding="utf-8")
        result[source, logo] = files
    if trace:
        outline_strokes(list(trace.values()))
    return result


@dataclass(frozen=True)
class Renders:
    folder: Path

    def frames(self, sizes):
        frames = {}
        for resolution in (144, 512):
            targets = [n for n in sizes if (n <= 32) == (resolution == 144)]
            if targets:
                with Image.open(self.folder / f"{resolution}.png") as original:
                    for n in targets:
                        frames[n] = original.resize((n, n), Image.Resampling.LANCZOS)
        return frames

    def image_tag(self, size):
        stream = io.BytesIO()
        self.frames([size])[size].save(stream, format="PNG")
        data = base64.b64encode(stream.getvalue()).decode("ascii")
        return f'<image width="{size}" height="{size}" href="data:image/png;base64,{data}"/>'

    def svg(self, size):
        return (f'<svg xmlns="{NS}" width="{size}" height="{size}" viewBox="0 0 {size} {size}">'
                f'{self.image_tag(size)}</svg>')


def valid(path, size):
    try:
        with Image.open(path) as image:
            return (image.size == (size, size) and image.mode == "RGBA"
                    and image.getchannel("A").getextrema() == (0, 255))
    except (OSError, ValueError):
        return False


def prepare(root, jobs, imports, force=False):
    """Batch missing renders. No reference PNG, theme lookup or prototype directory is used."""
    requested = {(style, name): entry for style, name, entry in jobs if style in STYLES}
    if not requested:
        return {}
    import emblem_3d

    root = Path(root).resolve()
    cache = root / "_source/blender/materials"
    sources = {key: artwork(root, imports, *key, entry) for key, entry in requested.items()}
    files = vectors(cache, dict.fromkeys(sources.values()), force)
    version = digest(*(p.read_bytes().replace(b"\r\n", b"\n") for p in
                       (Path(__file__), HERE / "blender_materials.py", HERE / "blender_objects.py")))
    prepared, pending = {}, []
    for (style, name), entry in requested.items():
        source, logo = sources[style, name]
        parts = files[source, logo]
        index = palette(name, entry)
        ident = digest(version.encode(), name.encode(), bytes([index, logo]),
                       *(Path(p).read_bytes() for p in parts.values()))
        folder = cache / style / ident
        prepared[style, name] = Renders(folder)
        folder.mkdir(parents=True, exist_ok=True)
        for size, samples in ((512, 44 if style == "calibre" else 42), (144, 16)):
            path = folder / f"{size}.png"
            if force or not valid(path, size):
                pending.append(dict(parts, style=style, name=name, palette=index, logo=logo, size=size,
                                    samples=samples, layer_step=0 if style == "calibre" else .000000065,
                                    out=str(path)))
    for start in range(0, len(pending), 48):
        batch = pending[start:start + 48]
        print(f"Blender: rendering {start + 1}-{start + len(batch)} of {len(pending)}", flush=True)
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            if not emblem_3d.run_jobs(batch, Path(tmp) / "jobs.json", "blender_materials.py"):
                raise RuntimeError("Blender failed to render Material Lab objects")
        for job in batch:
            if not valid(job["out"], job["size"]):
                raise ValueError(f"Invalid Blender output for {job['style']}/{job['name']}")
    return prepared


def make(ns):
    def drawing(style):
        def draw(n, color, d, ident, shape):
            root = ns["paths"].root()
            series = ns["load_series"](root)
            name = d.get("icon")
            entry = series["icons"].get(name)
            if not entry:
                # Only the standalone SVG inspector can lack a project icon.
                return ns["style_flat"](n, color, d, ident, shape)
            jobs = [(style, name, dict(entry, color=color))]
            result = prepare(root, jobs, series.get("imports", {}))
            return "", result[style, name].image_tag(n)
        return draw

    return {key: (f"Blender: {description}", drawing(key))
            for key, description in STYLES.items()}
