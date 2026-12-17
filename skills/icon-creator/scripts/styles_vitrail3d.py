"""Resolve SVG artwork, cut Eclat panels and batch Blender renders."""
from __future__ import annotations

import colorsys
import json
import eclat
import sys
import tempfile
from pathlib import Path

from PIL import Image

import engine
import styles_material_lab as lab

HERE = Path(__file__).resolve().parent
STYLE = "vitrail3d"
PALETTES = [
    '660B31 9D0C30 CC1631 EF3F42 B11254 D23580 F87026 F79740',
    '141951 292271 4347B7 5759CD 3755A2 307DC9 82C9EA 8E75E9',
    '2F145E 51129A 7321BF 8B42EA AB3FD6 C348C3 4546DE 5872FE',
    '06285D 063786 0658B5 0079D1 008DBB 19BCE5 27E3E6 559DFF',
    '023B42 005149 047661 009771 00B597 03B9B0 58D88D B7E76A',
    '0E2240 253960 37537A 51749A 427999 5E9FB7 8ED4E4 7D99DB',
    '692018 9F3314 BD5018 DC6F14 EF9B16 FFBE37 FAA555 FFDC74',
    '510E47 77114C AE1464 D22D91 E83795 D94ED4 FF87BF FF6F6C',
    '073449 014965 066B80 018E9B 159FB9 33C5C6 74E0E2 8AD1FE',
    '1B3924 17562D 247938 499834 56AD4F 8FC34E ADD66D 89DBAC',
]


def palette(name, entry):
    color = entry["color"].upper()
    if (name, color) in lab.ACCENTS:
        return lab.ACCENTS[name, color]
    hue, sat, _ = colorsys.rgb_to_hsv(*bytes.fromhex(color.lstrip("#")))
    if sat < .17:
        return 5
    wheel = [(16, 0), (71, 6), (145, 9), (178, 4), (196, 8),
             (227, 3), (248, 1), (294, 2), (342, 7), (361, 0)]
    return next(i for limit, i in wheel if hue * 360 < limit)


class Renders(lab.Renders):
    """Match the cell margins of the approved Eclat drawings at each Windows size."""
    def frames(self, sizes):
        frames = {}
        for resolution in (144, 512):
            targets = [n for n in sizes if (n <= 32) == (resolution == 144)]
            if not targets:
                continue
            with Image.open(self.folder / f"{resolution}.png") as image:
                box = image.getchannel("A").point(lambda x: 255 if x > 127 else 0).getbbox()
                tile = image.crop(box)
                for n in targets:
                    if n == resolution:
                        frames[n] = image.copy()
                        continue
                    m = engine.tile_margin(n)
                    size = n - 2 * m
                    canvas = Image.new("RGBA", (n, n))
                    extent = max(tile.size)
                    w, h = (max(1, round(axis * size / extent)) for axis in tile.size)
                    canvas.paste(tile.resize((w, h), Image.Resampling.LANCZOS), ((n-w)//2, (n-h)//2))
                    frames[n] = canvas
        return frames


def cutter(root):
    """Keep the geometry dependencies optional for other styles and cache hits."""
    extra = str(root / "_source/blender/vitrail3d/deps")
    sys.path.append(extra)
    try:
        import vitrail_cuts
        return vitrail_cuts
    except ImportError as exc:
        raise RuntimeError("Vitrail3D requires Shapely 2 and fontTools. "
                           "See references/vitrail3d.md for project-local setup.") from exc
    finally:
        sys.path.remove(extra)


def model_version():
    modules = ("styles_vitrail3d", "vitrail_cuts", "eclat_panels", "blender_vitrail3d",
               "blender_objects", "blender_materials", "styles_advanced", "style_helpers")
    return lab.digest(*[(HERE / f"{mod}.py").read_bytes().replace(b"\r\n", b"\n")
                         for mod in modules])


def render_folder(root, style, name, entry, parts, logo, version, settings):
    gamepad = name == "Games" and entry["emblem"] == "gamepad" and not logo
    colors = PALETTES[palette(name, entry)]
    ident = lab.digest(version.encode(), style.encode(), name.encode(), colors.encode(),
                       bytes([gamepad, logo]), json.dumps(settings, sort_keys=True).encode(),
                       *(Path(p).read_bytes() for p in parts.values()))
    return root / "_source/blender" / style / "renders" / ident


def prepare(root, jobs, imports, force=False):
    """Render a mixture of layouts, with no reads from theme pictures or prototype galleries."""
    requested = {(s, n): e for s, n, e in jobs if s in eclat.STYLES}
    if not requested:
        return {}
    import emblem_3d

    root = Path(root).resolve()
    cache = root / "_source/blender" / STYLE
    config = eclat.project_settings(root)
    controls = {s: eclat.settings(s, config) for s in {key[0] for key in requested}}
    sources = {}
    for (style, name), entry in requested.items():
        # A specific output mapping takes precedence over its base style's SVG artwork.
        base = eclat.STYLES[style]
        key = style if name in imports.get(style, {}).get("art", {}) else base
        sources[style, name] = lab.artwork(root, imports, key, name, entry)
    files = lab.vectors(cache, dict.fromkeys(sources.values()), force)
    version = model_version()
    prepared, pending = {}, []
    for (style, name), entry in requested.items():
        source, logo = sources[style, name]
        parts = files[source, logo]
        folder = render_folder(root, style, name, entry, parts, logo, version, controls[style])
        prepared[style, name] = Renders(folder)
        folder.mkdir(parents=True, exist_ok=True)
        for size in (512, 144):
            path = folder / f"{size}.png"
            if force or not lab.valid(path, size):
                pending.append((style, name, size, path))

    if not pending:
        return prepared
    geometry = cutter(root)
    if any(eclat.STYLES[item[0]] != "vitrail" for item in pending):
        import eclat_panels

    # A Cycles session keeps one resolution for consistent compact antialiasing.
    drawings = {}
    finished = 0
    for resolution in (512, 144):
        queue = [item for item in pending if item[2] == resolution]
        for start in range(0, len(queue), 48):
            batch = []
            for style, name, size, path in queue[start:start + 48]:
                entry = requested[style, name]
                settings = controls[style]
                base = eclat.STYLES[style]
                source = sources[style, name]
                gamepad = name == "Games" and entry["emblem"] == "gamepad" and not source[1]
                index = palette(name, entry)
                try:
                    # The six framed panels keep a single layer's native path winding.
                    # Vitrail retains its earlier detail subtraction and ring ordering.
                    single = source[1] or (base != "vitrail" and "details" not in files[source])
                    if (source, single) not in drawings:
                        drawings[source, single] = geometry.artwork(files[source], single)
                    art = drawings[source, single]
                    if base == "vitrail":
                        pieces = geometry.pieces(name, art, PALETTES[index].split(), size == 144,
                                                 gamepad, settings["joints"])
                        panel = dict(pieces=pieces, metal="23222A", bright="6E7481")
                    else:
                        panel = eclat_panels.Panel(base, name, art, size == 144, gamepad,
                                                  index, settings["joints"]).cut()
                except Exception as exc:
                    raise ValueError(f"{style}/{name}: cannot cut glass for {source[0]}: {exc}") from exc
                batch.append(dict(panel, name=name, size=size, base=base, eclat=settings, out=str(path)))
            print(f"Eclat {resolution}px: rendering {finished+1}-{finished+len(batch)} of {len(pending)}",
                  flush=True)
            with tempfile.TemporaryDirectory(dir=cache) as tmp:
                if not emblem_3d.run_jobs(batch, Path(tmp) / "jobs.json", "blender_vitrail3d.py"):
                    raise RuntimeError("Blender failed to render Eclat panels")
            for job in batch:
                if not lab.valid(job["out"], job["size"]):
                    raise ValueError(f"Invalid {job['base']} render for {job['name']}")
            finished += len(batch)
    return prepared


def make(ns):
    def drawing(style):
        def draw(n, color, d, ident, shape):
            root = ns["paths"].root()
            series = ns["load_series"](root)
            name = d.get("icon")
            entry = series["icons"].get(name)
            if not entry:
                return ns["style_flat"](n, color, d, ident, shape)
            jobs = [(style, name, dict(entry, color=color))]
            renders = prepare(root, jobs, series.get("imports", {}))
            return "", renders[style, name].image_tag(n)
        return draw

    return {style: ("Blender: Eclat " + eclat.PROFILES[base], drawing(style))
            for style, base in eclat.STYLES.items()}
