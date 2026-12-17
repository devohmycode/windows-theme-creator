"""Clapperboard with a hinged striped bar and a chalk emblem."""
import math

from style_helpers import placer

RATIO = 0.07          # corner radius as a share of the tile: the model icons are almost square


def make(ns: dict) -> dict:
    paint_mono, tone, rgba = ns["paint_mono"], ns["tone"], ns["rgba"]
    num, oklch, from_oklch = ns["num"], ns["oklch"], ns["from_oklch"]
    tile_margin, tile_shadow, hex_rgb = ns["tile_margin"], ns["tile_shadow"], ns["hex_rgb"]
    place = placer(ns)

    # ── helpers ───────────────────────────────────────────────────────────

    def box(n, room=None, ratio=RATIO):
        """The tile: 95 % of the cell (engine.tile_margin), unless a style asks for its own room."""
        if room is None:
            m = tile_margin(n)
        else:
            m = max(1, round(n * 0.0625)) if n <= 24 else n * room
        s = n - 2 * m
        return m, m, s, s * ratio

    def rounded(x, y, w, h, r):
        return (f"M{num(x + r)},{num(y)} H{num(x + w - r)} Q{num(x + w)},{num(y)} {num(x + w)},{num(y + r)} "
                f"V{num(y + h - r)} Q{num(x + w)},{num(y + h)} {num(x + w - r)},{num(y + h)} H{num(x + r)} "
                f"Q{num(x)},{num(y + h)} {num(x)},{num(y + h - r)} V{num(y + r)} Q{num(x)},{num(y)} {num(x + r)},{num(y)} Z")

    def stops(seq):
        return "".join(f'<stop offset="{num(o)}" stop-color="{c}"' + ("" if a is None else f' stop-opacity="{num(a)}"') + "/>"
                       for o, c, a in seq)

    def grad(ident, x1, y1, x2, y2, seq):
        """seq: (offset, color, opacity or None), in user space."""
        return (f'<linearGradient id="{ident}" x1="{num(x1)}" y1="{num(y1)}" x2="{num(x2)}" y2="{num(y2)}" '
                f'gradientUnits="userSpaceOnUse">{stops(seq)}</linearGradient>')

    def bbgrad(ident, seq, x2=1, y2=1):
        """A gradient across each painted shape's own box."""
        return f'<linearGradient id="{ident}" x1="0" y1="0" x2="{x2}" y2="{y2}">{stops(seq)}</linearGradient>'

    def radial(ident, cx, cy, r, seq):
        return (f'<radialGradient id="{ident}" cx="{num(cx)}" cy="{num(cy)}" r="{num(r)}" '
                f'gradientUnits="userSpaceOnUse">{stops(seq)}</radialGradient>')

    def put(d, n, shape, cx, cy, share):
        """The emblem centered on (cx, cy), its longer side `share` of the cell (for the tile's
        size); on a file it moves away from the folded corner."""
        x, y, s, _ = box(n)
        dx = -s * 0.035 if shape == "file" else 0
        return place(d, n, cx + dx, cy - dx, n * share * (s / (n * 0.89)))

    def fx(fid, n, body, prims, pad=0.25):
        """The body drawn through a filter whose region is the cell plus a margin."""
        return (f'<filter id="{fid}" filterUnits="userSpaceOnUse" x="{num(-n * pad)}" y="{num(-n * pad)}" '
                f'width="{num(n * (1 + 2 * pad))}" height="{num(n * (1 + 2 * pad))}" '
                f'color-interpolation-filters="sRGB">{prims}</filter>', f'<g filter="url(#{fid})">{body}</g>')

    def drop(fid, body, n, dy, sd, opacity, color="#000000", dx=0.0):
        return fx(fid, n, body, f'<feDropShadow dx="{num(dx)}" dy="{num(dy)}" stdDeviation="{num(sd)}" '
                                f'flood-color="{color}" flood-opacity="{num(opacity)}"/>')

    def frame(n, i, shape, inner, flap="#FFFFFF", led="#FFFFFF", shadow=0.35, over="", ratio=RATIO):
        """The tile's content kept inside its outline (a file's with its corner cut off), the
        file's folded corner, the drive's light, `over` drawn past the outline, and a soft
        shadow under the whole from 32 px."""
        x, y, s, r = box(n, ratio=ratio)
        defs = f'<clipPath id="mft{i}"><path d="{rounded(x, y, s, s, r)}"/></clipPath>'
        body = inner
        extra = ""
        if shape == "file":
            f = s * 0.30
            if n <= 24:
                f = max(4, round(f))
            fx_, fy = x + s - f, y + f
            defs += (f'<clipPath id="mfk{i}"><path d="M{num(x - 1)},{num(y - 1)} H{num(fx_ - 1)} L{num(x + s + 1)},{num(fy + 1)} '
                     f'V{num(y + s + 1)} H{num(x - 1)} Z"/></clipPath>')
            body = f'<g clip-path="url(#mfk{i})">{body}</g>'
            rr = f * 0.22
            fp = (f'<path d="M{num(fx_)},{num(y)} L{num(x + s)},{num(fy)} H{num(fx_ + rr)} '
                  f'Q{num(fx_)},{num(fy)} {num(fx_)},{num(fy - rr)} Z" fill="{flap}"/>')
            if n >= 32:
                fd, fp = drop(f"mff{i}", fp, n, n / 96, n / 96, 0.40, dx=-n / 96)
                defs += fd
            extra += fp
        if shape == "drive":
            lx, ly = x + s - s * 0.15, y + s - s * 0.15
            if n <= 24:
                lx, ly = round(lx), round(ly)
                extra += f'<rect x="{lx - 2}" y="{ly - 2}" width="2" height="2" fill="{led}"/>'
            else:
                lr = s * 0.04
                defs += radial(f"mfl{i}", lx, ly, lr * 3.2, ((0, led, 0.65), (1, led, 0)))
                extra += (f'<circle cx="{num(lx)}" cy="{num(ly)}" r="{num(lr * 3.2)}" fill="url(#mfl{i})"/>'
                          f'<circle cx="{num(lx)}" cy="{num(ly)}" r="{num(lr)}" fill="{led}"/>')
        body = f'<g clip-path="url(#mft{i})">{body}</g>' + extra + over
        if n >= 32 and shadow:
            dy, sd = tile_shadow(n)
            fd, body = drop(f"mfs{i}", body, n, dy, sd, shadow)
            defs += fd
        return defs, body

    def fill_rect(n, fill, extra=""):
        return f'<rect x="-1" y="-1" width="{n + 2}" height="{n + 2}" fill="{fill}"{extra}/>'

    def border(n, color, w, ratio=RATIO):
        x, y, s, r = box(n, ratio=ratio)
        return f'<path d="{rounded(x + w / 2, y + w / 2, s - w, s - w, max(0.5, r - w / 2))}" fill="none" stroke="{color}" stroke-width="{num(w)}"/>'

    def hues(c, ident, x1, x2):
        """A gradient along x across three neighboring hues of the color, light to deep."""
        L0, C0, h0 = oklch(c)
        cc = C0 * 1.1
        return grad(ident, x1, 0, x2, 0, ((0, from_oklch(0.80, cc * 0.85, h0 - 40), None),
                                          (0.5, from_oklch(0.69, cc, h0), None),
                                          (1, from_oklch(0.58, cc, h0 + 40), None)))

    def screw(ident, cx, cy, rr, angle):
        g = bbgrad(ident, ((0, "#F6F7F8", None), (0.55, "#A2A7AD", None), (1, "#5C6168", None)))
        ux, uy = math.cos(angle) * rr * 0.62, math.sin(angle) * rr * 0.62
        return g, (f'<circle cx="{num(cx)}" cy="{num(cy)}" r="{num(rr)}" fill="url(#{ident})" stroke="#26282C" stroke-width="{num(rr * 0.14)}"/>'
                   f'<path d="M{num(cx - ux)},{num(cy - uy)} L{num(cx + ux)},{num(cy + uy)}" stroke="#3A3D42" '
                   f'stroke-width="{num(rr * 0.24)}" stroke-linecap="round"/>')

    # ── clapperboard ──────────────────────────────────────────────────────

    def style_clapper(n, c, d, i, shape="folder"):
        """A clapperboard: a hinged bar striped in black and in a gradient across three neighboring
        hues of the color, a black slate held by screws; the emblem in white chalk on the slate."""
        x, y, s, r = box(n)
        stripe = tone(c, L=0.68, chroma=1.1)
        chalk = "#F2F2EE"
        if n <= 24:
            bh = 3 if n <= 16 else (4 if n <= 20 else 5)
            d = put(d, n, shape, n / 2, n / 2 + (1 if n <= 20 else 2), 0.54)
            de, be = paint_mono(d, n, i, chalk)
            bar = "".join(f'<rect x="{x + k * 4 + (bh - 1 - j)}" y="{y + j}" width="2" height="1"/>'
                          for j in range(bh) for k in range(-1, n // 4 + 2))
            inner = (fill_rect(n, "#1E1F23") + f'<rect x="0" y="0" width="{n}" height="{y + bh}" fill="#0C0C0E"/>'
                     + f'<g fill="url(#mdh{i})">{bar}</g>' + be)
            fd, fb = frame(n, i, shape, inner, "#FFFFFF", stripe, 0)
            return hues(c, f"mdh{i}", x, x + s) + de + fd, fb
        bh, gl = s * 0.25, s * 0.028
        d = put(d, n, shape, n / 2, (y + bh + gl + y + s) / 2 - s * 0.01, 0.44)
        defs = grad(f"mda{i}", 0, y + bh, 0, y + s, ((0, "#2C2D32", None), (1, "#131417", None)))
        defs += grad(f"mdb{i}", 0, y, 0, y + bh, ((0, "#FFFFFF", 0.22), (0.5, "#FFFFFF", 0.05), (1, "#000000", 0.15)))
        inner = fill_rect(n, f"url(#mda{i})")
        inner += f'<rect x="-1" y="-1" width="{n + 2}" height="{num(y + bh + 1)}" fill="#0F0F12"/>'
        w, sl = s * 0.12, bh * 0.85
        x0 = x + s * 0.17
        stripes = ""
        k = 0
        while x0 + k * 2 * w < x + s + w:
            xs = x0 + k * 2 * w
            stripes += (f'<path d="M{num(xs)},{num(y + bh)} L{num(xs + w)},{num(y + bh)} L{num(xs + w + sl)},{num(y)} '
                        f'L{num(xs + sl)},{num(y)} Z"/>')
            k += 1
        defs += hues(c, f"mdh{i}", x0, x + s)
        inner += f'<g fill="url(#mdh{i})">{stripes}</g>'
        inner += f'<rect x="-1" y="-1" width="{n + 2}" height="{num(y + bh + 1)}" fill="url(#mdb{i})"/>'
        inner += f'<rect x="-1" y="{num(y + bh)}" width="{n + 2}" height="{num(gl)}" fill="#050506"/>'
        if n >= 48:
            g1, s1 = screw(f"mdc{i}", x + s * 0.085, y + bh / 2, s * 0.042, 0.7)
            defs += g1
            inner += s1
        if n >= 64:
            g2, s2 = screw(f"mdd{i}", x + s * 0.085, y + bh + gl + s * 0.075, s * 0.036, 2.1)
            defs += g2
            inner += s2
        if n >= 96:
            inner += (f'<path d="M{num(x + s * 0.30)},{num(y + s * 0.93)} H{num(x + s * 0.70)}" stroke="#FFFFFF" '
                      f'stroke-opacity="0.16" stroke-width="{num(n / 160)}"/>')
        defs += grad(f"mde{i}", 0, y + s * 0.35, 0, y + s * 0.9, ((0, "#FFFFFF", None), (1, "#D8D8D3", None)))
        de, be = paint_mono(d, n, i, f"url(#mde{i})")
        defs += de
        inner += be + border(n, "#4C4E55", max(1.0, n / 128))
        fd, fb = frame(n, i, shape, inner, "#E8E8E4", stripe, 0.35)
        return defs + fd, fb

    return {"clapper": ("clapperboard: bar striped in black and in a gradient across three hues of the color, "
                        "black slate with screws, chalk emblem", style_clapper)}
