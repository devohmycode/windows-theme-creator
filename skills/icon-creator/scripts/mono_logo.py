"""A colored SVG logo turned into a one-color pictogram (vector), as Simple Icons draws brands.

Every filled shape is read in document order with its color (fill attribute, style, CSS class or
gradient, inherited from its groups) and its opacity:
- a light shape (white letter, light detail) becomes a cut: the tile shows through;
- a translucent shape (a drop shadow under a plate) is left out;
- any other shape becomes ink, ringed by a thin cut so that it stands apart from the layers under
  it (the plate of an Office logo from its pages): the gap, in % of the logo's size (3: it
  still shows on a 48 px icon).
The result is black on transparent, ready for a style that sets its own ink (captivaink).

A picture (PNG, ICO, JPEG, WebP) is first vectorized with vtracer (pip install vtracer; Rust,
MIT/Apache-2.0): its largest image, enlarged to at least 512 px, cut into flat color areas stacked
as layers (traced/<name>.svg beside the result), which then go through the same conversion. The
larger the picture, the cleaner the shapes: a 256 px logo traces well, a 32 px one only roughly.

Usage:
    python mono_logo.py <in.svg|png|ico> <out.svg> [--gap 3] [--light 0.80] [--colors 12] [--check]
    python mono_logo.py --batch <folder> <out folder> [--check]   every SVG, PNG, ICO, JPEG, WebP; <name>.svg
    python mono_logo.py --check-only <out.svg>...      the legibility verdict of existing pictograms

--check and --check-only measure each result with legibility.py (specks, lost detail, thin cuts,
blur at 48 and 16 px) and print its verdict, pass / warn / fail; a fail means the conversion is
not legible at the desktop size and the logo should be redrawn by hand (references/redraw.md).
"""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

NS = "http://www.w3.org/2000/svg"
XL = "http://www.w3.org/1999/xlink"
ET.register_namespace("", NS)
ET.register_namespace("xlink", XL)
SHAPES = {"path", "rect", "circle", "ellipse", "polygon", "polyline"}


def tag(el):
    return el.tag.split("}")[-1]


def css_rules(root):
    rules = {}
    for st in root.iter(f"{{{NS}}}style"):
        for sel, body in re.findall(r"([^{}]+)\{([^}]*)\}", st.text or ""):
            props = dict((k.strip(), v.strip()) for k, v in
                         (p.split(":", 1) for p in body.split(";") if ":" in p))
            for one in sel.split(","):
                one = one.strip()
                if one.startswith("."):
                    rules.setdefault(one[1:], {}).update(props)
    return rules


def props_of(el, rules):
    out = {}
    for cls in (el.get("class") or "").split():
        out.update(rules.get(cls, {}))
    for key in ("fill", "opacity", "fill-opacity", "stroke", "display"):
        if el.get(key) is not None:
            out[key] = el.get(key)
    for p in (el.get("style") or "").split(";"):
        if ":" in p:
            k, v = p.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def _parse_opacity(value, default: float = 1.0) -> float:
    if value is None:
        return default
    s = str(value).strip().lower()
    if not s or s in ("inherit", "initial", "unset"):
        return default
    try:
        v = float(s[:-1]) / 100.0 if s.endswith("%") else float(s)
        return min(1.0, max(0.0, v))
    except ValueError:
        return default


def rgb(value, gradients):
    value = value.strip()
    m = re.match(r"url\(#([^)]+)\)", value)
    if m:
        stops = gradients.get(m.group(1), [])
        cols = [rgb(s, gradients) for s in stops]
        cols = [c for c in cols if c]
        return tuple(sum(c[k] for c in cols) / len(cols) for k in range(3)) if cols else (0, 0, 0)
    if value.startswith("#"):
        h = value[1:]
        if len(h) in (3, 4):
            h = "".join(ch * 2 for ch in h[:3])
        elif len(h) == 8:
            h = h[:6]
        if len(h) == 6:
            return tuple(int(h[k:k + 2], 16) for k in (0, 2, 4))
    m = re.match(r"rgba?\(([^)]*)\)", value, re.I)
    if m:
        parts = [v.strip() for v in re.split(r"[\s,/]+", m.group(1).strip()) if v.strip()]
        if len(parts) >= 3:
            return tuple(float(v.rstrip("%")) * (2.55 if v.endswith("%") else 1) for v in parts[:3])
    named = {"white": (255, 255, 255), "black": (0, 0, 0)}
    if value.lower() in named:
        return named[value.lower()]
    try:
        from PIL import ImageColor
        return ImageColor.getrgb(value)[:3]
    except (ImportError, ValueError):
        return None


def gradient_stops(root):
    grads, links = {}, {}
    for g in root.iter():
        if tag(g) in ("linearGradient", "radialGradient") and g.get("id"):
            stops = []
            for s in g:
                if tag(s) == "stop":
                    c = s.get("stop-color") or dict(
                        (k.strip(), v.strip()) for k, v in (p.split(":", 1) for p in (s.get("style") or "").split(";") if ":" in p)
                    ).get("stop-color")
                    if c:
                        stops.append(c)
            grads[g.get("id")] = stops
            href = g.get(f"{{{XL}}}href") or g.get("href")
            if href:
                links[g.get("id")] = href.lstrip("#")
    for gid, target in links.items():
        if not grads.get(gid):
            grads[gid] = grads.get(target, [])
    return grads


def light(color):
    lin = [(c / 255) / 12.92 if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in color]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def convert(src: Path, dst: Path, gap: float = 3.0, light_limit: float = 0.80) -> dict:
    root = ET.parse(src).getroot()
    rules, grads = css_rules(root), gradient_stops(root)
    vb = root.get("viewBox") or f"0 0 {root.get('width', '100').rstrip('px')} {root.get('height', '100').rstrip('px')}"
    x0, y0, w, h = (float(v) for v in vb.replace(",", " ").split())
    stroke = max(w, h) * gap / 100
    layers, counts = [], {"ink": 0, "cut": 0, "skipped": 0}

    def walk(el, inherited, transforms, clip):
        if tag(el) in ("defs", "style", "title", "desc", "metadata", "clipPath", "mask",
                       "linearGradient", "radialGradient", "symbol"):
            return
        el_props = props_of(el, rules)
        props = {**inherited, **{k: v for k, v in el_props.items() if k != "opacity"}}
        opacity = inherited.get("_opacity", 1.0) * _parse_opacity(el_props.get("opacity"))
        props["_opacity"] = opacity
        tr = transforms + ([el.get("transform")] if el.get("transform") else [])
        clip = el.get("clip-path") or clip
        if props.get("display") == "none":
            return
        if tag(el) in SHAPES:
            fill = props.get("fill", "#000000")
            if fill == "none":
                counts["skipped"] += 1
                return
            alpha = opacity * _parse_opacity(props.get("fill-opacity"))
            color = rgb(fill, grads) or (0, 0, 0)
            if alpha < 0.45:
                counts["skipped"] += 1
                return
            kind = "cut" if light(color) >= light_limit else "ink"
            counts[kind] += 1
            layers.append((kind, el, tr, clip))
        for child in el:
            walk(child, props, tr, clip)

    for child in root:
        walk(child, {}, [], None)

    out = ET.Element(f"{{{NS}}}svg", {"viewBox": vb})
    defs = ET.SubElement(out, f"{{{NS}}}defs")
    for d in root.iter(f"{{{NS}}}clipPath"):
        defs.append(d)
    mask = ET.SubElement(defs, f"{{{NS}}}mask", {"id": "mono", "maskUnits": "userSpaceOnUse",
                                                 "x": str(x0), "y": str(y0), "width": str(w), "height": str(h)})
    ET.SubElement(mask, f"{{{NS}}}rect", {"x": str(x0), "y": str(y0), "width": str(w), "height": str(h), "fill": "#000000"})
    for kind, el, tr, clip in layers:
        shape = ET.Element(el.tag, {k: v for k, v in el.attrib.items()
                                    if k not in ("class", "style", "fill", "stroke", "opacity", "fill-opacity", "transform", "clip-path")})
        if kind == "ink":
            shape.set("style", f"fill:#FFFFFF;stroke:#000000;stroke-width:{stroke:.3f};paint-order:stroke;stroke-linejoin:round")
        else:
            shape.set("style", "fill:#000000")
        holder = mask
        if tr or clip:
            attrs = {}
            if tr:
                attrs["transform"] = " ".join(tr)
            if clip:
                attrs["clip-path"] = clip
            holder = ET.SubElement(mask, f"{{{NS}}}g", attrs)
        holder.append(shape)
    ET.SubElement(out, f"{{{NS}}}rect", {"x": str(x0), "y": str(y0), "width": str(w), "height": str(h),
                                         "fill": "#000000", "mask": "url(#mono)"})
    dst.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(out).write(dst, xml_declaration=True, encoding="utf-8")
    return counts


PICTURES = {".png", ".ico", ".jpg", ".jpeg", ".webp", ".bmp"}


def trace(src: Path, dst: Path, colors: int = 12) -> Path:
    """A picture vectorized into stacked flat color areas (an SVG at dst)."""
    try:
        import vtracer
    except ImportError:
        sys.exit("vtracer is needed to read a PNG or ICO logo and is not installed. Install it with:\n"
                 "    python -m pip install --user vtracer\n"
                 "(MIT/Apache-2.0, about 1 MB, prebuilt for Windows). An SVG logo needs nothing more.")
    from PIL import Image
    im = Image.open(src)
    if src.suffix.lower() == ".ico":       # the largest image of the icon
        sizes = sorted(im.info.get("sizes", [im.size]), key=lambda wh: wh[0] * wh[1])
        im.size = sizes[-1]
        im.load()
    im = im.convert("RGBA")
    if max(im.size) < 512:
        k = 512 / max(im.size)
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    config = vtracer.Config(clustering="color-cluster", hierarchical="stacked", mode="spline",
                            filter_speckle=8, color_precision=6, layer_difference=24, max_colors=colors)
    svg = vtracer.convert_pixels(im.tobytes(), im.width, im.height, config)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(svg, encoding="utf-8")
    return dst


def one(src: Path, dst: Path, gap: float, lim: float, colors: int) -> dict:
    if src.suffix.lower() in PICTURES:
        src = trace(src, dst.parent / "traced" / (src.stem + ".svg"), colors)
    return convert(src, dst, gap, lim)


def check(paths) -> None:
    """Legibility verdict of each pictogram (legibility.py; the SVGs render in one batch)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from legibility import check_svgs
    for report in check_svgs([str(p) for p in paths]):
        print(report)


def main():
    args = sys.argv[1:]
    if args and args[0] == "--check-only" and len(args) > 1:
        check([Path(a) for a in args[1:]])
        return
    want_check = "--check" in args
    args = [a for a in args if a != "--check"]
    opts = {}
    for key, default in (("--gap", 3.0), ("--light", 0.80), ("--colors", 12)):
        opts[key] = type(default)(args[args.index(key) + 1]) if key in args else default
    args = [a for k, a in enumerate(args) if a not in opts and (k == 0 or args[k - 1] not in opts)]
    gap, lim, colors = opts["--gap"], opts["--light"], opts["--colors"]
    if args and args[0] == "--batch" and len(args) == 3:
        best = {}                          # one source per logo: its SVG when there is one
        for src in sorted(Path(args[1]).iterdir()):
            if src.suffix.lower() in PICTURES | {".svg"}:
                if src.stem not in best or src.suffix.lower() == ".svg":
                    best[src.stem] = src
        done = []
        for stem, src in sorted(best.items()):
            dst = Path(args[2]) / (stem + ".svg")
            print(src.name, one(src, dst, gap, lim, colors))
            done.append(dst)
        if want_check and done:
            check(done)
    elif len(args) == 2:
        dst = Path(args[1])
        print(one(Path(args[0]), dst, gap, lim, colors))
        if want_check:
            check([dst])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
