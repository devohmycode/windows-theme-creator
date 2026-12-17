"""squircle: the look of the Captiva icon theme's original preview (2014), measured on it.

Every icon is a tile: a superellipse (|x|^5 + |y|^5 = 1) 95 % of the cell wide (the preview's own
is 87 %; engine.tile_margin, as every style), seen as a
thin slab. Its face carries a lighter band at the top (about a tenth of the tile) and sits on a
darker lip at the bottom (another tenth), whose edges follow the tile's curve; a soft shadow lifts
it from 32 px. Applications take the icon's color as it is, vivid, with a flat white emblem and a
short soft shadow under it (a dark emblem on a light grey tile). Folders, files and drives sit on the theme's light tile (near white,
grey lip), drawn at a smaller size of their own (INNER_SIZE: the 16 px folder inside the 32 px
tile, the 24 px one inside the 48 px tile...), so that they stay on whole pixels; at 24 px and
below they become a colored tile with a white emblem.

folder_icons registers the style with STYLES.update(make(globals())) and reads INNER_SIZE.
"""
import math

# size: tile left, tile top, tile side, top band, bottom lip (whole pixels)
GEOMETRY = {
    16: (1, 1, 14, 0, 1), 20: (1, 1, 18, 0, 1), 24: (1, 1, 22, 2, 2), 32: (1, 1, 30, 3, 3),
    40: (1, 1, 38, 4, 4), 48: (1, 1, 46, 4, 4), 64: (2, 2, 60, 6, 6), 96: (2, 2, 92, 10, 10),
    256: (6, 6, 244, 25, 25),
}

# Folders, files and drives on the light tile: the size their shape is drawn at, and its scale
INNER_SIZE = {"squircle": {32: (16, 1), 40: (20, 1), 48: (24, 1), 64: (32, 1), 96: (48, 1), 256: (256, 0.5)}}

EXPONENT = 5.0      # superellipse exponent, fitted on the corners of the preview's tiles
LIGHT = ("#FEFCFE", "#F8F4F7", "#F3EFF2", "#E8E6E7", "#D9D8D9")   # band, face top, face bottom, lip top, lip bottom


def squircle(x0, y0, side, num) -> str:
    """Outline of the superellipse tile whose box is (x0, y0, side, side)."""
    a = side / 2
    cx, cy = x0 + a, y0 + a
    k = max(16, min(96, int(side)))   # points per quadrant
    e = 2 / EXPONENT
    pts = []
    for q in range(4 * k):
        t = 2 * math.pi * q / (4 * k)
        c, s = math.cos(t), math.sin(t)
        pts.append(f"{num(cx + a * math.copysign(abs(c) ** e, c))},{num(cy + a * math.copysign(abs(s) ** e, s))}")
    return "M" + " L".join(pts) + " Z"


def make(ns: dict) -> dict:
    carrier, paint_mono, tone, num = ns["carrier"], ns["paint_mono"], ns["tone"], ns["num"]
    centered, gradient, filtered, oklch = ns["centered"], ns["gradient"], ns["filtered"], ns["oklch"]
    tile_shadow = ns["tile_shadow"]

    def tile(n, i, band, face, lip):
        """The slab: (defs, body, center y of the face). band: color of the top band; face, lip:
        (top, bottom) gradients."""
        x0, y0, side, lt, lb = GEOMETRY[n]
        whole = squircle(x0, y0, side, num)
        raised = squircle(x0, y0 - lb, side, num)
        defs = (gradient(f"sqf{i}", y0 + lt, y0 + side - lb, *face) +
                gradient(f"sql{i}", y0 + side - lb, y0 + side, *lip) +
                f'<clipPath id="sqa{i}"><path d="{whole}"/></clipPath>')
        body = f'<path d="{whole}" fill="url(#sql{i})"/>'
        if lt:
            defs += f'<clipPath id="sqb{i}"><path d="{squircle(x0, y0 + lt, side, num)}"/></clipPath>'
            body += (f'<g clip-path="url(#sqa{i})"><path d="{raised}" fill="{band}"/></g>'
                     f'<g clip-path="url(#sqb{i})"><path d="{raised}" fill="url(#sqf{i})"/></g>')
        else:
            body += f'<g clip-path="url(#sqa{i})"><path d="{raised}" fill="url(#sqf{i})"/></g>'
        if n >= 32:
            dy, sd = tile_shadow(n)
            fd, body = filtered(f"sqs{i}", body, f'<feDropShadow dx="0" dy="{num(dy)}" '
                                                 f'stdDeviation="{num(sd)}" flood-color="#000000" '
                                                 f'flood-opacity="0.40"/>', "135%")
            defs += fd
        return defs, body, y0 + lt + (side - lt - lb) / 2

    def colored_tile(n, i, c):
        return tile(n, i, tone(c, dL=0.035), (c, tone(c, dL=-0.025)), (tone(c, dL=-0.045), tone(c, dL=-0.085)))

    def style_squircle(n, c, d, i, shape="folder"):
        inner = d.get("inner")
        if shape == "tile" or inner is None:
            defs, body, cy = colored_tile(n, i, c)
            lightness, chroma, _ = oklch(c)
            # a light grey tile takes a dark emblem, as the theme's light tiles do
            ink = tone(c, L=0.38) if lightness > 0.8 and chroma < 0.04 else "#FFFFFF"
            de, be = paint_mono(centered(d, n, cy), n, i, ink, shadow=("#000000", 0.35 if ink == "#FFFFFF" else 0.2))
            return defs + de, body + be
        # folders, files and drives: their own smaller drawing, in the color, on the light tile
        defs, body, cy = tile(n, i, LIGHT[0], LIGHT[1:3], LIGHT[3:5])
        m, k = INNER_SIZE["squircle"][n]
        df, bf, dm = carrier(shape, m, i, inner, back=tone(c, dL=-0.10),
                             front=(tone(c, dL=0.02), tone(c, dL=-0.03)),
                             highlight=tone(c, dL=0.10, chroma=0.8) if m >= 32 else None,
                             light=("#FFFFFF", None))
        de, be = paint_mono(dm, m, i, "#FFFFFF", shadow=(tone(c, L=0.25), 0.35))
        if k == 1:
            place = f"translate({round(n / 2 - m / 2)} {round(cy - m / 2)})"
        else:
            place = f"translate({num(n / 2 - m * k / 2)} {num(cy - m * k / 2)}) scale({num(k)})"
        return defs + df + de, body + f'<g transform="{place}">{bf + be}</g>'

    return {"squircle": ("the Captiva theme's original look: vivid superellipse slab, light top band, "
                         "darker lip, white emblem; folders drawn small on its light tile", style_squircle)}
