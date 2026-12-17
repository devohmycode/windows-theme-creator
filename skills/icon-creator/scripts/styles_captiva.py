"""captiva: icons on the very tile of the Captiva icon theme (GPL-3.0, github.com/captiva-project/
captiva-icon-theme). theme_tile.py recovers that tile from the theme's own pictures, at each of its
sizes (shape, light edge, top-to-bottom shading, shadow): _source/third-party/captiva-tile/<size>.png.
Each icon gets it recolored and embedded as a picture, the emblem drawn on top.

Applications (tiles) take the category color and a white emblem. Folders, files and drives sit as
a small colored shape on the theme's light grey tile, as its file manager icon does; at 24 px and
below they become a colored tile too. Where series.json maps an icon to one of the theme's
pictures (imports.captiva), theme_import.py converts that picture instead of drawing. Without the
tile pictures, a drawn approximation of the tile stands in (vector_tile).

folder_icons registers the style with STYLES.update(make(globals())).
"""
import base64
import io
import math
from pathlib import Path

from PIL import Image

from engine import tile_margin, tile_shadow

import paths

GREY = "#B8B8B8"            # the theme's file manager tile
_pictures = {}


def tile_picture(n: int, color: str, depth: float = 1.0, fill: bool = False):
    """(data URI, tile box) of the theme's tile in `color` at n px, or None without templates.
    Sizes the theme lacks (20, 40) come from the next larger template, reduced.
    From 32 px the largest template is cropped to the tile and its shadow and fitted so that the
    tile spans 95 % of the cell, as every style's (engine.tile_margin): the theme's own tile
    leaves about 6 % on the sides and 10 % below, and looks smaller than the application icons
    beside it on the desktop. fill is kept for the callers; every captiva tile is fitted."""
    root = paths.root()
    key = (root, n, color, depth, fill)
    if key not in _pictures:
        tile_dir = root / "_source" / "third-party" / "captiva-tile"
        sizes = sorted(int(p.stem) for p in tile_dir.glob("*.png") if p.stem.isdigit()) if tile_dir.is_dir() else []
        fill = n >= 32
        src = max(sizes, default=None) if fill else next((s for s in sizes if s >= n), None)
        if src is None:
            _pictures[key] = None
        else:
            from theme_tile import tinted
            im = tinted(Image.open(tile_dir / f"{src}.png"), color, depth)
            if fill:
                im = filled(im, n)
            elif src != n:
                im = im.resize((n, n), Image.LANCZOS)
            box = im.getchannel("A").point(lambda v: 255 if v > 200 else 0).getbbox()
            buf = io.BytesIO()
            im.save(buf, "PNG")
            _pictures[key] = ("data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(), box)
    return _pictures[key]


def filled(im, n: int):
    """The picture (a tile and its shadow, or a whole icon of the theme) cropped and reduced so that
    its tile spans 95 % of an n px cell: engine.tile_margin on the left, right and top, the shadow
    fading out at the bottom."""
    m = tile_margin(n)
    x0, y0, x1, y1 = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    tx0, ty0, tx1, _ = im.getchannel("A").point(lambda v: 255 if v > 200 else 0).getbbox()
    s = (n - 2 * m) / (tx1 - tx0)
    im = im.crop((x0, y0, x1, y1))
    w, h = max(1, round(im.width * s)), max(1, round(im.height * s))
    out = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    out.paste(im.resize((w, h), Image.LANCZOS), (m - round((tx0 - x0) * s), m - round((ty0 - y0) * s)))
    return out


LOGO_TILE = "#E6E6E6"       # a light tile for monochrome brand logos
_art = {}


def art_spec(style: str) -> dict:
    """imports.<style> of series.json (art: Name -> ref, art_sources: where each kind lies)."""
    root = paths.root()
    key = (root, "spec", style)
    if key not in _art:
        import json
        imports = json.loads((root / "_source" / "series.json").read_text(encoding="utf-8")).get("imports", {})
        spec = imports.get(style, {})
        # "like": another style whose art, art_sources and bare this one takes, its own keys first
        _art[key] = {**imports.get(spec["like"], {}), **spec} if "like" in spec else spec
    return _art[key]


def art_path(style: str, name: str):
    """(kind, path) of the icon's illustration in that style, or None."""
    ref = art_spec(style).get("art", {}).get(name)
    return art_file(style, ref) if ref else None


def art_file(style: str, ref: str):
    kind, item = ref.split(":", 1)
    src = art_spec(style)["art_sources"][kind]
    slug = item.lower().replace(" ", "_")
    path = paths.root() / src["dir"] / src["file"].format(slug=slug, name=item)
    return (kind, path) if path.exists() else None


def windows_accent(fallback: str) -> str:
    """The Windows accent color (HKCU DWM AccentColor, stored as 0xAABBGGRR), or fallback."""
    if "accent" not in _art:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\DWM") as k:
                v = winreg.QueryValueEx(k, "AccentColor")[0]
            _art["accent"] = "#{:02X}{:02X}{:02X}".format(v & 255, (v >> 8) & 255, (v >> 16) & 255)
        except (ImportError, OSError):
            _art["accent"] = None
    return _art["accent"] or fallback


RENDER_FILL = 2 / 2.3        # the emblem's share of a render's width (blender_emblems.FRAME)


def render_of(name: str, color: str, view: str = ""):
    """The Blender render of the icon's emblem in its color (emblem_3d.py), or None."""
    root = paths.root()
    key = (root, "icons")
    if key not in _art:
        import json
        _art[key] = json.loads((root / "_source" / "series.json").read_text(encoding="utf-8"))["icons"]
    entry = _art[key].get(name)
    if not entry:
        return None
    path = root / "_source" / "blender" / view / f"{entry['emblem']}-{color.lstrip('#').upper()}.png"
    return path if path.exists() else None


def art_uri(path: Path) -> str:
    key = ("uri", path)
    if key not in _art:
        mime = "image/svg+xml" if path.suffix == ".svg" else "image/png"
        _art[key] = f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()
    return _art[key]


def make(ns: dict) -> dict:
    carrier, paint_mono, tone, num = ns["carrier"], ns["paint_mono"], ns["tone"], ns["num"]
    oklch = ns["oklch"]
    pixel_box, filtered = ns["pixel_box"], ns["filtered"]

    def place(d, n, cx, cy, size=None):
        """The emblem centered on (cx, cy); a vector drawing or an override is scaled so that its
        longer side is `size`. A pixel pattern only moves, by whole pixels, to stay sharp."""
        x0, y0, x1, y1 = pixel_box(d)
        if size is None or d["pixel"]:
            dx, dy = cx - (x0 + x1) / 2, cy - (y0 + y1) / 2
            if not d["transform"]:
                dx, dy = math.ceil(dx - 0.5), math.ceil(dy - 0.5)
                return {**d, "transform": f"translate({dx} {dy})", "scale": 1, "tx": dx, "ty": dy}
            tx, ty = d["tx"] + dx, d["ty"] + dy
            return {**d, "tx": tx, "ty": ty, "transform": f"translate({num(tx)} {num(ty)}) scale({num(d['scale'])})"}
        s = (d["scale"] if d["transform"] else 1.0) * size / max(x1 - x0, y1 - y0)
        bx0, by0, bx1, by1 = d["box"]
        tx, ty = cx - (bx0 + bx1) / 2 * s, cy - (by0 + by1) / 2 * s
        return {**d, "scale": s, "tx": tx, "ty": ty, "transform": f"translate({num(tx)} {num(ty)}) scale({num(s)})"}

    def vector_tile(n, i, face):
        """A drawn approximation of the tile (without the templates): (defs, body, face center y, side)."""
        side = n - 2 * tile_margin(n)
        x0, y0 = (n - side) / 2, tile_margin(n)
        r, h = side * 0.36, side * 0.085
        lip, seam = tone(face, dL=-0.07), tone(face, dL=-0.18)

        def rect(dy, fill, extra=""):
            return (f'<rect x="{num(x0)}" y="{num(y0 + dy)}" width="{num(side)}" height="{num(side)}" rx="{num(r)}" '
                    f'fill="{fill}"{extra}/>')

        defs = f'<clipPath id="cpt{i}"><rect x="{num(x0)}" y="{num(y0)}" width="{num(side)}" height="{num(side)}" rx="{num(r)}"/></clipPath>'
        body = rect(0, lip) + f'<g clip-path="url(#cpt{i})">{rect(-(h - max(0.6, side / 110)), seam)}{rect(-h, face)}</g>'
        if n >= 32:
            fs, body = filtered(f"cps{i}", body, f'<feDropShadow dx="0" dy="{num(tile_shadow(n)[0])}" stdDeviation="{num(tile_shadow(n)[1])}" '
                                                 f'flood-color="#000000" flood-opacity="0.42"/>', "125%")
            defs += fs
        return defs, body, y0 + (side - h) / 2, side

    def tile(n, i, face, depth=1.0, fill=False):
        pic = tile_picture(n, face, depth, fill)
        if pic is None:
            return vector_tile(n, i, face)
        uri, (x0, y0, x1, y1) = pic
        body = (f'<image href="{uri}" x="0" y="0" width="{n}" height="{n}" image-rendering="pixelated" '
                f'style="image-rendering:pixelated"/>')
        return "", body, (y0 + y1) / 2, x1 - x0

    def drop(fid, content, n, dy, sd, opacity):
        return filtered(fid, content, f'<feDropShadow dx="0" dy="{num(dy)}" stdDeviation="{num(sd)}" '
                                      f'flood-color="#000000" flood-opacity="{opacity}"/>', "140%")

    def modeled(d, n, i, shadow=0.02, opacity=0.38):
        """A white emblem modeled as the theme's: pure white down to its middle, then a light grey
        at the bottom (11 % darker, measured), and a soft shadow below it (at 256 px: 5 px down,
        5 px of blur, 38 %; the theme's own is shorter, a wider one lifts our flatter objects)."""
        x0, y0, x1, y1 = pixel_box(d)
        grad = (f'<linearGradient id="cpg{i}" x1="0" y1="{num(y0)}" x2="0" y2="{num(y1)}" gradientUnits="userSpaceOnUse">'
                f'<stop offset="0.45" stop-color="#FFFFFF"/><stop offset="1" stop-color="#E2E2E2"/></linearGradient>')
        de, be = paint_mono(d, n, i, f"url(#cpg{i})")
        fs, be = drop(f"cpgs{i}", be, n, max(0.6, n * shadow), max(0.5, n * shadow), opacity)
        return grad + de + fs, be

    def pictures(n, i, cy, side, layers):
        """Illustrations on the tile: (uri, size as a share of the tile side, offset x and y as
        shares of it), under the theme's short soft shadow."""
        parts = []
        for uri, share, dx, dy in layers:
            s = side * share
            x, y = n / 2 + dx * side - s / 2, cy + dy * side - s / 2
            parts.append(f'<image href="{uri}" x="{num(x)}" y="{num(y)}" width="{num(s)}" height="{num(s)}"/>')
        return drop(f"cpas{i}", "".join(parts), n, max(0.6, n * 0.02), max(0.5, n * 0.02), 0.38)

    def style_captiva3d(n, c, d, i, shape="folder"):
        """The emblem rendered in 3D by Blender (white plastic, glossy inlays of the color); the
        flat white emblem where there is no render (emblems drawn with strokes)."""
        path = render_of(d.get("icon", ""), c)
        if path is None:
            return style_captiva(n, c, d, i, shape)
        art = art_uri(path)
        if shape == "tile" or n <= 24:
            defs, body, cy, side = tile(n, i, tone(c, L=0.66, chroma=0.8))
            s3 = side * 0.66 / RENDER_FILL
            img = f'<image href="{art}" x="{num(n / 2 - s3 / 2)}" y="{num(cy - s3 / 2)}" width="{num(s3)}" height="{num(s3)}"/>'
            fs, img = drop(f"cp3s{i}", img, n, max(0.6, n * 0.02), max(0.5, n * 0.02), 0.38)
            return defs + fs, body + img
        defs, body, cy, side = tile(n, i, GREY)
        df, bf, d = carrier(shape, n, i, d, back=tone(c, L=0.50, chroma=0.9),
                            front=(tone(c, L=0.70, chroma=0.9), tone(c, L=0.58, chroma=0.9)),
                            highlight=tone(c, L=0.84, chroma=0.5), light=("#FFFFFF", None))
        x0, y0, x1, y1 = pixel_box(d)
        s3 = max(x1 - x0, y1 - y0) / RENDER_FILL
        img = (f'<image href="{art}" x="{num((x0 + x1) / 2 - s3 / 2)}" y="{num((y0 + y1) / 2 - s3 / 2)}" '
               f'width="{num(s3)}" height="{num(s3)}"/>')
        fi, inner = drop(f"cpis{i}", bf + img, n, n * 0.016, n * 0.016, 0.38)
        k = 0.68 * side / (n * 0.89)
        inner = f'<g transform="translate({num(n / 2 - k * n / 2)} {num(cy - k * n * 0.49)}) scale({num(k)})">{inner}</g>'
        return defs + df + fi, body + inner

    def mono_logo(style, tile_color, depth, ink, share, shadow, opacity, fill=False):
        """A style drawing everything in one ink on a plain tile, as the theme draws GitHub's logo.
        Brand logos mapped in imports.<style>.art (Simple Icons, single color by design, or other
        logos forced to one color); our own emblems for the other applications; files as a page as
        tall as a logo, its corner folded, the emblem cut out large; folders and drives as a solid
        silhouette in the ink with the emblem cut out (the tile shows through, as the cat in
        GitHub's disc); the shapes listed in imports.<style>.bare of series.json
        (e.g. ["folder"]), drawn as the logo or emblem alone, as an application.
        shadow: offset and blur as shares of the icon size; fill: the tile enlarged to the cell.
        ink: a grey level (0 black, 1 white), or None for the icon's own color, darkened where it
        would be too pale to hold on a light tile."""

        def ink_of(c):
            if ink is None:
                return tone(c, L=min(oklch(c)[0], 0.58))
            return "#{0:02X}{0:02X}{0:02X}".format(round(ink * 255))

        def lift(fid, content, n, ink_hex):
            r, g, b = (int(ink_hex[k:k + 2], 16) / 255 for k in (1, 3, 5))
            return filtered(fid, content,
                            f'<feColorMatrix type="matrix" values="0 0 0 0 {num(r)}  0 0 0 0 {num(g)}  0 0 0 0 {num(b)}  0 0 0 1 0" result="m"/>'
                            f'<feDropShadow in="m" dx="0" dy="{num(max(0.5, n * shadow))}" stdDeviation="{num(max(0.4, n * shadow))}" '
                            f'flood-color="#000000" flood-opacity="{opacity}"/>', "140%")

        def page(n, i, d, defs, body, cy, side, ink_hex):
            """A file: a page as tall as a logo, its corner folded down in front of it (parted by a
            cut), the emblem cut out of it, large, below the fold."""
            h = side * share
            w = h * 0.80
            x0, y0 = n / 2 - w / 2, cy - h / 2
            x1, y1 = x0 + w, y0 + h
            f, r, gap = w * 0.34, w * 0.11, max(0.9, h * 0.055)
            outline = (f"M{num(x0 + r)},{num(y0)} H{num(x1 - f)} L{num(x1)},{num(y0 + f)} V{num(y1 - r)} "
                       f"Q{num(x1)},{num(y1)} {num(x1 - r)},{num(y1)} H{num(x0 + r)} Q{num(x0)},{num(y1)} {num(x0)},{num(y1 - r)} "
                       f"V{num(y0 + r)} Q{num(x0)},{num(y0)} {num(x0 + r)},{num(y0)} Z")
            flap = f"M{num(x1 - f)},{num(y0)} V{num(y0 + f)} H{num(x1)} Z"
            emblem = place(d, n, n / 2, (y0 + f * 0.7 + y1) / 2, w * 0.58)
            dm, bm = paint_mono(emblem, n, f"{i}k", "#000000")
            mask = (f'<mask id="cpmf{i}" maskUnits="userSpaceOnUse" x="0" y="0" width="{n}" height="{n}">'
                    f'<path d="{outline}" fill="#FFFFFF"/>'
                    f'<path d="{flap}" fill="#000000" stroke="#000000" stroke-width="{num(2 * gap)}" stroke-linejoin="round"/>'
                    f'<path d="{flap}" fill="#FFFFFF"/>{bm}</mask>')
            fs, shape_body = lift(f"cpms{i}", f'<rect width="{n}" height="{n}" fill="{ink_hex}" mask="url(#cpmf{i})"/>', n, ink_hex)
            return defs + dm + mask + fs, body + shape_body

        def draw(n, c, d, i, shape="folder"):
            art = art_path(style, d.get("icon", ""))
            ink_hex = ink_of(c)
            defs, body, cy, side = tile(n, i, tile_color, depth, fill)
            if shape in art_spec(style).get("bare", ()):
                shape = "tile"
            if art is not None and shape == "tile":
                s = side * share
                img = (f'<image href="{art_uri(art[1])}" x="{num(n / 2 - s / 2)}" y="{num(cy - s / 2)}" '
                       f'width="{num(s)}" height="{num(s)}"/>')
                fs, img = lift(f"cpms{i}", img, n, ink_hex)
                return defs + fs, body + img
            if shape == "tile" or n <= 24:
                de, be = paint_mono(place(d, n, n / 2, cy, side * share if n >= 32 else None), n, i, ink_hex)
                fs, be = lift(f"cpms{i}", be, n, ink_hex)
                return defs + de + fs, body + be
            if shape == "file":
                return page(n, i, d, defs, body, cy, side, ink_hex)
            # a solid silhouette of the shape in the ink, the emblem cut out of it
            df, bf, d = carrier(shape, n, i, d, back=ink_hex, front=ink_hex, light=(tile_color, None))
            dm, bm = paint_mono(d, n, f"{i}k", "#000000")
            cut = (f'<mask id="cpmk{i}" maskUnits="userSpaceOnUse" x="0" y="0" width="{n}" height="{n}">'
                   f'<rect width="{n}" height="{n}" fill="#FFFFFF"/>{bm}</mask>')
            shape_body = f'<g mask="url(#cpmk{i})">{bf}</g>'
            fs, shape_body = lift(f"cpms{i}", shape_body, n, ink_hex)
            k = share * side / (n * 0.94)
            inner = f'<g transform="translate({num(n / 2 - k * n / 2)} {num(cy - k * n * 0.5)}) scale({num(k)})">{shape_body}</g>'
            return defs + df + dm + cut + fs, body + inner
        return draw

    # Monochrome logos on a light grey tile,
    # the logo in pure black over 64 % of the tile, a wider soft shadow (folders: see imports.captivaink.bare);
    # the tile fills the cell, as the application icons beside it on the desktop
    style_captivaink = mono_logo("captivaink", LOGO_TILE, 1.0, 0.0, 0.64, 0.02, 0.38, fill=True)
    def style_accent(n, c, d, i, shape="folder"):
        """captiva in the Windows accent color for every icon (read at build time), on the tile
        enlarged to the cell: the series follows the theme once rebuilt. The shapes listed in
        imports.accent.bare are drawn as an application, the emblem alone on the tile."""
        if shape in art_spec("accent").get("bare", ()):
            shape = "tile"
        # accents are often greyish (#143661 here); more chroma keeps the tile from looking faded
        # a long, dark shadow under the emblem, for contrast
        c = tone(windows_accent(c), chroma=1.5)
        if shape in ("file", "drive"):
            return marked_tile(n, c, d, i, shape, (0.032, 0.60))
        return style_captiva(n, c, d, i, shape, fill=True, shadow=(0.032, 0.60))

    def marked_tile(n, c, d, i, shape, shadow):
        """A file or a drive as an application: the emblem on the colored tile, a file with the
        tile's top-right corner cut off and folded down in front of it, a drive with a small light
        at the bottom right (as the coin styles mark them)."""
        face = tone(c, L=0.66, chroma=0.8)
        defs, body, cy, side = tile(n, i, face, fill=True)
        pic = tile_picture(n, face, 1.0, True)
        x0, y0, x1, y1 = pic[1] if pic else (n / 2 - side / 2, cy - side / 2, n / 2 + side / 2, cy + side / 2)
        w = x1 - x0
        share = 0.60 if shape == "file" else 0.66
        ex = n / 2 - (w * 0.03 if shape == "file" else 0)
        ey = cy + (w * 0.03 if shape == "file" else 0)
        de, be = modeled(place(d, n, ex, ey, side * share if n >= 32 else None), n, i, *shadow)
        if shape == "file":
            f = w * 0.30
            if n <= 24:
                f = max(4, round(f))
            fx, fy = x1 - f, y0 + f
            cut = (f'<mask id="cpfm{i}" maskUnits="userSpaceOnUse" x="0" y="0" width="{n}" height="{n}">'
                   f'<rect width="{n}" height="{n}" fill="#FFFFFF"/>'
                   f'<path d="M{num(fx)},{num(y0 - n)} L{num(fx)},{num(y0)} L{num(x1)},{num(fy)} L{num(x1 + n)},{num(fy)} '
                   f'L{num(x1 + n)},{num(y0 - n)} Z" fill="#000000"/></mask>')
            r = f * 0.22
            flap = (f'M{num(fx)},{num(y0)} L{num(x1)},{num(fy)} H{num(fx + r)} '
                    f'Q{num(fx)},{num(fy)} {num(fx)},{num(fy - r)} Z')
            grad = (f'<linearGradient id="cpfg{i}" x1="{num(fx)}" y1="{num(fy)}" x2="{num(fx + f / 2)}" y2="{num(fy - f / 2)}" '
                    f'gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{tone(c, L=0.80, chroma=0.6)}"/>'
                    f'<stop offset="1" stop-color="{tone(c, L=0.90, chroma=0.4)}"/></linearGradient>')
            fs, flap_body = drop(f"cpfs{i}", f'<path d="{flap}" fill="url(#cpfg{i})"/>', n,
                                 max(0.5, n * 0.012), max(0.5, n * 0.014), 0.45)
            return defs + cut + grad + fs + de, f'<g mask="url(#cpfm{i})">{body}</g>' + flap_body + be
        # drive: its light, a small bright dot at the bottom right of the face
        lx, ly = x1 - w * 0.13, y1 - w * 0.15
        light = tone(c, L=0.92, chroma=0.9)
        if n <= 24:
            lx, ly = round(lx), round(ly)
            dot = f'<rect x="{lx - 2}" y="{ly - 2}" width="2" height="2" fill="{light}"/>'
            return defs + de, body + be + dot
        lr = w * 0.035
        fs, dot = filtered(f"cpld{i}", f'<circle cx="{num(lx)}" cy="{num(ly)}" r="{num(lr)}" fill="{light}"/>',
                           f'<feGaussianBlur in="SourceGraphic" stdDeviation="{num(lr * 0.8)}" result="b"/>'
                           f'<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>', "300%")
        return defs + de + fs, body + be + dot

    def style_captiva(n, c, d, i, shape="folder", fill=False, shadow=(0.02, 0.38)):
        if shape == "tile" or n <= 24:
            defs, body, cy, side = tile(n, i, tone(c, L=0.66, chroma=0.8), fill=fill)
            de, be = modeled(place(d, n, n / 2, cy, side * 0.66 if n >= 32 else None), n, i, *shadow)
            return defs + de, body + be
        # folders, files and drives: the shape in the color, small, on the theme's light grey tile,
        # with the same short shadow as the theme's own pictures
        defs, body, cy, side = tile(n, i, GREY, fill=fill)
        df, bf, d = carrier(shape, n, i, d, back=tone(c, L=0.50, chroma=0.9),
                            front=(tone(c, L=0.70, chroma=0.9), tone(c, L=0.58, chroma=0.9)),
                            highlight=tone(c, L=0.84, chroma=0.5), light=("#FFFFFF", None))
        de, be = modeled(d, n, i, *shadow)
        fi, inner = drop(f"cpis{i}", bf + be, n, n * 0.016, n * 0.016, 0.38)
        k = 0.68 * side / (n * 0.89)
        inner = f'<g transform="translate({num(n / 2 - k * n / 2)} {num(cy - k * n * 0.49)}) scale({num(k)})">{inner}</g>'
        return defs + df + de + fi, body + inner

    return {"captiva": ("the Captiva theme's own tile, recolored, white emblem; folders as a colored "
                        "shape on its grey tile", style_captiva),
            "captiva3d": ("captiva with emblems rendered in 3D by Blender: white plastic, glossy inlays "
                          "of the color (emblem_3d.py)", style_captiva3d),
            "captivaink": ("captiva with brand logos in pure black on a light grey tile", style_captivaink),
            "accent": ("captiva's tile in the Windows accent color for every icon, white emblem; files "
                       "with a folded corner, drives with a light",
                       style_accent)}
