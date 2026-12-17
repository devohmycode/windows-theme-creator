"""Graphic styles: artdeco, longshadow, linocut, ukiyo, stamp.
Looks taken from posters and prints rather than from materials: an art deco lacquer panel with a
sunburst and gold lines, flat design with a long shadow, a linocut (carved halo, gouge marks, ragged ink), a Japanese woodblock print
(graded sky, sun, rows of waves) and a postage stamp (perforated edges, engraved panel, postmark).
Every icon is a tile, as in styles_advanced: folders and applications are the tile alone, a file
has the tile's top-right corner cut off and folded down in front of it, a drive a small light at
the bottom right. Effects are dropped at 24 px and below, where they would only blur.

folder_icons registers them with STYLES.update(make(globals())).
"""
import math

from style_helpers import _hash, placer

EMBLEM = 0.56               # the emblem's longer side, as a share of the cell


def make(ns: dict) -> dict:
    paint_mono, tone, rgba = ns["paint_mono"], ns["tone"], ns["rgba"]
    num, pixel_box, hex_rgb = ns["num"], ns["pixel_box"], ns["hex_rgb"]
    oklch, from_oklch = ns["oklch"], ns["from_oklch"]
    tile_margin, tile_shadow = ns["tile_margin"], ns["tile_shadow"]
    place = placer(ns)

    # ── helpers (the tile, as styles_advanced draws it) ───────────────────

    def box(n, room=None, ratio=0.24):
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

    def grad(ident, x1, y1, x2, y2, stops):
        """stops: (offset, color, opacity or None)."""
        s = "".join(f'<stop offset="{num(o)}" stop-color="{c}"' + ("" if a is None else f' stop-opacity="{num(a)}"') + "/>"
                    for o, c, a in stops)
        return (f'<linearGradient id="{ident}" x1="{num(x1)}" y1="{num(y1)}" x2="{num(x2)}" y2="{num(y2)}" '
                f'gradientUnits="userSpaceOnUse">{s}</linearGradient>')

    def radial(ident, cx, cy, r, stops):
        s = "".join(f'<stop offset="{num(o)}" stop-color="{c}" stop-opacity="{num(a)}"/>' for o, c, a in stops)
        return (f'<radialGradient id="{ident}" cx="{num(cx)}" cy="{num(cy)}" r="{num(r)}" '
                f'gradientUnits="userSpaceOnUse">{s}</radialGradient>')

    def emblem(d, n, shape, share=EMBLEM, room=None):
        x, y, s, _ = box(n, room)
        dx = -s * 0.035 if shape == "file" else 0
        return place(d, n, n / 2 + dx, n / 2 - dx, n * share * (s / (n * 0.89)))

    def fx(fid, n, body, prims, pad=0.25):
        """The body drawn through a filter whose region is the cell plus a margin."""
        return (f'<filter id="{fid}" filterUnits="userSpaceOnUse" x="{num(-n * pad)}" y="{num(-n * pad)}" '
                f'width="{num(n * (1 + 2 * pad))}" height="{num(n * (1 + 2 * pad))}" '
                f'color-interpolation-filters="sRGB">{prims}</filter>', f'<g filter="url(#{fid})">{body}</g>')

    def drop(fid, body, n, dy, sd, opacity, color="#000000", dx=0.0):
        return fx(fid, n, body, f'<feDropShadow dx="{num(dx)}" dy="{num(dy)}" stdDeviation="{num(sd)}" '
                                f'flood-color="{color}" flood-opacity="{num(opacity)}"/>')

    def frame(n, i, shape, inner, flap="#FFFFFF", led="#FFFFFF", shadow=0.35, room=None, ratio=0.24):
        """The tile's content kept inside its outline (a file's with its corner cut off), the
        file's folded corner, the drive's light, and a soft shadow under the whole from 32 px."""
        x, y, s, r = box(n, room, ratio)
        defs = f'<clipPath id="cft{i}"><path d="{rounded(x, y, s, s, r)}"/></clipPath>'
        body = inner
        extra = ""
        if shape == "file":
            f = s * 0.30
            if n <= 24:
                f = max(4, round(f))
            fx_, fy = x + s - f, y + f
            defs += (f'<clipPath id="cfk{i}"><path d="M{num(x - 1)},{num(y - 1)} H{num(fx_ - 1)} L{num(x + s + 1)},{num(fy + 1)} '
                     f'V{num(y + s + 1)} H{num(x - 1)} Z"/></clipPath>')
            body = f'<g clip-path="url(#cfk{i})">{body}</g>'
            rr = f * 0.22
            fp = (f'<path d="M{num(fx_)},{num(y)} L{num(x + s)},{num(fy)} H{num(fx_ + rr)} '
                  f'Q{num(fx_)},{num(fy)} {num(fx_)},{num(fy - rr)} Z" fill="{flap}"/>')
            if n >= 32:
                fd, fp = drop(f"cff{i}", fp, n, n / 96, n / 96, 0.40, dx=-n / 96)
                defs += fd
            extra += fp
        if shape == "drive":
            lx, ly = x + s - s * 0.15, y + s - s * 0.15
            if n <= 24:
                lx, ly = round(lx), round(ly)
                extra += f'<rect x="{lx - 2}" y="{ly - 2}" width="2" height="2" fill="{led}"/>'
            else:
                lr = s * 0.04
                defs += radial(f"cfl{i}", lx, ly, lr * 3.2, ((0, led, 0.65), (1, led, 0)))
                extra += (f'<circle cx="{num(lx)}" cy="{num(ly)}" r="{num(lr * 3.2)}" fill="url(#cfl{i})"/>'
                          f'<circle cx="{num(lx)}" cy="{num(ly)}" r="{num(lr)}" fill="{led}"/>')
        body = f'<g clip-path="url(#cft{i})">{body}</g>' + extra
        if n >= 32 and shadow:
            dy, sd = tile_shadow(n)
            fd, body = drop(f"cfs{i}", body, n, dy, sd, shadow)
            defs += fd
        return defs, body

    def fill_rect(n, fill, extra=""):
        return f'<rect x="-1" y="-1" width="{n + 2}" height="{n + 2}" fill="{fill}"{extra}/>'

    def border(n, color, w, room=None, ratio=0.24):
        x, y, s, r = box(n, room, ratio)
        return f'<path d="{rounded(x + w / 2, y + w / 2, s - w, s - w, max(0.5, r - w / 2))}" fill="none" stroke="{color}" stroke-width="{num(w)}"/>'

    def grown(d, n, key, color, w, soft=False):
        """The emblem in a color, grown by w all around; soft rounds the grown outline."""
        de, be = paint_mono(d, n, key, color)
        prims = f'<feMorphology in="SourceGraphic" operator="dilate" radius="{num(w)}"/>'
        if soft:
            prims += (f'<feGaussianBlur stdDeviation="{num(w * 0.45)}"/>'
                      f'<feComponentTransfer><feFuncA type="linear" slope="20" intercept="-9.5"/></feComponentTransfer>')
        fd, be = fx(f"cdw{key}", n, be, prims)
        return de + fd, be

    def bevel(fid, n, body, o, b, light, dark):
        """Raised: a light rim inside the shape at the top left, a dark one at the bottom right."""
        return fx(fid, n, body,
                  f'<feOffset in="SourceAlpha" dx="{num(o)}" dy="{num(o)}"/><feGaussianBlur stdDeviation="{num(b)}" result="sh"/>'
                  f'<feComposite in="SourceAlpha" in2="sh" operator="out" result="rim"/>'
                  f'<feFlood flood-color="#FFFFFF" flood-opacity="{num(light)}"/><feComposite in2="rim" operator="in" result="lt"/>'
                  f'<feOffset in="SourceAlpha" dx="{num(-o)}" dy="{num(-o)}"/><feGaussianBlur stdDeviation="{num(b)}" result="sh2"/>'
                  f'<feComposite in="SourceAlpha" in2="sh2" operator="out" result="rim2"/>'
                  f'<feFlood flood-color="#000000" flood-opacity="{num(dark)}"/><feComposite in2="rim2" operator="in" result="dk"/>'
                  f'<feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="dk"/><feMergeNode in="lt"/></feMerge>'
                  f'<feComposite in2="SourceAlpha" operator="in"/>')

    def wobble(fid, n, body, freq, scale, seed):
        """Edges that wander: the body displaced by generated noise."""
        return fx(fid, n, body, f'<feTurbulence type="fractalNoise" baseFrequency="{num(freq)}" numOctaves="2" seed="{seed}" result="t"/>'
                                f'<feDisplacementMap in="SourceGraphic" in2="t" scale="{num(scale)}" xChannelSelector="R" yChannelSelector="G"/>')

    def noise(fid, n, freq, octaves, seed, alpha_row, color="#FFFFFF"):
        """A filter painting generated noise in a color: alpha_row maps the noise to opacity."""
        r, g, b = (num(v) for v in hex_rgb(color))
        return (f'<filter id="{fid}" x="0" y="0" width="100%" height="100%" color-interpolation-filters="sRGB">'
                f'<feTurbulence type="fractalNoise" baseFrequency="{num(freq)}" numOctaves="{octaves}" seed="{seed}"/>'
                f'<feColorMatrix type="matrix" values="0 0 0 0 {r}  0 0 0 0 {g}  0 0 0 0 {b}  {alpha_row}"/></filter>',
                f'<rect width="{n}" height="{n}" filter="url(#{fid})"/>')

    def smear(ux, uy, length, unit):
        """Filter primitives sweeping the source's alpha along (ux, uy) over `length`: the union of
        its copies, built by doubling. Returns (primitives, name of the result)."""
        prims, cur, step, total, k = "", "SourceAlpha", unit, 0.0, 0
        while total < length:
            prims += (f'<feOffset in="{cur}" dx="{num(ux * step)}" dy="{num(uy * step)}" result="o{k}"/>'
                      f'<feMerge result="m{k}"><feMergeNode in="{cur}"/><feMergeNode in="o{k}"/></feMerge>')
            cur, total, step, k = f"m{k}", total + step, step * 2, k + 1
        return prims, cur

    def seed_of(d):
        return sum(ord(ch) * (k + 1) for k, ch in enumerate(d.get("icon", "x")))

    def hue_of(c):
        return oklch(c)[2]

    def center(d):
        x0, y0, x1, y1 = pixel_box(d)
        return (x0 + x1) / 2, (y0 + y1) / 2

    # ── artdeco ───────────────────────────────────────────────────────────

    def style_artdeco(n, c, d, i, shape="folder"):
        """Art deco: a lacquer tile in a night tone of the color, a sunburst fanning out from its
        base, a double gold frame, the emblem in bevelled gold."""
        ratio = 0.13
        x, y, s, r = box(n, ratio=ratio)
        d = emblem(d, n, shape, 0.50)
        H = hue_of(c)
        gold = ("#FFF1B8", "#E2B450", "#9A6E1E")
        if n <= 24:
            de, be = paint_mono(d, n, i, "#EDCB70")
            inner = fill_rect(n, from_oklch(0.21, 0.07, H)) + be + border(n, "#B8913A", 1, ratio=ratio)
            fd, fb = frame(n, i, shape, inner, gold[1], gold[0], 0, ratio=ratio)
            return de + fd, fb
        defs = grad(f"cdg{i}", 0, y, 0, y + s, ((0, from_oklch(0.25, 0.08, H), None), (1, from_oklch(0.14, 0.05, H), None)))
        defs += grad(f"cdq{i}", x, y, x + s, y + s, ((0, gold[0], None), (0.5, gold[1], None), (1, gold[2], None)))
        inner = fill_rect(n, f"url(#cdg{i})")
        ox, oy, R, count = n / 2, y + s * 1.04, s * 1.6, 16 if n >= 64 else 10
        wedges = lines = ""
        for k in range(count + 1):
            a0, a1 = math.pi + math.pi * k / count, math.pi + math.pi * (k + 1) / count
            if k % 2 == 0 and k < count:
                wedges += (f'<path d="M{num(ox)},{num(oy)} L{num(ox + R * math.cos(a0))},{num(oy + R * math.sin(a0))} '
                           f'L{num(ox + R * math.cos(a1))},{num(oy + R * math.sin(a1))} Z"/>')
            lines += f'<path d="M{num(ox)},{num(oy)} L{num(ox + R * math.cos(a0))},{num(oy + R * math.sin(a0))}"/>'
        inner += f'<g fill="{from_oklch(0.36, 0.11, H)}" opacity="0.85">{wedges}</g>'
        e = max(1.0, n / 80)
        if n >= 64:
            inner += f'<g fill="none" stroke="url(#cdq{i})" stroke-opacity="0.6" stroke-width="{num(e * 0.5)}">{lines}</g>'
        inner += border(n, f"url(#cdq{i})", e * 1.7, ratio=ratio)
        g = e * 3.6
        if n >= 48:
            inner += (f'<path d="{rounded(x + g, y + g, s - 2 * g, s - 2 * g, max(0.5, r - g))}" fill="none" '
                      f'stroke="url(#cdq{i})" stroke-width="{num(e * 0.7)}"/>')
        if n >= 64:
            q = e * 2.4
            for px, py in ((n / 2, y + g), (n / 2, y + s - g), (x + g, n / 2), (x + s - g, n / 2)):
                inner += f'<path d="M{num(px)},{num(py - q)} L{num(px + q)},{num(py)} L{num(px)},{num(py + q)} L{num(px - q)},{num(py)} Z" fill="url(#cdq{i})"/>'
        dk, bk = grown(d, n, f"{i}k", from_oklch(0.14, 0.05, H), n * 0.03, soft=True)
        x0, y0, x1, y1 = pixel_box(d)
        defs += grad(f"cdo{i}", 0, y0, 0, y1, ((0, gold[0], None), (0.5, gold[1], None), (1, "#B0812A", None)))
        de, be = paint_mono(d, n, i, f"url(#cdo{i})")
        fe, be = bevel(f"cde{i}", n, be, max(0.5, n * 0.008), max(0.4, n * 0.006), 0.75, 0.45)
        fs, be = drop(f"cdz{i}", be, n, n * 0.014, n * 0.016, 0.55)
        inner += bk + be
        fd, fb = frame(n, i, shape, inner, gold[1], gold[0], 0.40, ratio=ratio)
        return defs + dk + de + fe + fs + fd, fb

    # ── longshadow ────────────────────────────────────────────────────────

    def style_longshadow(n, c, d, i, shape="folder"):
        """Flat design with a long shadow: a flat tile of the color, the white emblem casting a
        long shadow at 45 degrees towards the bottom right, down to the tile's edge."""
        x, y, s, r = box(n)
        d = emblem(d, n, shape, 0.50)
        face, dark = tone(c, L=0.64, chroma=1.2), tone(c, L=0.46, chroma=1.15)
        ds, bs = paint_mono(d, n, f"{i}s", "#FFFFFF")
        sm, cur = smear(1, 1, n * 0.9, 1 if n <= 24 else 0.5)
        fs, bs = fx(f"cdl{i}", n, bs, sm + f'<feFlood flood-color="{dark}"/><feComposite in2="{cur}" operator="in"/>')
        de, be = paint_mono(d, n, i, "#FFFFFF")
        defs = ds + fs + de
        if n >= 32:
            cx, cy = center(d)
            defs += grad(f"cdg{i}", cx, cy, x + s, y + s, ((0, "#FFFFFF", None), (1, "#595959", None)))
            defs += (f'<mask id="cdm{i}" maskUnits="userSpaceOnUse" x="0" y="0" width="{n}" height="{n}">'
                     f'<rect width="{n}" height="{n}" fill="url(#cdg{i})"/></mask>')
            bs = f'<g mask="url(#cdm{i})">{bs}</g>'
        inner = fill_rect(n, face) + bs + be
        fd, fb = frame(n, i, shape, inner, tone(c, L=0.84, chroma=0.6), "#FFFFFF", 0.30)
        return defs + fd, fb

    # ── linocut ───────────────────────────────────────────────────────────

    def style_linocut(n, c, d, i, shape="folder"):
        """A linocut print: a block inked in the color on cream paper, the emblem printed in black
        inside a halo carved out around it, gouge marks radiating from the halo, ragged inked
        edges and specks where the ink did not take."""
        x, y, s, r = box(n)
        d = emblem(d, n, shape, 0.50)
        paper, black = "#F3ECDB", "#1B1815"
        ink = tone(c, L=0.50, chroma=1.3)
        if n <= 24:
            dg, bg = grown(d, n, f"{i}g", paper, 1)
            de, be = paint_mono(d, n, i, black)
            fd, fb = frame(n, i, shape, fill_rect(n, ink) + bg + be, paper, paper, 0)
            return dg + de + fd, fb
        sd, k_ = seed_of(d), 256 / n
        cx, cy = center(d)
        m = s * 0.065
        defs = f'<clipPath id="cdc{i}"><path d="{rounded(x + m, y + m, s - 2 * m, s - 2 * m, s * 0.07)}"/></clipPath>'
        art = f'<path d="{rounded(x + m, y + m, s - 2 * m, s - 2 * m, s * 0.07)}" fill="{ink}"/>'
        rays, count = "", 34 if n >= 64 else 18
        for k in range(count):
            a = 2 * math.pi * (k + 0.7 * _hash(sd, k, 51)) / count
            L = s * (0.30 + 0.17 * _hash(sd, k, 52))
            bw = n * (0.012 + 0.012 * _hash(sd, k, 53))
            px, py = -math.sin(a) * bw, math.cos(a) * bw
            rays += (f'<path d="M{num(cx + px)},{num(cy + py)} L{num(cx + L * math.cos(a))},{num(cy + L * math.sin(a))} '
                     f'L{num(cx - px)},{num(cy - py)} Z"/>')
        art += f'<g clip-path="url(#cdc{i})" fill="{paper}">{rays}</g>'
        dh, bh = grown(d, n, f"{i}h", paper, n * 0.036, soft=True)
        de, be = paint_mono(d, n, i, black)
        o = max(0.6, n * 0.012)
        fe, be = fx(f"cde{i}", n, be,
                    f'<feOffset in="SourceAlpha" dx="{num(o)}" dy="{num(o)}" result="sh"/>'
                    f'<feComposite in="SourceAlpha" in2="sh" operator="out" result="rim"/>'
                    f'<feFlood flood-color="{paper}"/><feComposite in2="rim" operator="in" result="cut"/>'
                    f'<feMorphology in="SourceAlpha" operator="erode" radius="{num(o * 0.9)}" result="core"/>'
                    f'<feComposite in="cut" in2="core" operator="in" result="line"/>'
                    f'<feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="line"/></feMerge>')
        art += bh + be
        fw, art = wobble(f"cdp{i}", n, art, 0.045 * k_, n * 0.014, sd % 97)
        fn, specks = noise(f"cdn{i}", n, 0.75 * min(1.0, k_ / 2), 2, sd % 89, "0 0 0 2.4 -1.5", paper)
        inner = fill_rect(n, paper) + art + (specks if n >= 48 else "")
        fd, fb = frame(n, i, shape, inner, "#FFFFFF", ink, 0.30)
        return defs + dh + de + fe + fw + fn + fd, fb

    # ── ukiyo ─────────────────────────────────────────────────────────────

    def style_ukiyo(n, c, d, i, shape="folder"):
        """A Japanese woodblock print: cream paper, a sky graded in the color from the top, a
        vermilion sun behind the emblem, rows of waves in a deep tone of the color at the bottom,
        the emblem in dark ink, a small red seal in a corner."""
        x, y, s, r = box(n)
        d = emblem(d, n, shape, 0.50)
        paper, sumi, sun = "#F2E7CF", "#1D2230", "#D7402B"
        wave, sky = tone(c, L=0.42, chroma=1.1), tone(c, L=0.64, chroma=1.0)
        if n <= 24:
            de, be = paint_mono(d, n, i, sumi)
            band = max(2, round(n * 0.14))   # the sun shrinks to the seal: behind the emblem it would dim it
            q = 2 if n <= 16 else 3
            inner = (fill_rect(n, paper) + f'<rect x="0" y="{num(y + s - band)}" width="{n}" height="{band}" fill="{wave}"/>'
                     + f'<rect x="{x + 1}" y="{y + 1}" width="{q}" height="{q}" fill="{sun}"/>' + be)
            fd, fb = frame(n, i, shape, inner, "#FFFFFF", sun, 0)
            return de + fd, fb
        defs = grad(f"cdg{i}", 0, y, 0, y + s * 0.42, ((0, sky, 0.9), (1, sky, 0)))
        inner = fill_rect(n, paper) + fill_rect(n, f"url(#cdg{i})")
        inner += f'<circle cx="{num(n / 2)}" cy="{num(y + s * 0.46)}" r="{num(s * 0.33)}" fill="{sun}"/>'
        R = s / (7 if n >= 64 else 5)
        lw = max(0.7, n * 0.008)
        rings = (0.68, 0.36) if n >= 64 else (0.55,)
        waves, j = "", 0
        while y + s * 0.74 + j * R * 0.5 - R < y + s:
            yy = y + s * 0.74 + j * R * 0.5
            cxk = x - R + (j % 2) * R
            while cxk < x + s + R:
                waves += f'<circle cx="{num(cxk)}" cy="{num(yy)}" r="{num(R)}" fill="{wave}"/>'
                waves += "".join(f'<circle cx="{num(cxk)}" cy="{num(yy)}" r="{num(R * q)}" fill="none"/>' for q in rings)
                cxk += 2 * R
            j += 1
        inner += f'<g stroke="{paper}" stroke-width="{num(lw)}">{waves}</g>'
        dk, bk = grown(d, n, f"{i}k", paper, n * 0.024, soft=True)
        de, be = paint_mono(d, n, i, sumi)
        inner += bk + be
        defs += dk + de
        if n >= 64:
            q = s * 0.105
            sx, sy = x + s * 0.075, y + s * 0.075
            inner += (f'<rect x="{num(sx)}" y="{num(sy)}" width="{num(q)}" height="{num(q)}" rx="{num(q * 0.14)}" fill="{sun}"/>'
                      f'<path d="M{num(sx + q * 0.28)},{num(sy + q * 0.26)} H{num(sx + q * 0.72)} M{num(sx + q * 0.5)},{num(sy + q * 0.26)} '
                      f'V{num(sy + q * 0.76)} M{num(sx + q * 0.28)},{num(sy + q * 0.52)} H{num(sx + q * 0.72)}" '
                      f'fill="none" stroke="{paper}" stroke-width="{num(q * 0.11)}"/>')
            fn, grain = noise(f"cdn{i}", n, 0.6 * min(1.0, 256 / n / 2), 2, seed_of(d) % 89, "0 0 0 0.20 -0.07", "#5A4630")
            defs += fn
            inner += grain
        inner += border(n, rgba(sumi, 0.55), max(1.0, n / 110))
        fd, fb = frame(n, i, shape, inner, "#FFFFFF", sun, 0.30)
        return defs + fd, fb

    # ── stamp ─────────────────────────────────────────────────────────────

    def style_stamp(n, c, d, i, shape="folder"):
        """A postage stamp: cream paper with perforated edges, a panel printed in the color with
        fine engraved lines, the emblem left in paper, a postmark across the top left corner."""
        room, ratio = None, 0.03
        x, y, s, r = box(n, room, ratio)
        d = emblem(d, n, shape, 0.46, room)
        paper = "#F4EFE2"
        ink = tone(c, L=0.47, chroma=1.2)
        if n <= 24:
            m = 1 if n <= 20 else 2
            de, be = paint_mono(d, n, i, paper)
            inner = (fill_rect(n, paper) + f'<rect x="{num(x + m)}" y="{num(y + m)}" width="{num(s - 2 * m)}" '
                     f'height="{num(s - 2 * m)}" fill="{ink}"/>' + be)
            fd, fb = frame(n, i, shape, inner, "#FFFFFF", ink, 0, room=room, ratio=ratio)
            return de + fd, fb
        count = 11 if n >= 64 else 7
        p = s / count
        holes = ""
        for k in range(count):
            t = p * (k + 0.5)
            for hx, hy in ((x + t, y), (x + t, y + s), (x, y + t), (x + s, y + t)):
                holes += f'<circle cx="{num(hx)}" cy="{num(hy)}" r="{num(p * 0.30)}"/>'
        defs = (f'<mask id="cdm{i}" maskUnits="userSpaceOnUse" x="0" y="0" width="{n}" height="{n}">'
                f'<rect width="{n}" height="{n}" fill="#FFFFFF"/><g fill="#000000">{holes}</g></mask>')
        m = s * 0.115
        art = fill_rect(n, paper)
        art += f'<rect x="{num(x + m)}" y="{num(y + m)}" width="{num(s - 2 * m)}" height="{num(s - 2 * m)}" fill="{ink}"/>'
        e = max(1.0, n / 100)
        if n >= 64:
            dp = max(1.6, n / 64)
            defs += (f'<pattern id="cdp{i}" patternUnits="userSpaceOnUse" width="{n}" height="{num(dp)}">'
                     f'<rect width="{n}" height="{num(dp * 0.45)}" fill="{tone(c, L=0.60, chroma=1.1)}"/></pattern>')
            art += f'<rect x="{num(x + m)}" y="{num(y + m)}" width="{num(s - 2 * m)}" height="{num(s - 2 * m)}" fill="url(#cdp{i})"/>'
        g = m + e * 2.2
        art += (f'<rect x="{num(x + g)}" y="{num(y + g)}" width="{num(s - 2 * g)}" height="{num(s - 2 * g)}" fill="none" '
                f'stroke="{paper}" stroke-width="{num(e)}"/>')
        dk, bk = grown(d, n, f"{i}k", ink, n * 0.022, soft=True)
        de, be = paint_mono(d, n, i, paper)
        fe, be = drop(f"cde{i}", be, n, n * 0.008, n * 0.008, 0.35)
        art += bk + be
        defs += dk + de + fe
        if n >= 64:
            mark = "#26231F"
            px, py = x + s * 0.20, y + s * 0.20
            post = (f'<circle cx="{num(px)}" cy="{num(py)}" r="{num(s * 0.17)}"/>'
                    f'<circle cx="{num(px)}" cy="{num(py)}" r="{num(s * 0.125)}"/>')
            for j in range(4):
                wy = y + s * (0.085 + 0.05 * j)
                pts = " ".join(f"{num(x + s * (0.38 + 0.6 * t / 30))},{num(wy + s * 0.012 * math.sin(t * 0.9))}" for t in range(31))
                post += f'<polyline points="{pts}"/>'
            art += f'<g fill="none" stroke="{mark}" stroke-opacity="0.55" stroke-width="{num(e * 1.3)}">{post}</g>'
        inner = f'<g mask="url(#cdm{i})">{art}</g>'
        fd, fb = frame(n, i, shape, inner, "#FFFFFF", ink, 0.35, room=room, ratio=ratio)
        return defs + fd, fb

    return {
        "artdeco": ("art deco lacquer: sunburst, double gold frame, bevelled gold emblem", style_artdeco),
        "longshadow": ("flat tile of the color, white emblem casting a long 45-degree shadow", style_longshadow),
        "linocut": ("linocut print: block inked in the color, black emblem in a carved halo, gouge marks", style_linocut),
        "ukiyo": ("Japanese woodblock print: graded sky, vermilion sun, waves of the color, ink emblem", style_ukiyo),
        "stamp": ("postage stamp: perforated paper, engraved panel of the color, postmark", style_stamp),
    }
