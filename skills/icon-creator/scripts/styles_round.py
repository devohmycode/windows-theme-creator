"""Coin 3D with a rendered emblem and a compact white fallback."""
import math

from styles_captiva import RENDER_FILL, art_uri, render_of
from style_helpers import placer

FOLD = 0.60                 # distance of the file's fold line from the center, as a share of the radius
LED_AT = 0.78               # distance of the drive's light from the center, as a share of the radius
EMBLEM = 0.50               # the emblem's longer side, as a share of the cell
COIN_EMBLEM = 0.44          # smaller inside a coin's rim: at 0.50 wide emblems looked crammed in


def make(ns: dict) -> dict:
    paint_mono, tone, mix, rgba = ns["paint_mono"], ns["tone"], ns["mix"], ns["rgba"]
    filtered, num, pixel_box = ns["filtered"], ns["num"], ns["pixel_box"]
    place = placer(ns)
    k2 = math.sqrt(0.5)

    def radius(n):
        return n / 2 - (0.5 if n <= 24 else n / 48)   # room for the shadow from 32 px

    def outline(n, r, shape, R):
        """The disc of radius r (centered in the cell); a file's is cut along its fold line, at
        FOLD * R from the center, perpendicular to the top-right diagonal."""
        c = n / 2
        if shape != "file":
            return (f"M{num(c - r)},{num(c)} A{num(r)},{num(r)} 0 1 0 {num(c + r)},{num(c)} "
                    f"A{num(r)},{num(r)} 0 1 0 {num(c - r)},{num(c)} Z")
        t = FOLD * R
        s = math.sqrt(max(0.0, r * r - t * t))
        ax, ay = c + t * k2 - s * k2, c - t * k2 - s * k2
        bx, by = c + t * k2 + s * k2, c - t * k2 + s * k2
        return f"M{num(ax)},{num(ay)} A{num(r)},{num(r)} 0 1 0 {num(bx)},{num(by)} Z"

    def flap_path(n, R):
        """The cut-off cap folded down in front of the disc: bounded by the fold line and the
        cap's arc mirrored across it."""
        c, t = n / 2, FOLD * R
        s = math.sqrt(R * R - t * t)
        ax, ay = c + t * k2 - s * k2, c - t * k2 - s * k2
        bx, by = c + t * k2 + s * k2, c - t * k2 + s * k2
        return f"M{num(ax)},{num(ay)} A{num(R)},{num(R)} 0 0 0 {num(bx)},{num(by)} Z"

    def circle(n, r, fill, extra=""):
        return f'<circle cx="{num(n / 2)}" cy="{num(n / 2)}" r="{num(r)}" fill="{fill}"{extra}/>'

    def radial(ident, cx, cy, r, pairs):
        s = "".join(f'<stop offset="{o}" stop-color="{c}"{"" if a is None else f" stop-opacity=\"{a}\""}/>'
                    for o, c, a in pairs)
        return (f'<radialGradient id="{ident}" cx="{num(cx)}" cy="{num(cy)}" r="{num(r)}" '
                f'gradientUnits="userSpaceOnUse">{s}</radialGradient>')

    def linear(ident, x1, y1, x2, y2, pairs):
        s = "".join(f'<stop offset="{o}" stop-color="{c}"/>' for o, c in pairs)
        return (f'<linearGradient id="{ident}" x1="{num(x1)}" y1="{num(y1)}" x2="{num(x2)}" y2="{num(y2)}" '
                f'gradientUnits="userSpaceOnUse">{s}</linearGradient>')

    def emblem(d, n, shape, share=EMBLEM):
        c = n / 2
        dx = -n * 0.03 if shape == "file" else 0
        return place(d, n, c + dx, c - dx, n * share)

    def framed(n, i, shape, defs, inner, edge, flap, led, halo=None):
        """The disc's layers kept inside its outline, its edge line, the file's folded cap, the
        drive's light, and a soft shadow under the whole from 32 px."""
        R = radius(n)
        e = 1.0 if n <= 48 else n / 48
        clip = f'<clipPath id="rdc{i}"><path d="{outline(n, R, shape, R)}"/></clipPath>'
        body = (f'<g clip-path="url(#rdc{i})">{inner}</g>'
                f'<path d="{outline(n, R - e / 2, shape, R)}" fill="none" stroke="{edge}" stroke-width="{num(e)}"/>')
        if shape == "file":
            fp = f'<path d="{flap_path(n, R - e / 2)}" fill="{flap}" stroke="{edge}" stroke-width="{num(e)}" stroke-linejoin="round"/>'
            if n >= 32:
                fd, fp = filtered(f"rdf{i}", fp, f'<feDropShadow dx="{num(-n / 96)}" dy="{num(n / 96)}" stdDeviation="{num(n / 96)}" '
                                                 f'flood-color="#000000" flood-opacity="0.35"/>', "150%")
                defs += fd
            body += fp
        if shape == "drive":
            lx = ly = n / 2 + LED_AT * R * k2
            lr = max(1.0, n / 22)
            if n <= 24:
                lx, ly, lr = round(lx), round(ly), 1.0
            if halo and n >= 48:
                defs += radial(f"rdl{i}", lx, ly, lr * 3, ((0, halo, 0.7), (1, halo, 0)))
                body += f'<circle cx="{num(lx)}" cy="{num(ly)}" r="{num(lr * 3)}" fill="url(#rdl{i})"/>'
            if n <= 24:   # a whole pixel square: a ringed dot of 2 px turns grey
                body += f'<rect x="{num(lx - 1)}" y="{num(ly - 1)}" width="2" height="2" fill="{led}"/>'
            else:
                body += (f'<circle cx="{num(lx)}" cy="{num(ly)}" r="{num(lr)}" fill="{led}" '
                         f'stroke="{edge}" stroke-width="{num(max(0.5, lr / 3))}"/>')
        if n >= 32:
            fs, body = filtered(f"rds{i}", body, f'<feDropShadow dx="0" dy="{num(n / 64)}" stdDeviation="{num(n / 64)}" '
                                                 f'flood-color="#000000" flood-opacity="0.35"/>', "130%")
            defs += fs
        return defs + clip, body

    def lifted(n, i, defs, body, shadow):
        """The emblem lifted off the face by a drop shadow from 32 px: shadow = (offset and blur
        as shares of the icon size, opacity)."""
        if n < 32:
            return defs, body
        k, opacity = shadow
        fs, body = filtered(f"rdl{i}x", body, f'<feDropShadow dx="0" dy="{num(n * k)}" stdDeviation="{num(n * k)}" '
                                              f'flood-color="#000000" flood-opacity="{opacity}"/>', "150%")
        return defs + fs, body

    def picture(n, i, uri, size, ink=None):
        """A picture (logo, illustration, 3D render) centered on the face, recolored to one ink
        when given."""
        x = n / 2 - size / 2
        body = f'<image href="{uri}" x="{num(x)}" y="{num(x)}" width="{num(size)}" height="{num(size)}"/>'
        prims = ""
        if ink:
            r, g, b = (int(ink[k:k + 2], 16) / 255 for k in (1, 3, 5))
            prims += (f'<feColorMatrix type="matrix" values="0 0 0 0 {num(r)}  0 0 0 0 {num(g)}  0 0 0 0 {num(b)}  0 0 0 1 0" '
                      f'result="m"/>')
        if not prims:
            return "", body
        return filtered(f"rdp{i}", body, prims, "140%")

    # a long, soft shadow under every coin's emblem, logo or render (the user asked for it)
    LIFT = (0.030, 0.55)

    def style_coin3d(n, c, d, i, shape="folder"):
        def m(lightness):
            return tone(c, L=lightness, chroma=0.40)

        R = radius(n)
        rim = max(1.0, round(n / 12)) if n <= 64 else n / 12
        d = emblem(d, n, shape, COIN_EMBLEM)
        defs = (linear(f"rdc{i}m", 0, 0, n, n, ((0, m(0.86)), (0.5, m(0.66)), (1, m(0.50))))
                + linear(f"rdc{i}f", 0, n, n, 0, ((0, m(0.66)), (1, m(0.84)))))
        inner = circle(n, R, f"url(#rdc{i}m)" if n >= 24 else m(0.62))
        if n >= 48:
            dash = 2 * math.pi * (R - rim / 2) / round(n * 0.9)
            inner += circle(n, R - rim / 2, "none", f' stroke="{m(0.40)}" stroke-opacity="0.55" stroke-width="{num(rim)}" '
                                                     f'stroke-dasharray="{num(dash * 0.4)} {num(dash * 0.6)}"')
        inner += circle(n, R - rim, f"url(#rdc{i}f)" if n >= 24 else m(0.76))
        if n >= 64:
            inner += circle(n, R - rim * 1.9, "none", f' stroke="{m(0.50)}" stroke-width="{num(n / 96)}" '
                                                       f'stroke-dasharray="{num(n / 96)} {num(n / 64)}" stroke-linecap="round"')
        de, be = lifted(n, i, *rendered(n, c, d, i), LIFT)
        light = tone(c, L=0.72, chroma=1.3)
        return framed(n, i, shape, defs + de, inner + be, m(0.30), m(0.92), light, light)

    def rendered(n, c, d, i):
        """The emblem's Blender render in white plastic, its details cut through so that the coin
        shows in them (emblem_3d.py render coin3d); emblems drawn with strokes, which Blender
        cannot extrude, in the same white, shaded from pure white at the top to a light grey."""
        path = render_of(d.get("icon", ""), c, "coin") if n >= 32 else None
        if path is not None:
            return picture(n, i, art_uri(path), n * COIN_EMBLEM * 1.08 / RENDER_FILL)
        if n < 32:
            return paint_mono(d, n, i, "#FFFFFF")
        x0, y0, x1, y1 = pixel_box(d)
        grad = linear(f"rdw{i}", 0, y0, 0, y1, ((0.45, "#FFFFFF"), (1, "#D9D9DC")))
        de, be = paint_mono(d, n, i, f"url(#rdw{i})")
        return grad + de, be

    return {"coin3d": ("coin tinted with the color, a Blender emblem on its face", style_coin3d)}
