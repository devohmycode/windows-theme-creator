"""Atelier icon styles. Project SVGs supply the mark for each independently drawn frame."""

from __future__ import annotations

import random
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from functools import lru_cache, partial
from math import sin
from pathlib import Path

import engine
import styles_material_lab as lab
import vector_art

STYLES = {
    "vesper": "Vesper - a bright emblem above a forest at dusk",
    "cassette": "Cassette - an audio cassette with a striped label and twin reels",
    "mosaic": "Mosaic - colored glass tesserae with a gilded inlay",
}

# The palette follows the icon color. The ink footprint follows its aspect ratio.
WIDTHS = {
    "vesper": (54, 49, 65, 57, 51, 50),
    "cassette": (42, 35, 53, 47, 37, 35),
    "mosaic": (55, 54, 64, 59, 53, 53),
}


def path(d, f, attr=""):
    return f'<path d="{d}" fill="{f}" {attr}/>'


def box(x, y, w, h, f, r=0, attr=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{f}" {attr}/>'


def dot(x, y, r, f, attr=""):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{f}" {attr}/>'


def line(d, f, w, attr=""):
    return path(
        d, "none", f'stroke="{f}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round" ' + attr
    )


def group(content, transform="", attr=""):
    return f'<g transform="{transform}" {attr}>{content}</g>'


def star(x, y, r, color):
    return group(
        path("M0 -1 Q.06 -.09 .82 0 Q.06 .09 0 1 Q-.06 .09 -.82 0 Q-.06 -.09 0 -1Z", color),
        f"translate({x} {y}) scale({r})",
    )


def grad(key, colors, x1=50, y1=0, x2=50, y2=100, radial=False):
    palette = colors.split()
    assert len(palette) > 1
    stops = "".join(
        f'<stop offset="{k / (len(palette) - 1):.5f}" stop-color="#{c}"/>' for k, c in enumerate(palette)
    )
    if radial:
        return f'<radialGradient id="{key}" gradientUnits="userSpaceOnUse" cx="{x1}" cy="{y1}" r="{x2}">{stops}</radialGradient>'
    return f'<linearGradient id="{key}" gradientUnits="userSpaceOnUse" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">{stops}</linearGradient>'


@lru_cache(maxsize=256)
def parse_art(source, stamp, size, logo, fragment):
    """Use vector markup only. Preserve stroke emblems, including their cutouts."""
    text = source.read_text(encoding="utf-8-sig")
    if not vector_art.vector_only(text):
        raise ValueError(f"Expected a self-contained SVG for Atelier: {source}")
    tree = ET.fromstring(text)
    if tree.tag.split("}")[-1] != "svg":
        raise ValueError(f"Expected an SVG document: {source}")
    vb = tuple(float(v) for v in tree.get("viewBox", "").replace(",", " ").split())
    if len(vb) != 4 or min(vb[2:]) <= 0:
        raise ValueError(f"Invalid SVG viewBox: {source}")
    if logo:
        shape = fragment(tree).split(">", 1)[1].rsplit("</", 1)[0]
        if not shape.strip():
            raise ValueError(f"Empty logo: {source}")
        return vb, shape, ""
    groups = {el.get("id"): el for el in tree.iter() if el.get("id") in ("shape", "details")}
    if "shape" not in groups:
        raise ValueError(f"Missing emblem shape: {source}")
    return vb, fragment(groups["shape"]), fragment(groups["details"]) if "details" in groups else ""


@dataclass(frozen=True)
class Artwork:
    name: str
    color: str
    palette: int
    emblem: str
    vb: tuple
    shape: str
    details: str

    @classmethod
    def load(cls, ns, root, imports, style, name, entry):
        source, logo = lab.artwork(root, imports, style, name, entry)
        stat = source.stat()
        art = parse_art(source, stat.st_mtime_ns, stat.st_size, logo, ns["_fragment"])
        return cls(
            name, entry["color"].upper(), lab.palette(name, entry), "" if logo else entry["emblem"], *art
        )


class Drawing:
    def __init__(self, n, art):
        self.art = art
        self.n = n
        self.i = art.palette
        self.tiny = n <= 24
        self.small = n <= 40
        self.fine = n >= 80
        self.vb = art.vb
        shape, details = art.shape, art.details
        # Simplify the controls and open the note stems on the original project masters.
        if self.small and art.emblem == "gamepad" and self.vb == (-62.26, -31.41, 124.52, 69.54):
            details = path("M-42 -24 H-30 V-14 H-20 V-2 H-30 V8 H-42 V-2 H-52 V-14 H-42Z", "black") + dot(
                36, -8, 10, "black"
            )
        if self.small and art.emblem == "note" and self.vb == (-0.873, 0, 91.747, 72):
            shape = shape.replace("83.873", "81.873").replace("30.873", "32.873").replace("33.873", "35.873")
        self.defs = f'<g id="shape">{shape}</g><g id="details">{details}</g>'

    def width(self, style):
        if (self.art.name, self.art.color) in lab.ACCENTS:
            return WIDTHS[style][self.i]
        w, h = self.vb[2:]
        if style == "cassette":
            return min(53, 35 * max(1, w / h))
        return min(65, 51 * max(1, w / h)) if style == "vesper" else min(66, 54 * max(1, w / h))

    def mark(self, width, fill, cx=50, cy=50):
        x, y, w, h = self.vb
        z = width / max(w, h)
        t = f"translate({cx:.3f} {cy:.3f}) scale({z:.7f}) translate({-x - w / 2:.4f} {-y - h / 2:.4f})"
        self.defs += f'<mask id="mark" maskUnits="userSpaceOnUse" x="-10" y="-10" width="120" height="120"><g transform="{t}"><use href="#shape" fill="white" color="white"/><use href="#details" fill="black" color="black"/></g></mask>'
        return f'<g mask="url(#mark)">{box(0, 0, 100, 100, fill)}</g>'

    def clip(self, content, outline, key="tile"):
        self.defs += f'<clipPath id="{key}">{outline}</clipPath>'
        return f'<g clip-path="url(#{key})">{content}</g>'

    def svg(self, content, full=False):
        n = self.n
        margin = 0 if full else engine.tile_margin(n)
        ratio = (n - 2 * margin) / 100
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{n}" height="{n}" viewBox="0 0 {n} {n}">'
            f'<defs>{self.defs}</defs><g transform="translate({margin} {margin}) scale({ratio})">{content}</g></svg>'
        )

    def vesper(self):
        i = self.i
        sky = [
            "120d2b 381443 963252 fb7854 ffcd85",
            "0a102d 1e2862 7649a0 f182a8 ffca9b",
            "14113c 4134a6 9473ec ef9bd9 ffe6b5",
            "01163b 093ca0 048ad6 46d5fa ffc6a2",
            "04172a 063954 008587 5ee5ad eee891",
            "0c1d36 223b66 5075ae e5a786 ffd796",
        ][i]
        far = [
            "bc4650 682441 2b1735 130d25",
            "ab548a 52306e 2d2051 10112e",
            "9261cd 5b3fa4 302665 160f3d",
            "207eb9 0c509c 102e63 051731",
            "18887b 075864 04344a 011427",
            "987691 414875 1b3457 0d182e",
        ][i].split()
        self.defs += grad("s", sky, 50, 11, 50, 90 if self.small else 84) + grad(
            "light", "fffbef ffffff fff4ca", 45, 16, 63, 64
        )
        body = box(0, 0, 100, 100, "url(#s)")
        rng = random.Random(3106)
        if not self.small:
            for j in range(73 if self.fine else 12):
                x, y = rng.uniform(3, 97), rng.uniform(1, 63)
                body += dot(
                    x,
                    y,
                    rng.uniform(0.16, 0.48) if self.fine else 0.8,
                    "#fffada",
                    f'opacity="{rng.uniform(0.32, 0.85)}"',
                )
            for x, y, r in [(17, 24, 2.4), (84, 38, 1.8), (71, 9, 1.2), (9, 53, 1.6), (77, 20, 0.96)]:
                body += star(x, y, r, "#fffbea")
            body += line("M77 21L96 4", "#ffdfd2", 0.32, 'opacity=".68"') + dot(77, 21, 0.58, "#fffaf7")
        for k in range(4):
            y = 72 + 6 * k
            ridge = f"M-2 105 L-2 {y - 10}"
            for u in range(0, 103, 2):
                ridge += f"L{u} {y - abs(u - 50) * 0.24 + 2.6 * sin(0.09 * u + k * 2.7) + sin(0.23 * u + k) + rng.uniform(-1.3, 1.3):.2f}"
            body += path(ridge + "V108Z", "#" + far[k])
            if k > 0 and not self.tiny:
                count = 34 if self.fine else 14
                for t in range(count):
                    x = rng.random() * 100
                    base = y - abs(x - 50) * 0.24 + 2.6 * sin(0.09 * x + k * 2.7) + sin(0.23 * x + k) + 3
                    h = 3 + (0.5 + rng.random()) * (k * 0.55 + abs(x - 50) * 0.11)
                    if 25 < x < 75 and k == 1:
                        continue
                    body += self.pine(x, base, h, "#" + far[k])
        if not self.tiny:
            for x, base, h in [
                (4, 89, 44),
                (12, 90, 35),
                (18, 97, 33),
                (21, 94, 23),
                (26, 94, 20),
                (70, 99, 19),
                (78, 98, 25),
                (83, 96, 39),
                (92, 96, 51),
                (98, 92, 42),
            ]:
                body += self.pine(x, base, h, "#" + far[-1])
        w = self.width("vesper") + (10 if self.tiny else 3 if self.small else 0)
        body += self.mark(w, "url(#light)", 50, 39 if not self.tiny else 40)
        body += box(
            0.45, 0.45, 99.1, 99.1, "none", 22, 'stroke="#adc9fe" stroke-opacity=".38" stroke-width=".93"'
        )
        return self.clip(body, box(0, 0, 100, 100, "white", 22))

    def pine(self, x, y, h, c):
        cut = ["M0 -100"]
        for k in range(2, 10):
            cut.append(f"L{-k * 2} {-100 + k * 11} L{-k * 1.04} {-104 + k * 11}")
        a = path(" ".join(cut) + "L-2 -8L-1 0H0Z", c)
        return group(
            a + group(a, "scale(-1 1)") + box(-1, -93, 2, 94, c), f"translate({x} {y}) scale({h * 0.01})"
        )

    def cassette(self):
        i = self.i
        black = "#1b1b1c"
        ink = "#14151b"
        cream = "#fff2cf"
        self.defs += grad("shell", "797777 313134 202022 242428 101013", 0, 4, 0, 96)
        self.defs += grad("panel", "1e1d1b 3e3d3f 161517", 0, 72, 0, 93)
        self.defs += grad("label", "fff6e2 fff0cd e9d4b8", 50, 10, 50, 75)

        def panel(outline, fill):
            return path(outline, fill, 'stroke="#080810" stroke-width=".95"')

        y0 = 5
        a = box(0.6, y0, 98.8, 90, "url(#shell)", 9, 'stroke="#0b0b0e" stroke-width="1.2"')
        a += box(1.7, y0 + 1, 96.6, 87, "none", 8, 'stroke="#b7ad9a" stroke-opacity=".56" stroke-width=".72"')
        if self.fine:
            a += "".join(line(f"M6 {t} H94", "#111113", 0.58, 'opacity=".67"') for t in range(8, 93, 2))
        a += box(6, 10, 88, 64, "url(#label)", 5, 'stroke="#19181a" stroke-width="1.1"')
        colors = [
            "a92028 ef4331 ff902d fbc541",
            "32264d 75466b c0707c fbab6c",
            "39266f 773cb7 e84592 ff7852",
            "142567 075baf 009fc4 00b8a5",
            "06453e 12896b 9dc844 fbc841",
            "0e3050 436384 829abb e67836",
        ][i].split()
        bands = ""
        for j, c in enumerate(colors):
            bands += box(5.5, 50 + j * 6, 89, 6.1, "#" + c)
        for mirrored in range(2):
            ribs = ""
            for j, c in enumerate(colors):
                x = 6 + j * 4
                ribs += path(
                    f"M{x} 10h4v11Q{x + 4} {38 - j * 4} 6 {38 - j * 4}v-4Q{x} {34 - j * 4} {x} 20Z", "#" + c
                )
            bands += group(ribs, "translate(100 0) scale(-1 1)" if mirrored else "")
        a += self.clip(bands, box(6, 10, 88, 64, "white", 5))
        a += self.mark(self.width("cassette") + (10 if self.tiny else 4 if self.small else 0), ink, 50, 30)
        a += box(19, 50.5, 62, 23, black, 11.3, 'stroke="#fff9de" stroke-width="1.45"')
        if not self.tiny:
            a += box(40, 58, 20, 8, "#d1ac7d", 1)
            a += path("M40 58H45Q47 62 45 66H40ZM60 58H57Q55 62 57 66H60Z", "#372a27")
            if self.fine:
                a += "".join(
                    line(f"M{t} 67.7v{2 if t % 6 == 0 else 0.86}", cream, 0.38) for t in range(41, 61, 2)
                )
        for x in [30.5, 69.5]:
            a += dot(x, 62, 8.35, cream) + dot(x, 62, 6.4, black)
            if not self.tiny:
                for q in range(6):
                    a += group(box(x - 1.25, 54.8, 2.5, 3.8, cream, 0.5), f"rotate({q * 60 + 17} {x} 62)")
        a += panel("M14 94L18 79Q18.6 77 21 77H79Q81.4 77 82 79L86 94Z", "url(#panel)")
        if not self.tiny:
            for x in [28, 39, 61, 72]:
                a += dot(
                    x,
                    87 if x in (28, 72) else 84,
                    3.1 if x in (28, 72) else 2.4,
                    "#0c0b10",
                    'stroke="#7a736c" stroke-width=".6"',
                )
            for x in (6.6, 93.4):
                for y in (10, 89):
                    a += (
                        dot(x, y, 2.35, "#0e0b0b")
                        + dot(x, y, 1.67, "#b3aca1")
                        + line(f"M{x - 1} {y - 0.9}l2 1.8", black, 0.8)
                    )
        return a


class Batch:
    """Pack all icons of a style together and share their frames across finish stacks."""

    def __init__(self, style, artwork, shader=None):
        self.style = style
        self.artwork = artwork
        self.shader = shader
        self.buffers = {}

    def drawing(self, name, n):
        drawing = Drawing(n, self.artwork[name])
        if self.style == "mosaic":
            width = drawing.width("mosaic") + (10 if n <= 24 else 4 if n <= 40 else 0)
            width *= (n - 2 * engine.tile_margin(n)) / n
            drawing.n = n * self.shader.supersample(n)
            return drawing.n, drawing.svg(drawing.mark(width, "white"), full=True)
        return n, drawing.svg(getattr(drawing, self.style)())

    def frames(self, name, sizes):
        # A sheet of 512 px previews for a large series should not hold all
        # supersampled masks or all intermediate shader buffers at once.
        missing = [n for n in sizes if (name, n) not in self.buffers]
        if missing:
            count = max(
                1,
                8_000_000
                // sum(n * n * (self.shader.supersample(n) ** 2 if self.shader else 1) for n in missing),
            )
            names = [name] + [k for k in self.artwork if k != name and (k, missing[0]) not in self.buffers][
                : count - 1
            ]
            jobs = [
                ((k, n), *self.drawing(k, n)) for k in names for n in missing if (k, n) not in self.buffers
            ]
            frames = engine.render(jobs, supersample=1 if self.shader else None)
            for (k, n), im in frames.items():
                if self.shader:
                    im = self.shader.render_mosaic(n, self.artwork[k].palette, im)
                self.buffers[k, n] = im
        return {n: self.buffers[name, n] for n in sizes}


@dataclass(frozen=True)
class Render(lab.Renders):
    batch: Batch
    name: str

    def frames(self, sizes):
        return self.batch.frames(self.name, sizes)

    def svg(self, size):
        if self.batch.shader:
            return super().svg(size)
        return self.batch.drawing(self.name, size)[1]


def prepare(ns, root, jobs, imports):
    groups = {}
    for style, name, entry in jobs:
        if style in STYLES:
            groups.setdefault(style, {})[name] = Artwork.load(ns, root, imports, style, name, entry)
    if not groups:
        return {}
    code = Path(__file__).read_bytes().replace(b"\r\n", b"\n")
    result = {}
    for style, art in groups.items():
        shader = ns["finishes"].optics(root).atelier_materials if style == "mosaic" else None
        version = lab.digest(
            code,
            style.encode(),
            engine.renderer().encode(),
            Path(shader.__file__).read_bytes().replace(b"\r\n", b"\n") if shader else b"",
        )
        batch = Batch(style, art, shader)
        for name, source in art.items():
            ident = lab.digest(version.encode(), repr(source).encode())
            result[style, name] = Render(Path(ident), batch, name)
    return result


def draw(ns, style, n, color, d, ident, shape):
    """Support direct SVG inspection as well as the normal batched build path."""
    root = ns["paths"].root()
    series = ns["load_series"](root)
    name = d.get("icon", "")
    entry = series["icons"].get(name)
    if not entry and (style == "mosaic" or "emblem" not in d):
        # Like Material Lab, the standalone XML inspector may have no project entry.
        return ns["style_flat"](n, color, d, ident, shape)
    entry = dict(entry or {}, color=color)
    if "emblem" in d:
        entry["emblem"] = d["emblem"]
    imports = series.get("imports", {})
    if style == "mosaic":
        item = prepare(ns, root, [(style, name, entry)], imports)[style, name]
        return "", item.image_tag(n)
    drawing = Drawing(n, Artwork.load(ns, root, imports, style, name, entry))
    body = getattr(drawing, style)()
    margin = engine.tile_margin(n)
    return drawing.defs, group(body, f"translate({margin} {margin}) scale({(n - 2 * margin) / 100})")


def make(ns):
    return {s: (desc, partial(draw, ns, s)) for s, desc in STYLES.items()}
