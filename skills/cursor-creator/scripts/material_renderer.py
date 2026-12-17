"""Paint a surface in body-mask coordinates. All roles retain their SVG geometry."""
import base64
import io
import math
from functools import lru_cache

from PIL import Image, ImageChops, ImageColor, ImageFilter

from cursor_engine import luminance, render
from cursor_styles import Look, _filled
from material_analysis import TILE, tile_bytes
from pattern_engine import decorate

SCALE = 5
SIDE = 32 * SCALE


def material_look(m):
    p, light = m["palette"], m["lighting"]
    dx = -1 if light["direction"].endswith("left") else 1
    dy = -1 if light["direction"].startswith("top") else 1
    ink, ivory = p["outline"], p["highlight"]
    bright = luminance(ImageColor.getrgb(ink)) > .2
    rim = "#080A10" if bright else "#FCFBF8"
    accent_rim = "#101522" if luminance(ImageColor.getrgb(ivory)) > .18 else "#FAFAFA"
    return Look(body=p["primary"], line=ink, halo=rim, halo_w=.52,
                accent=ivory, accent_line=accent_rim, spinner=ivory, tone=m["body"],
                shadow=(-dx * .65, -dy * .95, "#030713", .87, light["shadow"]), material=m)


def body_key(d):
    return tuple(d.body)


def masks_for(jobs):
    """Render each distinct silhouette once, including the stationary arrow of an animation."""
    keys = dict.fromkeys(body_key(d) for _, look, d in jobs if look.material and d.body)
    items = [(key, SIDE, f'<svg xmlns="http://www.w3.org/2000/svg" width="{SIDE}" height="{SIDE}" '
              f'viewBox="0 0 32 32">{_filled(key, "#FFFFFF")}</svg>') for key in keys]
    return {k: v.getchannel("A") for k, v in render(items, supersample=1).items()} if items else {}


def mix(a, b, weight):
    t = min(1., max(0., weight))
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def sites(points, count, jitter):
    # Farthest point sampling keeps all cells inside the actual pointer.
    first = min(points, key=lambda p: p[0] + p[1])
    seeds = [first]
    candidates = points[::max(1, len(points) // 250)]
    for _ in range(1, count):
        def distance(p):
            x, y = p
            nearest = min((x - u) ** 2 + (y - v) ** 2 for u, v in seeds)
            return nearest * (1 + jitter * .35 * math.sin(x * 13 + y * 17))
        seeds.append(max(candidates, key=distance))
    return seeds


def paint(mask, m, level, size=32, role="", hotspot=(0, 0)):
    """Texture, bevel and directional shading sampled in 32-unit design space."""
    surf, geo, light, structure = (m[k] for k in ("surface", "geometry", "lighting", "structure"))
    palette = m["palette"]
    primary, secondary, highlight, outline = (ImageColor.getrgb(palette[k])
        for k in ("primary", "secondary", "highlight", "outline"))
    tiles = [tile_bytes(t) for t in m["tiles"]]
    detail = {"subtle": .65, "balanced": 1., "rich": 1.4}[m["detail"]]
    pattern = "smooth" if m.get("motifs") and structure["pattern"] == "cells" else structure["pattern"]
    density = structure["density"]
    extract = m["method"] == "extract"
    if extract:
        pattern = "smooth"
    x0, y0, x1, y1 = mask.getbbox()
    alpha = mask.load()
    points = [(x, y) for y in range(y0, y1) for x in range(x0, x1) if alpha[x, y] > 128]
    if not points:
        raise ValueError("Empty cursor body mask")
    area = len(points) / SCALE ** 2
    # Narrow stems and precision tools keep a continuous bright stroke.
    core = mask.filter(ImageFilter.MinFilter(11))
    thin = not core.getbbox() or area < 38
    count = 1
    if pattern == "cells" and not thin:
        count = max(2, min(15, round((area ** .5) * (.21 + .31 * density) * detail * (1 + level * .24))))
    seeds = sites(points, count, structure["irregularity"])
    direction = light["direction"]
    dx = 1 if direction.endswith("left") else -1
    dy = 1 if direction.startswith("top") else -1
    height = mask.filter(ImageFilter.GaussianBlur(.6 + geo["bevel"] * SCALE * .64))
    edge = ImageChops.subtract(ImageChops.offset(height, -dx, -dy),
                               ImageChops.offset(height, dx, dy), scale=1, offset=128).load()
    gloss = surf["gloss"] * light["reflection"]
    strength = surf["textureStrength"] * detail * (.52 + level * .24)
    seam = structure["seamWidth"] * SCALE * (.60 - level * .1)
    result = Image.new("RGB", (SIDE, SIDE), primary)
    out = result.load()
    white = (255, 255, 255)
    for y in range(max(y0 - 1, 0), min(y1 + 1, SIDE)):
        for x in range(max(x0 - 1, 0), min(x1 + 1, SIDE)):
            if not alpha[x, y]:
                continue
            u, v = (x - x0) / (x1 - x0), (y - y0) / (y1 - y0)
            if dx < 0:
                u = 1 - u
            if dy < 0:
                v = 1 - v
            fall = .65 * v + .35 * u
            band = math.exp(-((fall - .26) / (.045 + .13 * surf["roughness"])) ** 2)
            cell = 0
            border = 0
            bevel = 0
            if count > 1:
                (a, cell), (b, j) = sorted(((x - sx) ** 2 + (y - sy) ** 2, i)
                                          for i, (sx, sy) in enumerate(seeds))[:2]
                sx, sy = seeds[cell]
                ex, ey = seeds[j][0] - sx, seeds[j][1] - sy
                gap = (b - a) / (2 * max(1, math.hypot(ex, ey)))
                border = min(1., max(0., seam + .55 - gap)) if seam else 0
                bevel = (1 if ex * dx + ey * dy < 0 else -.65) * max(0., 1 - abs(gap - seam - 1) / 2)
                color = highlight if cell == 0 else mix(primary, secondary, (.12, .88, .04, .56, .28)[cell % 5])
                fall = .55 * fall + .45 * (.5 + (dx * (x - sx) + dy * (y - sy)) / 62)
            else:
                color = mix(secondary, primary, fall)
            if m["body"] == "light":
                color = mix(color, highlight, .45)
            noise = 0
            if tiles:
                tile = tiles[cell % len(tiles)]
                tx, ty = int(x * .72) % (2 * TILE), int(y * .72) % (2 * TILE)
                tx, ty = min(tx, 2 * TILE - tx - 1), min(ty, 2 * TILE - ty - 1)
                noise = (tile[ty * TILE + tx] - 128) / 128
            if pattern == "grain" or (not tiles and pattern == "cells"):
                noise += .24 * math.sin(x * 71.3 + math.sin(y * 65.7) * 157)
            elif pattern in ("weave", "stripes"):
                rate = .25 + density * .53
                noise += .45 * math.sin(rate * (x + y))
                if pattern == "weave":
                    noise += .35 * math.sin(rate * (x - y))
            if thin:
                color = mix(secondary, highlight, .52)
                noise *= .22
            if extract:
                shade = 0
            else:
                shade = ((.48 - fall) * (.22 + geo["depth"] * .43)
                         + ((edge[x, y] - 128) / 128 + bevel) * geo["bevel"] * .8
                         + band * gloss * (.4 + surf["metallic"] * .5)
                         + surf["transmission"] * max(0, fall - .67) * .8)
            shade += noise * strength
            color = mix(color, white if shade > 0 else outline, abs(shade))
            if border:
                color = mix(color, outline, border)
            out[x, y] = tuple(round(c) for c in color)
    if m.get("motifs"):
        result = decorate(result, mask, m, size, role, hotspot)
    return encode(result)


def encode(result):
    stream = io.BytesIO()
    result.save(stream, format="PNG")
    return base64.b64encode(stream.getvalue()).decode("ascii")


def surface_factory(jobs):
    masks = masks_for(jobs)

    @lru_cache(maxsize=None)
    def surface(material_id, key, level, size, role, hotspot):
        return paint(masks[key], materials[material_id], level, size, role, hotspot)

    materials = {id(look.material): look.material for _, look, _ in jobs if look.material}

    def image_for(look, drawing, size):
        if not look.material or not drawing.body:
            return None
        level = 0 if size <= 32 else (1 if size <= 64 else 2)
        patterned = bool(look.material.get("motifs"))
        return surface(id(look.material), body_key(drawing), level, size if patterned else 32,
                       drawing.role if patterned else "", drawing.hotspot if patterned else (0, 0))

    @lru_cache(maxsize=None)
    def ring(material_id, role, orbit, size):
        from PIL import ImageDraw
        m = materials[material_id]
        x, y, radius = orbit
        r = (radius + 2) * SCALE
        mask = Image.new("L", (SIDE, SIDE))
        ImageDraw.Draw(mask).ellipse((x*SCALE-r, y*SCALE-r, x*SCALE+r, y*SCALE+r), fill=255)
        # A midtone under the rotating arc holds contrast on both light and dark surfaces.
        colors = [ImageColor.getrgb(m["palette"][k]) for k in ("primary", "secondary", "highlight")]
        candidates = [mix(a, b, step / 20) for a, b in zip(colors, colors[1:]) for step in range(21)]
        field = min(candidates, key=lambda rgb: abs(luminance(rgb) - .21))
        base = Image.new("RGB", mask.size, tuple(round(v) for v in field))
        return encode(decorate(base, mask, m, size, role, (x, y), "spinner"))

    def ring_for(look, drawing, size):
        if look.material and drawing.orbit and any(
                layer.get("clip") == "spinner" and size >= layer.get("minSize", 32)
                and ("roles" not in layer or drawing.role in layer["roles"])
                for layer in look.material.get("motifs", ())):
            return ring(id(look.material), drawing.role, drawing.orbit, size)
        return None

    image_for.ring = ring_for
    return image_for
