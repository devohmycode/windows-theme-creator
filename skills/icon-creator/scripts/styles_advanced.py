"""Textured tiles, Voronoi glass, drawing effects and satin silver on black."""
import math

from style_helpers import _hash, placer

EMBLEM = 0.56               # the emblem's longer side, as a share of the cell

def voronoi(seed, count):
    """Cells of `count` points scattered over the unit square (repeatable for a seed): a list
    of polygons, each a list of (x, y)."""
    pts = []
    cols = max(2, round(math.sqrt(count)))
    for k in range(count):
        gx, gy = k % cols, k // cols
        rows = math.ceil(count / cols)
        pts.append(((gx + 0.15 + 0.7 * _hash(seed, k, 1)) / cols, (gy + 0.15 + 0.7 * _hash(seed, k, 2)) / rows))
    cells = []
    for a, (px, py) in enumerate(pts):
        poly = [(0, 0), (1, 0), (1, 1), (0, 1)]
        for b, (qx, qy) in enumerate(pts):
            if a == b:
                continue
            mx, my, nx, ny = (px + qx) / 2, (py + qy) / 2, qx - px, qy - py
            out = []
            for j in range(len(poly)):
                p1, p2 = poly[j], poly[(j + 1) % len(poly)]
                s1 = (p1[0] - mx) * nx + (p1[1] - my) * ny
                s2 = (p2[0] - mx) * nx + (p2[1] - my) * ny
                if s1 <= 0:
                    out.append(p1)
                if (s1 <= 0) != (s2 <= 0):
                    t = s1 / (s1 - s2)
                    out.append((p1[0] + (p2[0] - p1[0]) * t, p1[1] + (p2[1] - p1[1]) * t))
            poly = out
            if not poly:
                break
        cells.append(poly)
    return cells


def make(ns: dict) -> dict:
    paint_mono, tone, mix, rgba = ns["paint_mono"], ns["tone"], ns["mix"], ns["rgba"]
    filtered, num, pixel_box = ns["filtered"], ns["num"], ns["pixel_box"]
    oklch, from_oklch = ns["oklch"], ns["from_oklch"]
    tile_margin, tile_shadow = ns["tile_margin"], ns["tile_shadow"]
    place = placer(ns)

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

    def mask_of(d, n, key):
        de, _ = paint_mono(d, n, key, "#FFFFFF")
        return de, f"embm{key}"

    def drop(fid, body, n, dy, sd, opacity, color="#000000", dx=0.0):
        return filtered(fid, body, f'<feDropShadow dx="{num(dx)}" dy="{num(dy)}" stdDeviation="{num(sd)}" '
                                   f'flood-color="{color}" flood-opacity="{num(opacity)}"/>', "150%")

    def frame(n, i, shape, inner, flap="#FFFFFF", led="#FFFFFF", shadow=0.35, room=None, outer=None, ratio=0.24):
        """The tile's content kept inside its outline (a file's with its corner cut off), the
        file's folded corner, the drive's light, and a soft shadow under the whole from 32 px.
        outer: a filter to draw the whole through instead of the shadow, (defs maker)."""
        x, y, s, r = box(n, room, ratio)
        defs = f'<clipPath id="avt{i}"><path d="{rounded(x, y, s, s, r)}"/></clipPath>'
        body = inner
        extra = ""
        if shape == "file":
            f = s * 0.30
            if n <= 24:
                f = max(4, round(f))
            fx, fy = x + s - f, y + f
            defs += (f'<clipPath id="avk{i}"><path d="M{num(x - 1)},{num(y - 1)} H{num(fx - 1)} L{num(x + s + 1)},{num(fy + 1)} '
                     f'V{num(y + s + 1)} H{num(x - 1)} Z"/></clipPath>')
            body = f'<g clip-path="url(#avk{i})">{body}</g>'
            rr = f * 0.22
            fp = (f'<path d="M{num(fx)},{num(y)} L{num(x + s)},{num(fy)} H{num(fx + rr)} '
                  f'Q{num(fx)},{num(fy)} {num(fx)},{num(fy - rr)} Z" fill="{flap}"/>')
            if n >= 32:
                fd, fp = drop(f"avf{i}", fp, n, n / 96, n / 96, 0.40, dx=-n / 96)
                defs += fd
            extra += fp
        if shape == "drive":
            lx, ly = x + s - s * 0.15, y + s - s * 0.15
            if n <= 24:
                lx, ly = round(lx), round(ly)
                extra += f'<rect x="{lx - 2}" y="{ly - 2}" width="2" height="2" fill="{led}"/>'
            else:
                lr = s * 0.04
                defs += radial(f"avl{i}", lx, ly, lr * 3.2, ((0, led, 0.65), (1, led, 0)))
                extra += (f'<circle cx="{num(lx)}" cy="{num(ly)}" r="{num(lr * 3.2)}" fill="url(#avl{i})"/>'
                          f'<circle cx="{num(lx)}" cy="{num(ly)}" r="{num(lr)}" fill="{led}"/>')
        body = f'<g clip-path="url(#avt{i})">{body}</g>' + extra
        if outer:
            fd, body = outer(body)
            defs += fd
        elif n >= 32 and shadow:
            dy, sd = tile_shadow(n)
            fd, body = drop(f"avs{i}", body, n, dy, sd, shadow)
            defs += fd
        return defs, body

    def fill_rect(n, fill, extra=""):
        return f'<rect x="-1" y="-1" width="{n + 2}" height="{n + 2}" fill="{fill}"{extra}/>'

    # ── vitrail ───────────────────────────────────────────────────────────

    def style_vitrail(n, c, d, i, shape="folder"):
        """Stained glass: the tile cut into pieces of glass in shades of the color, the emblem in
        pale amber glass, everything held by black lead (the pieces' joints, a ring around the
        emblem and its holes, the tile's border); light coming through, brighter at the center."""
        x, y, s, r = box(n)
        d = emblem(d, n, shape)
        lead = "#1B1917"
        L0, C0, H0 = oklch(tone(c, chroma=1.0))
        amber = from_oklch(0.90, 0.07, 85)
        if n <= 24:
            de, be = paint_mono(d, n, i, amber)
            inner = fill_rect(n, tone(c, L=0.50, chroma=1.15)) + be
            inner += f'<path d="{rounded(x + 0.5, y + 0.5, s - 1, s - 1, r)}" fill="none" stroke="{lead}" stroke-width="1"/>'
            fd, fb = frame(n, i, shape, inner, from_oklch(0.80, 0.06, 85), amber)
            return de + fd, fb
        seed = sum(ord(ch) * (k + 1) for k, ch in enumerate(d.get("icon", "x")))
        cells = voronoi(seed, 14 if n >= 64 else 8)
        w = max(1.0, n * (0.022 if n >= 64 else 0.035))

        def poly_path(p):
            return "M" + " L".join(f"{num(x + u * s)},{num(y + v * s)}" for u, v in p) + " Z"

        glass = emb = leads = ""
        for k, p in enumerate(cells):
            if len(p) < 3:
                continue
            h = _hash(seed, k, 3)
            glass += f'<path d="{poly_path(p)}" fill="{from_oklch(0.40 + 0.20 * h, max(0.06, C0 * 1.1), H0 + (_hash(seed, k, 4) - 0.5) * 34)}"/>'
            emb += f'<path d="{poly_path(p)}" fill="{from_oklch(0.86 + 0.09 * _hash(seed, k, 5), 0.05 + 0.05 * h, 80 + 20 * h)}"/>'
            leads += f'<path d="{poly_path(p)}"/>'
        dm, mid = mask_of(d, n, f"{i}v")
        dl, bl = paint_mono(d, n, f"{i}l", lead)
        fl, bl = filtered(f"avd{i}", bl, f'<feMorphology operator="dilate" radius="{num(w * 0.75)}"/>', "130%")
        defs = dm + dl + fl
        defs += radial(f"avg{i}", n / 2, n * 0.42, s * 0.72, ((0, "#FFFFFF", 0.30), (0.6, "#FFFFFF", 0.05), (1, "#000000", 0.25)))
        inner = glass
        inner += f'<g fill="none" stroke="{lead}" stroke-width="{num(w)}" stroke-linejoin="round">{leads}</g>'
        inner += bl + f'<g mask="url(#{mid})">{emb}</g>'
        if n >= 64:
            defs += (f'<filter id="avn{i}" x="0" y="0" width="100%" height="100%">'
                     f'<feTurbulence type="fractalNoise" baseFrequency="{num(0.05 * 256 / n)}" numOctaves="3" seed="{seed % 97}"/>'
                     f'<feColorMatrix type="matrix" values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0.5 0 0 0 -0.18"/></filter>')
            inner += f'<rect width="{n}" height="{n}" filter="url(#avn{i})"/>'
        inner += fill_rect(n, f"url(#avg{i})")
        inner += f'<path d="{rounded(x + w, y + w, s - 2 * w, s - 2 * w, r - w)}" fill="none" stroke="{lead}" stroke-width="{num(w * 2)}"/>'
        fd, fb = frame(n, i, shape, inner, from_oklch(0.80, 0.06, 85), amber, 0.40)
        return defs + fd, fb

    def style_origami(n, c, d, i, shape="folder"):
        """Folded paper: a sheet folded once along its diagonal (two faces, a crease), the emblem
        folded in the color in four facets meeting at its center, each lit differently (light from
        the top left), lifted off the sheet by a soft shadow."""
        x, y, s, r = box(n)
        d = emblem(d, n, shape)
        paper_hi, paper_lo = "#F7F4EE", "#E6DFD2"
        x0, y0, x1, y1 = pixel_box(d)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        dm, mid = mask_of(d, n, f"{i}o")
        if n <= 24:
            inner = fill_rect(n, paper_hi)
            inner += (f'<g mask="url(#{mid})"><rect width="{n}" height="{n}" fill="{tone(c, L=0.62, chroma=1.1)}"/>'
                      f'<rect x="{num(round(cx))}" y="0" width="{n}" height="{n}" fill="{tone(c, L=0.48, chroma=1.1)}"/></g>')
            inner += f'<path d="{rounded(x + 0.5, y + 0.5, s - 1, s - 1, r)}" fill="none" stroke="#CFC6B6" stroke-width="1"/>'
            fd, fb = frame(n, i, shape, inner, "#FFFFFF", tone(c, L=0.60, chroma=1.2))
            return dm + fd, fb
        inner = fill_rect(n, paper_hi)
        inner += f'<path d="M{num(x + s)},{num(y)} L{num(x)},{num(y + s)} L{num(x + s + 1)},{num(y + s + 1)} Z" fill="{paper_lo}"/>'
        inner += f'<path d="M{num(x + s)},{num(y)} L{num(x)},{num(y + s)}" stroke="#FFFFFF" stroke-opacity="0.8" stroke-width="{num(max(0.6, n / 160))}"/>'
        X0, Y0, X1, Y1 = x0 - n, y0 - n, x1 + n, y1 + n
        facets = ((f"M{num(cx)},{num(cy)} L{num(X0)},{num(Y0)} L{num(X1)},{num(Y0)} Z", 0.74),
                  (f"M{num(cx)},{num(cy)} L{num(X0)},{num(Y0)} L{num(X0)},{num(Y1)} Z", 0.64),
                  (f"M{num(cx)},{num(cy)} L{num(X1)},{num(Y0)} L{num(X1)},{num(Y1)} Z", 0.52),
                  (f"M{num(cx)},{num(cy)} L{num(X0)},{num(Y1)} L{num(X1)},{num(Y1)} Z", 0.44))
        folded = "".join(f'<path d="{p}" fill="{tone(c, L=L, chroma=1.1)}"/>' for p, L in facets)
        folded += (f'<path d="M{num(X0)},{num(Y0)} L{num(X1)},{num(Y1)} M{num(X1)},{num(Y0)} L{num(X0)},{num(Y1)}" '
                   f'stroke="#FFFFFF" stroke-opacity="0.35" stroke-width="{num(max(0.6, n / 128))}"/>')
        fe, emb = drop(f"ave{i}", f'<g mask="url(#{mid})">{folded}</g>', n, n * 0.02, n * 0.018, 0.30, dx=n * 0.008)
        inner += emb
        fd, fb = frame(n, i, shape, inner, "#FFFFFF", tone(c, L=0.62, chroma=1.2), 0.30)
        return dm + fe + fd, fb

    # ── helpers of the art styles ─────────────────────────────────────────

    def ring(d, n, key, color, w):
        """A line of width w around the emblem's outside (and its holes)."""
        de, be = paint_mono(d, n, key, color)
        fd, be = filtered(f"avq{key}", be, f'<feMorphology in="SourceGraphic" operator="dilate" radius="{num(w)}" result="g"/>'
                                           f'<feComposite in="g" in2="SourceGraphic" operator="out"/>', "130%")
        return de + fd, be

    def grown(d, n, key, color, w):
        """The emblem in a color, grown by w all around (an outline drawn under it)."""
        de, be = paint_mono(d, n, key, color)
        fd, be = filtered(f"avw{key}", be, f'<feMorphology in="SourceGraphic" operator="dilate" radius="{num(w)}"/>', "130%")
        return de + fd, be

    def inset(fid, body, o, b, dark, light):
        """Pressed in: a dark rim at the top left inside the shape, a light one at the bottom right."""
        return filtered(fid, body,
                        f'<feOffset in="SourceAlpha" dx="{num(o)}" dy="{num(o)}"/><feGaussianBlur stdDeviation="{num(b)}" result="sh"/>'
                        f'<feComposite in="SourceAlpha" in2="sh" operator="out" result="rim"/>'
                        f'<feFlood flood-color="#000000" flood-opacity="{num(dark)}"/><feComposite in2="rim" operator="in" result="dk"/>'
                        f'<feOffset in="SourceAlpha" dx="{num(-o)}" dy="{num(-o)}"/><feGaussianBlur stdDeviation="{num(b)}" result="sh2"/>'
                        f'<feComposite in="SourceAlpha" in2="sh2" operator="out" result="rim2"/>'
                        f'<feFlood flood-color="#FFFFFF" flood-opacity="{num(light)}"/><feComposite in2="rim2" operator="in" result="lt"/>'
                        f'<feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="dk"/><feMergeNode in="lt"/></feMerge>'
                        f'<feComposite in2="SourceAlpha" operator="in"/>', "130%")

    def noise(fid, n, freq, octaves, seed, alpha_row, kind="fractalNoise"):
        """A filter painting generated noise over its region: alpha_row maps the noise to opacity."""
        return (f'<filter id="{fid}" x="0" y="0" width="100%" height="100%">'
                f'<feTurbulence type="{kind}" baseFrequency="{freq}" numOctaves="{octaves}" seed="{seed}"/>'
                f'<feColorMatrix type="matrix" values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  {alpha_row}"/></filter>')

    def seed_of(d):
        return sum(ord(ch) * (k + 1) for k, ch in enumerate(d.get("icon", "x")))

    def hue_of(c):
        return oklch(c)[2]

    def border(n, color, w, room=None):
        x, y, s, r = box(n, room)
        return f'<path d="{rounded(x + w / 2, y + w / 2, s - w, s - w, max(0.5, r - w / 2))}" fill="none" stroke="{color}" stroke-width="{num(w)}"/>'

    # ── comic ─────────────────────────────────────────────────────────────

    def style_comic(n, c, d, i, shape="folder"):
        """A comic-book panel: a thick black outline, a flat color, a shadow in a dot screen at
        the bottom right, a pale yellow burst behind the emblem, the emblem in the color outlined
        in black."""
        x, y, s, r = box(n)
        d = emblem(d, n, shape, 0.50)
        ink = "#111111"
        flat = tone(c, L=0.66, chroma=1.25)
        if n <= 24:
            de, be = paint_mono(d, n, i, "#FFFFFF")
            inner = fill_rect(n, flat) + be + border(n, ink, 1)
            fd, fb = frame(n, i, shape, inner, "#FFF4B0", "#FFF4B0", 0)
            return de + fd, fb
        w = max(1.0, n * 0.035)
        p = max(2.0, n / 22)
        defs = (f'<pattern id="avp{i}" patternUnits="userSpaceOnUse" width="{num(p)}" height="{num(p)}" patternTransform="rotate(45)">'
                f'<circle cx="{num(p / 2)}" cy="{num(p / 2)}" r="{num(p * 0.28)}" fill="{tone(c, L=0.42, chroma=1.2)}"/></pattern>')
        inner = fill_rect(n, flat)
        inner += f'<path d="M{num(x + s)},{num(y + s * 0.25)} L{num(x + s)},{num(y + s + 1)} L{num(x + s * 0.25)},{num(y + s + 1)} Z" fill="url(#avp{i})"/>'
        cx, cy, k = n / 2, n / 2, 16
        R1, R2 = s * 0.43, s * 0.33
        pts = " ".join(f"{num(cx + (R1 if j % 2 == 0 else R2) * math.cos(math.pi * j / k - math.pi / 2))},"
                       f"{num(cy + (R1 if j % 2 == 0 else R2) * math.sin(math.pi * j / k - math.pi / 2))}" for j in range(2 * k))
        inner += f'<polygon points="{pts}" fill="#FFF4B0" stroke="{ink}" stroke-width="{num(w * 0.6)}" stroke-linejoin="round"/>'
        dg, bg = grown(d, n, f"{i}g", ink, w * 0.55)
        de, be = paint_mono(d, n, i, tone(c, L=0.55, chroma=1.25))
        inner += bg + be + border(n, ink, w)
        fd, fb = frame(n, i, shape, inner, "#FFF4B0", "#FFF4B0", 0.30)
        return defs + dg + de + fd, fb

    # ── carbon ────────────────────────────────────────────────────────
    def style_carbon(n, c, d, i, shape="folder"):
        """Woven carbon fiber, a rim of the color, the emblem in brushed aluminium."""
        x, y, s, r = box(n)
        d = emblem(d, n, shape)
        rim = tone(c, L=0.62, chroma=1.3)
        metal = grad(f"avo{i}", 0, 0, 0, n, ((0, "#F4F5F7", None), (0.48, "#B9BEC6", None), (0.52, "#A3A9B2", None), (1, "#E2E5EA", None)))
        if n <= 24:
            de, be = paint_mono(d, n, i, "#D9DCE1")
            inner = fill_rect(n, "#1E1F23") + be + border(n, rim, 1)
            fd, fb = frame(n, i, shape, inner, "#5A5D64", rim, 0)
            return de + fd, fb
        defs = metal
        inner = fill_rect(n, "#18191C")
        if n >= 48:
            w = n / 16 if n >= 96 else n / 12
            h = w / 2
            defs += (grad(f"avh{i}", 0, 0, 0, h, ((0, "#34363C", None), (1, "#121316", None)))
                     + grad(f"avv{i}", 0, 0, h, 0, ((0, "#2C2E33", None), (1, "#0F1012", None))))
            defs = defs.replace(f'id="avh{i}" x1="0" y1="0" x2="0" y2="{num(h)}" gradientUnits="userSpaceOnUse"',
                                f'id="avh{i}" x1="0" y1="0" x2="0" y2="1"')
            defs = defs.replace(f'id="avv{i}" x1="0" y1="0" x2="{num(h)}" y2="0" gradientUnits="userSpaceOnUse"',
                                f'id="avv{i}" x1="0" y1="0" x2="1" y2="0"')
            defs += (f'<pattern id="avp{i}" patternUnits="userSpaceOnUse" width="{num(w)}" height="{num(w)}" patternTransform="rotate(45)">'
                     f'<rect width="{num(h)}" height="{num(h)}" fill="url(#avh{i})"/><rect x="{num(h)}" width="{num(h)}" height="{num(h)}" fill="url(#avv{i})"/>'
                     f'<rect y="{num(h)}" width="{num(h)}" height="{num(h)}" fill="url(#avv{i})"/><rect x="{num(h)}" y="{num(h)}" width="{num(h)}" height="{num(h)}" fill="url(#avh{i})"/>'
                     f'</pattern>')
            inner += fill_rect(n, f"url(#avp{i})")
        defs += grad(f"avs{i}", x, y, x + s, y + s, ((0, "#FFFFFF", 0.16), (0.45, "#FFFFFF", 0.02), (0.55, "#FFFFFF", 0.0), (1, "#FFFFFF", 0.08)))
        inner += fill_rect(n, f"url(#avs{i})")
        de, be = paint_mono(d, n, i, f"url(#avo{i})")
        if n >= 64:
            defs += (f'<pattern id="avl{i}" patternUnits="userSpaceOnUse" width="{n}" height="{num(max(1.5, n / 85))}">'
                     f'<rect width="{n}" height="{num(max(0.5, n / 300))}" fill="#000000" opacity="0.10"/></pattern>')
            dm, mid = mask_of(d, n, f"{i}b")
            defs += dm
            be += f'<g mask="url(#{mid})"><rect width="{n}" height="{n}" fill="url(#avl{i})"/></g>'
        fe, be = drop(f"ave{i}", be, n, n * 0.015, n * 0.015, 0.6)
        inner += be + border(n, rim, max(1.0, n * 0.022))
        fd, fb = frame(n, i, shape, inner, "#6A6D75", rim, 0.40)
        return defs + de + fe + fd, fb

    # ── glitch ────────────────────────────────────────────────────────────

    def style_glitch(n, c, d, i, shape="folder"):
        """Cyberpunk glitch: a near-black tile with scanlines, the emblem in a neon tone of the
        color split into cyan and magenta channels, a few horizontal slices shifted aside."""
        x, y, s, r = box(n)
        d = emblem(d, n, shape)
        H = hue_of(c)
        base = from_oklch(0.15, 0.03, H)
        neon = tone(c, L=0.80, chroma=1.5)
        if n <= 24:
            de, be = paint_mono(d, n, i, neon)
            fd, fb = frame(n, i, shape, fill_rect(n, base) + be + border(n, from_oklch(0.35, 0.10, H), 1), "#FF2BD6", "#00F0FF", 0)
            return de + fd, fb
        sd = seed_of(d)
        o = max(0.8, n * 0.018)
        dc, bc = paint_mono(d, n, f"{i}c", "#00E5FF")
        dm, bm = paint_mono(d, n, f"{i}m", "#FF2BD6")
        de, be = paint_mono(d, n, i, neon, glow=(neon, 0.5))
        defs = dc + dm + de
        x0, y0, x1, y1 = pixel_box(d)
        bands, k = "", 6
        main = ""
        for j in range(k):
            by0, by1 = y0 + (y1 - y0) * j / k, y0 + (y1 - y0) * (j + 1) / k
            shift = (_hash(sd, j, 11) - 0.5) * n * 0.08 if _hash(sd, j, 12) > 0.6 else 0
            defs += f'<clipPath id="avc{i}_{j}"><rect x="0" y="{num(by0 - (0.5 if j == 0 else 0))}" width="{n}" height="{num(by1 - by0 + (1 if j in (0, k - 1) else 0))}"/></clipPath>'
            main += f'<g clip-path="url(#avc{i}_{j})"><g transform="translate({num(shift)} 0)">{be}</g></g>'
        inner = fill_rect(n, base)
        defs += radial(f"avg{i}", n / 2, n / 2, s * 0.7, ((0, neon, 0.18), (1, neon, 0)))
        inner += fill_rect(n, f"url(#avg{i})")
        inner += (f'<g style="mix-blend-mode:screen"><g transform="translate({num(-o)} 0)" opacity="0.85">{bc}</g>'
                  f'<g transform="translate({num(o)} {num(o * 0.3)})" opacity="0.85">{bm}</g></g>' + main)
        if n >= 48:
            p = max(2.0, n / 64)
            defs += (f'<pattern id="avs{i}" patternUnits="userSpaceOnUse" width="{n}" height="{num(p * 1.5)}">'
                     f'<rect width="{n}" height="{num(p * 0.5)}" fill="#000000" opacity="0.30"/></pattern>')
            inner += fill_rect(n, f"url(#avs{i})")
        inner += border(n, from_oklch(0.40, 0.12, H), max(1.0, n / 96))
        fd, fb = frame(n, i, shape, inner, "#FF2BD6", "#00F0FF", 0.40)
        return defs + fd, fb

    # ── sketch ────────────────────────────────────────────────────────────

    def style_sketch(n, c, d, i, shape="folder"):
        """A pencil sketch on paper: the emblem's outline drawn twice with a slightly trembling
        line, hatched in pencil over a light wash of the color laid a little off."""
        x, y, s, r = box(n)
        d = emblem(d, n, shape)
        paper, lead = "#FAF8F2", "#33343A"
        if n <= 24:
            de, be = paint_mono(d, n, i, tone(c, L=0.45, chroma=1.0))
            fd, fb = frame(n, i, shape, fill_rect(n, paper) + be + border(n, "#8C8A84", 1), "#FFFFFF", tone(c, L=0.55), 0)
            return de + fd, fb
        sd = seed_of(d) % 97
        k = 256 / n
        w = max(0.6, n * 0.008)
        wob = (f'<feTurbulence type="fractalNoise" baseFrequency="{num(0.04 * k)}" numOctaves="2" seed="{sd}" result="t"/>'
               f'<feDisplacementMap in="SourceGraphic" in2="t" scale="{num(n * 0.014)}" xChannelSelector="R" yChannelSelector="G"/>')
        dw, bw = paint_mono(d, n, f"{i}w", tone(c, L=0.78, chroma=0.9))
        fw, bw = filtered(f"avw{i}", f'<g transform="translate({num(n * 0.02)} {num(n * 0.015)})">{bw}</g>', wob, "120%")
        p = max(2.0, n / 40)
        defs = dw + fw + (f'<pattern id="avh{i}" patternUnits="userSpaceOnUse" width="{num(p)}" height="{num(p)}" patternTransform="rotate(-40)">'
                          f'<rect width="{num(p)}" height="{num(w * 0.7)}" fill="{lead}" opacity="0.55"/></pattern>')
        dm, mid = mask_of(d, n, f"{i}h")
        defs += dm
        hatch = f'<g mask="url(#{mid})"><rect width="{n}" height="{n}" fill="url(#avh{i})"/></g>'
        d1, r1 = ring(d, n, f"{i}a", lead, w)
        d2, r2 = ring(d, n, f"{i}b", lead, w * 0.6)
        f1, r1 = filtered(f"avx{i}", r1, wob, "120%")
        f2, r2 = filtered(f"avy{i}", f'<g transform="translate({num(n * 0.006)} {num(-n * 0.005)})" opacity="0.7">{r2}</g>',
                          wob.replace(f'seed="{sd}"', f'seed="{sd + 9}"'), "120%")
        defs += d1 + d2 + f1 + f2 + noise(f"avn{i}", n, num(0.6 * min(1.0, k / 2)), 2, sd + 4, "0 0 0 0.10 -0.03")
        inner = fill_rect(n, paper) + f'<rect width="{n}" height="{n}" filter="url(#avn{i})"/>' + bw + hatch + r1 + r2
        fb_, bb = filtered(f"avz{i}", border(n, "#7E7C76", max(0.8, n * 0.007)), wob.replace(f'seed="{sd}"', f'seed="{sd + 2}"'), "120%")
        defs += fb_
        inner += bb
        fd, fb = frame(n, i, shape, inner, "#FFFFFF", tone(c, L=0.55, chroma=1.2), 0.25)
        return defs + fd, fb

    # ── pcb ───────────────────────────────────────────────────────────────

    def style_pcb(n, c, d, i, shape="folder"):
        """A printed circuit board: solder mask in a deep tone of the color, a few traces ending in
        pads and vias, the emblem as a gold (ENIG) copper pour framed by a white silkscreen line."""
        # A second vector pass can encode coverage for Vernis. Use the same geometry, including
        # the emblem clearance and clipped file corner, at every size and palette.
        materials = d.get("material_map", False)
        x, y, s, r = box(n)
        d = emblem(d, n, shape, 0.52)
        mask_c = "#000" if materials else tone(c, L=0.38, chroma=0.85)
        gold = ("#F2D27A", "#C9963A")
        defs = "" if materials else grad(f"avo{i}", 0, 0, n, n, ((0, gold[0], None), (1, gold[1], None)))
        flap = "#000" if materials else tone(c, L=0.55, chroma=0.8)
        light = "#000" if materials else "#7CFF6B"
        if n <= 24:
            de, be = paint_mono(d, n, i, "#00F" if materials else gold[0])
            fd, fb = frame(n, i, shape, fill_rect(n, mask_c) + be, flap, light, 0)
            return defs + de + fd, fb
        sd = seed_of(d)
        trace = "#F00" if materials else tone(c, L=0.46, chroma=0.9)
        pad = "#0F0" if materials else f"url(#avo{i})"
        hole = "#000" if materials else "#151515"
        tw = max(1.0, n * 0.024)
        inner = fill_rect(n, mask_c)
        traces, pads = "", ""
        for k in range(7):
            side = k % 4
            t = 0.15 + 0.7 * _hash(sd, k, 21)
            L1 = s * (0.12 + 0.14 * _hash(sd, k, 22))
            L2 = s * (0.10 + 0.12 * _hash(sd, k, 23))
            if side == 0:
                p0, dx, dy = (x + s * t, y), (0, 1), (1 if _hash(sd, k, 24) > 0.5 else -1)
            elif side == 1:
                p0, dx, dy = (x + s, y + s * t), (-1, 0), (1 if _hash(sd, k, 24) > 0.5 else -1)
            elif side == 2:
                p0, dx, dy = (x + s * t, y + s), (0, -1), (1 if _hash(sd, k, 24) > 0.5 else -1)
            else:
                p0, dx, dy = (x, y + s * t), (1, 0), (1 if _hash(sd, k, 24) > 0.5 else -1)
            p1 = (p0[0] + dx[0] * L1, p0[1] + dx[1] * L1)
            diag = (dx[0] - dx[1] * dy, dx[1] + dx[0] * dy)
            p2 = (p1[0] + diag[0] * L2 * 0.7, p1[1] + diag[1] * L2 * 0.7)
            traces += f'<path d="M{num(p0[0])},{num(p0[1])} L{num(p1[0])},{num(p1[1])} L{num(p2[0])},{num(p2[1])}"/>'
            pads += (f'<circle cx="{num(p2[0])}" cy="{num(p2[1])}" r="{num(tw * 1.3)}" fill="{pad}"/>'
                     f'<circle cx="{num(p2[0])}" cy="{num(p2[1])}" r="{num(tw * 0.5)}" fill="{hole}"/>')
        inner += f'<g fill="none" stroke="{trace}" stroke-width="{num(tw)}" stroke-linecap="round" stroke-linejoin="round">{traces}</g>'
        if n >= 48:
            inner += pads
        contacts = ""
        if n >= 64:
            ink = 'fill="#00F"' if materials else 'fill="#F4F4F0" opacity="0.85"'
            for k in range(3):
                contacts += (f'<rect x="{num(x + s * (0.10 + 0.05 * k))}" y="{num(y + s * 0.88)}" '
                             f'width="{num(s * 0.03)}" height="{num(s * 0.045)}" {ink}/>')
        dk, bk = grown(d, n, f"{i}k", mask_c, n * 0.045)
        if materials:
            de, be = paint_mono(d, n, i, "#00F")
            fd, fb = frame(n, i, shape, inner + bk + be + contacts, flap, light, 0)
            return dk + de + fd, fb
        de, be = paint_mono(d, n, i, f"url(#avo{i})")
        fe, be = inset(f"ave{i}", be, max(0.5, n * 0.006), max(0.4, n * 0.005), 0.35, 0.45)
        inner += bk
        # the silkscreen line sits off the pour, around the cleared ring
        dsil, bsil = paint_mono(d, n, f"{i}l", "#F4F4F0")
        fsil, bsil = filtered(f"avu{i}", bsil, f'<feMorphology in="SourceGraphic" operator="dilate" radius="{num(n * 0.03 + max(0.6, n * 0.008))}" result="o"/>'
                                               f'<feMorphology in="SourceGraphic" operator="dilate" radius="{num(n * 0.03)}" result="i"/>'
                                               f'<feComposite in="o" in2="i" operator="out"/>', "130%")
        inner += bsil + be + contacts
        fd, fb = frame(n, i, shape, inner, flap, light, 0.35)
        return defs + dk + de + fe + dsil + fsil + fd, fb
    # ── onyx ──────────────────────────────────────────────────────────────

    ONYX = {"ratio": 0.27, "share": 0.65}

    def style_onyx(n, c, d, i, shape="folder"):
        """After the Factory application icon, measured on its 256 px picture: a near-black tile
        with large rounded corners, a plain vertical gradient (#212121 at the top to #0D0D0D at the
        bottom), from 64 px a faint hairline of light all around it, brighter along the top (none below, as in the
        reference's own small images), no shadow outside, the
        emblem in brushed silver (light at the top, greyer at the bottom) with a soft dark shadow.
        One look for the whole series: the icon's color is left out, as in the reference."""
        room, ratio = None, ONYX["ratio"]
        x, y, s, r = box(n, room, ratio)
        d = emblem(d, n, shape, ONYX["share"], room)
        if n <= 24:
            de, be = paint_mono(d, n, i, "#E4E4E4")
            fd, fb = frame(n, i, shape, fill_rect(n, "#181818") + be, "#6A6A6A", "#E4E4E4", 0, room=room, ratio=ratio)
            return de + fd, fb
        defs = grad(f"avg{i}", 0, y, 0, y + s, ((0, "#212121", None), (1, "#0D0D0D", None)))
        inner = fill_rect(n, f"url(#avg{i})")
        x0, y0, x1, y1 = pixel_box(d)
        defs += grad(f"avo{i}", 0, y0, 0, y1, ((0, "#F4F4F4", None), (0.55, "#D6D6D6", None), (1, "#B4B4B4", None)))
        de, be = paint_mono(d, n, i, f"url(#avo{i})")
        fe, be = drop(f"ave{i}", be, n, n * 0.012, n * 0.018, 0.55)
        inner += be
        if n >= 64:
            e = n / 128
            defs += grad(f"avr{i}", 0, y, 0, y + s, ((0, "#FFFFFF", 0.26), (0.05, "#FFFFFF", 0.07), (0.95, "#FFFFFF", 0.06),
                                                     (1, "#FFFFFF", 0.10)))
            inner += f'<path d="{rounded(x + e / 2, y + e / 2, s - e, s - e, r - e / 2)}" fill="none" stroke="url(#avr{i})" stroke-width="{num(e)}"/>'
        fd, fb = frame(n, i, shape, inner, "#5E5E5E", "#E4E4E4", 0, room=room, ratio=ratio)
        return defs + de + fe + fd, fb

    return {
        "onyx": ("after the Factory app icon: near-black satin tile, brushed silver emblem, one look for "
                 "the series", style_onyx),
        "vitrail": ("stained glass: pieces of colored glass in black lead, the emblem in pale amber glass", style_vitrail),
        "origami": ("folded paper: a creased sheet, the emblem folded in four facets of the color", style_origami),
        "comic": ("comic-book panel: thick black outline, flat color, dot-screen shadow, burst behind "
                  "the emblem", style_comic),
        "carbon": ("woven carbon fiber, a rim of the color, brushed aluminium emblem", style_carbon),
        "glitch": ("cyberpunk glitch: neon emblem split into channels, shifted slices, scanlines", style_glitch),
        "sketch": ("pencil sketch on paper: trembling outline, hatching, a light wash of the color", style_sketch),
        "pcb": ("printed circuit board: solder mask of the color, traces and pads, gold emblem", style_pcb),
    }
