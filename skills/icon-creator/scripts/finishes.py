"""Ordered optical finishes on generated vector drawings or Material Lab scenes."""
from __future__ import annotations

import base64
import math
import sys
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

import eclat
import engine
import styles_atelier
import styles_material_lab as lab
import vector_art

EFFECTS = {
    "caustique": "concentrated light refracted by rippling water",
    "anodisation": "colored brushed metal with directional highlights",
    "laque": "deep lacquer with reflected studio lights",
    "patine": "weathered copper with turquoise oxidation",
    "vernis": "selective satin resin with polished relief, copper traces and plated contacts on PCB",
}
VECTOR = frozenset("""
    obsidian flat lowpoly vitrail origami comic carbon glitch sketch pcb onyx
    artdeco longshadow linocut ukiyo stamp clapper dunes bokeh tahoe sequoia
""".split())
BASES = VECTOR.union(lab.STYLES, styles_atelier.STYLES)
_INTENSITY = ContextVar("finish_intensity", default=None)


def split(key):
    """Split an explicit key without expanding the default style list."""
    base, _, suffix = (key or "").partition("-")
    if not suffix or (base not in BASES and base not in eclat.STYLES):
        return None
    effects = suffix.split("-")
    if len(set(effects)) != len(effects) or any(fx not in EFFECTS for fx in effects):
        return None
    return base, suffix


def resolve(base, effect):
    """Append an ordered sequence to a native layout, Eclat panel or finished key."""
    key = base
    for layer in effect.split("+"):
        if layer == "eclat":
            if split(key):
                raise ValueError("Eclat constructs the panel and must come first")
            key = eclat.resolve(key)
        else:
            if layer not in EFFECTS:
                raise ValueError(f"Unknown finish {layer!r}. Choose from {', '.join(EFFECTS)}")
            if key not in BASES and key not in eclat.STYLES and not split(key):
                raise ValueError(f"Unsupported finish base {key!r}. See references/finishes.md")
            if layer in key.split("-")[1:]:
                raise ValueError(f"Duplicate finish {layer!r}. Adjust its intensity instead")
            key += "-" + layer
    return key


def description(key):
    base, suffix = split(key)
    return base + " with " + " then ".join(EFFECTS[fx] for fx in suffix.split("-"))


def _factor(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 2:
        raise ValueError("Intensity must be a finite number from 0 to 2")
    return float(value)


def _values(mapping, allowed):
    if not isinstance(mapping, dict) or not set(mapping).issubset(allowed):
        raise ValueError(f"Expected a strength mapping for {', '.join(allowed)}")
    return {name: _factor(v) for name, v in mapping.items()}


@contextmanager
def intensity(value):
    """Temporarily set all strengths or only the specified optical layers."""
    if value is not None:
        value = (_values(value, EFFECTS) if isinstance(value, dict)
                 else dict.fromkeys(EFFECTS, _factor(value)))
    token = _INTENSITY.set(value)
    try:
        yield
    finally:
        _INTENSITY.reset(token)


def settings(key, config):
    """Read intensities by name but always execute in the key's order."""
    if not isinstance(config, dict):
        raise ValueError("effects.finishes must be an object")
    base, suffix = split(key)
    layers = suffix.split("-")
    values = _values(config.get(key, {}), layers)
    if suffix == "laque" and base in eclat.LACQUER:
        values.setdefault("laque", eclat.LACQUER[base])
    values.update(_INTENSITY.get() or {})
    return tuple((fx, values.get(fx, 1.0)) for fx in layers)


def add_arguments(parser):
    parser.add_argument("--effect", action="append", metavar="LAYER[:VALUE][+...]",
                        help="Apply in order, repeating --effect or using +. Eclat first if used. "
                             "Finishes: " + ", ".join(EFFECTS))
    parser.add_argument("--intensity", action="append", type=float, metavar="FACTOR",
                        help="Optical strength from 0 to 2. Supply once for all or once per finish")
    eclat.add_controls(parser)


def parse_layers(tokens, factors):
    """Normalize both CLI spellings before resolving any style or writing files."""
    names, values = [], {}
    for token in tokens:
        for item in token.casefold().replace("\u00e9", "e").split("+"):
            name, colon, amount = item.strip().partition(":")
            if name == "eclat":
                if names or colon:
                    raise ValueError("Use Eclat once, first, with --glass, --reflections and --joints")
            elif name not in EFFECTS:
                raise ValueError(f"Unknown effect {name!r}. Choose eclat or {', '.join(EFFECTS)}")
            elif name in names:
                raise ValueError(f"Duplicate finish {name!r}")
            if colon:
                values[name] = _factor(float(amount))
            names.append(name)
    optical = [name for name in names if name != "eclat"]
    if factors:
        if not optical:
            raise ValueError("--intensity requires an optical --effect")
        if values or len(factors) not in (1, len(optical)):
            raise ValueError("Use layer:value or --intensity once for all or once per optical finish")
        values = (dict.fromkeys(optical, _factor(factors[0])) if len(factors) == 1
                  else {fx: _factor(v) for fx, v in zip(optical, factors)})
    return names, values


def arguments(args, parser):
    """Return scoped Eclat and optical controls, keeping single-effect commands valid."""
    try:
        names, values = parse_layers(args.effect or [], args.intensity or [])
        controls = {k: getattr(args, k) for k in eclat.DEFAULTS if getattr(args, k) is not None}
        if not (names or controls):
            return {}, None
        if args.style_folders or args.try_file or not (args.style or args.prototype or args.compare):
            raise ValueError("Name a base with --style, --prototype or --compare")

        def target(key):
            result = resolve(key, "+".join(names)) if names else key
            if controls and result.partition("-")[0] not in eclat.STYLES:
                raise ValueError("--glass, --reflections and --joints require an Eclat panel")
            return result

        for option in ("prototype", "compare"):
            keys = getattr(args, option)
            if keys is not None:
                if not keys and not args.style:
                    raise ValueError(f"Name a base with --{option}")
                setattr(args, option, list(dict.fromkeys(target(k) for k in (keys or [args.style]))))
        if args.style:
            args.style = target(args.style)
        return eclat.validate(controls), values
    except ValueError as exc:
        parser.error(str(exc))


def optics(root):
    """Load NumPy only for finishes and Mosaic, including the project's optional local packages."""
    extra = str(root / "_source/blender/vitrail3d/deps")
    sys.path.append(extra)
    try:
        import finish_optics
        return finish_optics
    except ModuleNotFoundError as exc:
        if exc.name != "numpy":
            raise
        raise RuntimeError("Mosaic and optical finishes require NumPy. See references/finishes.md.") from exc
    finally:
        sys.path.pop()


def check_svg(svg):
    """Permit only vector art, including the inline SVG logos of the native sets."""
    if "<image" not in svg:
        if not vector_art.vector_only(svg):
            raise ValueError("Expected vector artwork for a finish")
        return
    tree = ET.fromstring(svg)
    prefix = "data:image/svg+xml;base64,"
    for parent in tree.iter():
        for tag in list(parent):
            if tag.tag.rsplit("}", 1)[-1] != "image":
                continue
            uri = tag.get("href", "")
            if not uri.startswith(prefix) or not vector_art.vector_only(
                    base64.b64decode(uri[len(prefix):], validate=True).decode("utf-8-sig")):
                raise ValueError("Only embedded SVG logos are supported")
            parent.remove(tag)
    if not vector_art.vector_only(ET.tostring(tree, encoding="unicode")):
        raise ValueError("Expected vector artwork for a finish")


class Drawings:
    """Render a batch from its native size-specific drawings, never from a gallery."""
    def __init__(self):
        self.sources = {}
        self.buffers = {}

    def add(self, fi, root, key, entry, *, material_map=False):
        base, name = key
        emblem = fi.find_emblem(root, entry["emblem"])
        drawings = {n: fi.icon_svg(n, base, entry["color"], emblem, entry.get("shape", "folder"), name,
                                   material_map=material_map)
                    for n in fi.GEOMETRY}
        for svg in drawings.values():
            check_svg(svg)
        self.sources[key + ("materials",) if material_map else key] = drawings
        return lab.digest(engine.renderer().encode(), *(s.encode() for s in drawings.values()))

    def frames(self, key, sizes):
        items = [((k, n), n, engine.source_for(n, source))
                 for k, source in self.sources.items() for n in sizes if (k, n) not in self.buffers]
        if items:
            self.buffers.update(engine.render(items))
        return {n: self.buffers[key, n] for n in sizes}


@dataclass(frozen=True)
class Renders(lab.Renders):
    """Expose the same frame and preview API as the modeled styles."""
    base: tuple
    scene: object
    layers: tuple
    shader: object

    def frames(self, sizes):
        frames = (self.scene.frames(self.base, sizes) if isinstance(self.scene, Drawings)
                  else self.scene.frames(sizes))
        for effect, strength in self.layers:
            if strength:
                if effect == "vernis" and self.base[0] == "pcb":
                    masks = self.scene.frames(self.base + ("materials",), sizes)
                    frames = {n: self.shader.apply(image, effect, strength, materials=masks[n])
                              for n, image in frames.items()}
                else:
                    frames = {n: self.shader.apply(image, effect, strength) for n, image in frames.items()}
        if (48 in frames and self.base[0] in eclat.LACQUER
                and self.layers == (("laque", eclat.LACQUER[self.base[0]]),)):
            frames[48] = self.shader.balance_desktop_frame(frames[48])
        return frames


def prepare(fi, root, jobs, imports, force=False):
    """Share each source across originals, stacks and comparisons, even on forced builds."""
    jobs = list(jobs)
    selected = {(key, name): entry for key, name, entry in jobs if split(key)}
    if not selected:
        return fi.prepare_models(root, jobs, imports, force)
    shader = optics(root)
    config = fi.load_series(root).get("effects", {}).get("finishes", {})
    layers = {key: settings(key, config) for key in dict.fromkeys(k for k, _ in selected)}
    version = lab.digest(*(Path(p).read_bytes().replace(b"\r\n", b"\n")
                           for p in (__file__, shader.__file__, shader.atelier_materials.__file__)))
    bases = {(split(key)[0], name): entry for (key, name), entry in selected.items()}
    requested = {(k, n): e for k, n, e in jobs if k in fi.OBJECT_STYLES}
    modeled = {**requested, **{pair: e for pair, e in bases.items() if pair[0] in fi.OBJECT_STYLES}}
    models = fi.prepare_models(root, [(k, n, e) for (k, n), e in modeled.items()], imports, force)
    drawings = Drawings()
    sources = {}
    # One map per PCB icon shared by both layer orders. Batch it with the original drawings.
    maps = {}
    for pair, entry in bases.items():
        if pair[0] in fi.OBJECT_STYLES:
            model = models[pair]
            sources[pair] = model, model.folder.name
        else:
            sources[pair] = drawings, drawings.add(fi, root, pair, entry)
    result = {pair: models[pair] for pair in requested}
    for key, name in selected:
        base, _ = split(key)
        scene, code = sources[base, name]
        if base == "pcb" and dict(layers[key]).get("vernis"):
            if name not in maps:
                maps[name] = drawings.add(fi, root, (base, name), selected[key, name], material_map=True)
            code += maps[name]
        ident = lab.digest(version.encode(), code.encode(), key.encode(), repr(layers[key]).encode())
        result[key, name] = Renders(Path(ident), (base, name), scene, layers[key], shader)
    return result
