# -*- coding: utf-8 -*-
"""Vector tiles described as data: a theme's `plate` (a rounded tile with exact margins, corner
shape, multi-stop fill and rim, size by size), the extended emblem paint (a gradient at any
angle, a two-tone split, an opacity, a shadow with its own offset and blur, a size set by area)
and decor `layers` drawn under or over the emblem (radial, linear, ribbon, ghost, sheen, image).

themes.style_for hands a shape to draw() when the theme has a plate. Format: references/themes.md.
Every position of a layer is a share of the plate's side, measured from the plate's top left.
"""
from __future__ import annotations

import base64
import io
import math
import re
from pathlib import Path

from engine import TILE_SHARE

RGBA = re.compile(r"^rgba\((\d+),(\d+),(\d+),([\d.]+)\)$")
SUPERELLIPSE_POINTS = 96        # points per quarter of a superellipse outline


# ── Geometry ────────────────────────────────────────────────────────────────

def margins(p: dict, n: int) -> tuple:
    """(left, top, right, bottom) in px: `margin` is a share of the icon's size, or a list of
    four of them."""
    m = p.get("margin", (1 - TILE_SHARE) / 2)
    if isinstance(m, (int, float)):
        m = [m] * 4
    return tuple(round(v * n, 3) for v in m)    # 1/12 of 24 px is 2 px, not 1.9999992


def box(p: dict, n: int) -> tuple:
    """(x, y, w, h, r) of the plate at n px; r is the corner radius in px."""
    left, top, right, bottom = margins(p, n)
    w, h = n - left - right, n - top - bottom
    return left, top, w, h, p.get("ratio", 0.24) * min(w, h)


def outline(p: dict, n: int, num) -> str:
    """The plate's path: corners in the quadratic curve the advanced styles draw (`corner`
    "quadratic", the default), or a superellipse of `exponent` over the whole plate."""
    x, y, w, h, r = box(p, n)
    if p.get("corner", "quadratic") == "superellipse":
        e = float(p.get("exponent", 5))
        cx, cy, ax, ay = x + w / 2, y + h / 2, w / 2, h / 2
        pts = []
        for k in range(4 * SUPERELLIPSE_POINTS):
            t = 2 * math.pi * k / (4 * SUPERELLIPSE_POINTS)
            c, s = math.cos(t), math.sin(t)
            pts.append((cx + ax * math.copysign(abs(c) ** (2 / e), c), cy + ay * math.copysign(abs(s) ** (2 / e), s)))
        return "M" + " L".join(f"{num(a)},{num(b)}" for a, b in pts) + " Z"
    return rounded(x, y, w, h, r, num)


def rounded(x, y, w, h, r, num) -> str:
    return (f"M{num(x + r)},{num(y)} H{num(x + w - r)} Q{num(x + w)},{num(y)} {num(x + w)},{num(y + r)} "
            f"V{num(y + h - r)} Q{num(x + w)},{num(y + h)} {num(x + w - r)},{num(y + h)} H{num(x + r)} "
            f"Q{num(x)},{num(y + h)} {num(x)},{num(y + h - r)} V{num(y + r)} Q{num(x)},{num(y)} {num(x + r)},{num(y)} Z")


def outline_points(p: dict, n: int, steps: int = 24) -> list:
    """The plate's outline as a polygon (for measuring and rasterizing without a browser)."""
    x, y, w, h, r = box(p, n)
    if p.get("corner", "quadratic") == "superellipse":
        e = float(p.get("exponent", 5))
        cx, cy, ax, ay = x + w / 2, y + h / 2, w / 2, h / 2
        out = []
        for k in range(4 * SUPERELLIPSE_POINTS):
            t = 2 * math.pi * k / (4 * SUPERELLIPSE_POINTS)
            c, s = math.cos(t), math.sin(t)
            out.append((cx + ax * math.copysign(abs(c) ** (2 / e), c), cy + ay * math.copysign(abs(s) ** (2 / e), s)))
        return out

    def quad(p0, c, p1):
        return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * c[0] + t * t * p1[0],
                 (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * c[1] + t * t * p1[1]) for t in (k / steps for k in range(steps + 1))]
    return (quad((x + w - r, y), (x + w, y), (x + w, y + r)) + quad((x + w, y + h - r), (x + w, y + h), (x + w - r, y + h))
            + quad((x + r, y + h), (x, y + h), (x, y + h - r)) + quad((x, y + r), (x, y), (x + r, y)))


# ── Colors and gradients ────────────────────────────────────────────────────

def solid(value, first) -> tuple:
    """(#RRGGBB, opacity) of an evaluated color (a hex, an rgba() string or a gradient tuple)."""
    value = first(value)
    m = RGBA.match(str(value))
    if m:
        r, g, b, a = m.groups()
        return f"#{int(r):02X}{int(g):02X}{int(b):02X}", float(a)
    return value, 1.0


def stops_svg(stops, ev, first, num) -> str:
    """[offset, color] or [offset, color, opacity] items as SVG stops (colors are expressions)."""
    out = []
    for st in stops:
        o, c = st[0], st[1]
        hexc, a = solid(ev(c), first)
        if len(st) > 2 and st[2] is not None:
            a *= st[2]
        out.append(f'<stop offset="{num(o)}" stop-color="{hexc}"' + ("" if a >= 1 else f' stop-opacity="{num(a)}"') + "/>")
    return "".join(out)


def linear(ident, x1, y1, x2, y2, stops, ev, first, num) -> str:
    return (f'<linearGradient id="{ident}" x1="{num(x1)}" y1="{num(y1)}" x2="{num(x2)}" y2="{num(y2)}" '
            f'gradientUnits="userSpaceOnUse">{stops_svg(stops, ev, first, num)}</linearGradient>')


def axis(x0, y0, x1, y1, angle) -> tuple:
    """The two ends of a gradient across a box at `angle` degrees (0: left to right, 90: top to
    bottom), so that the first and last stops land on the box's extreme points."""
    a = math.radians(angle)
    ux, uy = math.cos(a), math.sin(a)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    half = abs((x1 - x0) / 2 * ux) + abs((y1 - y0) / 2 * uy)
    return cx - ux * half, cy - uy * half, cx + ux * half, cy + uy * half


def split_stops(sp: dict) -> list:
    """A two-tone split (left | right at `at`, `soft` wide) as gradient stops."""
    at, soft = sp.get("at", 0.5), sp.get("soft", 0.02)
    return [[0, sp["left"]], [max(0, at - soft / 2), sp["left"]], [min(1, at + soft / 2), sp["right"]], [1, sp["right"]]]


# ── Drawing ─────────────────────────────────────────────────────────────────

def picture_uri(folder: Path, n: int):
    """data URI of <folder>/<size>.png nearest to n (larger first), resized to n px; None without one."""
    sizes = sorted(int(f.stem) for f in folder.glob("*.png") if f.stem.isdigit()) if folder.is_dir() else []
    if not sizes:
        return None
    from PIL import Image
    src = next((s for s in sizes if s >= n), sizes[-1])
    im = Image.open(folder / f"{src}.png").convert("RGBA")
    if im.width != n:
        im = im.resize((n, n), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def draw(s: dict, n: int, d: dict, i, shape: str, ns: dict, ev, first, folder: Path) -> tuple:
    """(defs, body) of one shape at n px drawn on the theme's plate."""
    num, paint_mono, filtered, pixel_box = ns["num"], ns["paint_mono"], ns["filtered"], ns["pixel_box"]
    p, e, frm = s["plate"], s["emblem"], s["from"]
    x, y, w, h, r = box(p, n)
    side = min(w, h)
    path = outline(p, n, num)
    defs = [f'<clipPath id="pc{i}"><path d="{path}"/></clipPath>']

    # the fill: a color, or stops along an angle (90: top to bottom, the default)
    fill = p.get("fill", "#202020")
    if isinstance(fill, dict):
        x1, y1, x2, y2 = axis(x, y, x + w, y + h, fill.get("angle", 90))
        defs.append(linear(f"pf{i}", x1, y1, x2, y2, fill["stops"], ev, first, num))
        paint = f"url(#pf{i})"
        opacity = 1.0
    else:
        paint, opacity = solid(ev(fill), first)
    inner = [f'<rect x="-1" y="-1" width="{n + 2}" height="{n + 2}" fill="{paint}"'
             + ("" if opacity >= 1 else f' fill-opacity="{num(opacity)}"') + "/>"]

    # the emblem, placed by area (or by its longer side) at its measured center
    d = place(d, n, e, x, y, w, h, shape, ns)
    under, over = [], []
    for k, layer in enumerate(s.get("layers") or []):
        if n < layer.get("from", 0) or n > layer.get("to", 4096):
            continue
        ld, lb, lf = draw_layer(layer, n, f"{i}l{k}", (x, y, w, h), d, ev, first, ns, folder)
        defs.append(ld)
        (over if layer.get("over") else under).append(lb)
        over.append(lf)
    inner += under
    de, be = paint_emblem(e, d, n, i, ev, first, ns, frm)
    defs.append(de)
    inner.append(be)
    inner += over

    # the rim: a hairline inside the outline, its opacity changing from top to bottom
    rim = p.get("rim")
    if rim and n >= rim.get("from", 0):
        rw = rim.get("width", 2.0) * n / 256      # px at 256, as a stroke's width
        top, sides, bottom = rim.get("top", 0.2), rim.get("sides", rim.get("top", 0.2)), rim.get("bottom", rim.get("sides", 0.2))
        if "left" in rim or "right" in rim:
            sides = max(rim.get("left", sides), rim.get("right", sides))
            peak = max(sides, 1e-6)
            # the mask below scales every part of the rim from left to right: the top and the
            # bottom keep their own opacity at the middle of the plate
            mid = (rim.get("left", sides) + rim.get("right", sides)) / 2 / peak
            top, bottom = min(1.0, top / max(mid, 1e-6)), min(1.0, bottom / max(mid, 1e-6))
        band = rim.get("band", 0.05)
        color = rim.get("color", "#FFFFFF")
        stops = rim.get("stops") or [[0, color, top], [band, color, sides], [1 - band, color, sides], [1, color, bottom]]
        defs.append(linear(f"pr{i}", 0, y, 0, y + h, stops, ev, first, num))
        rp = dict(p)
        ml, mt, mr, mb = margins(p, n)
        rp["margin"] = [(ml + rw / 2) / n, (mt + rw / 2) / n, (mr + rw / 2) / n, (mb + rw / 2) / n]
        rp["ratio"] = max(0.0, (r - rw / 2) / max(1e-6, side - rw))
        stroke = f'<path d="{outline(rp, n, num)}" fill="none" stroke="url(#pr{i})" stroke-width="{num(rw)}"/>'
        if "left" in rim or "right" in rim:
            # a rim lit more on one side: its opacity scaled from left to right by a mask
            lo, ro = rim.get("left", sides), rim.get("right", sides)
            peak = max(lo, ro, 1e-6)
            defs.append(f'<linearGradient id="prh{i}" x1="{num(x)}" y1="0" x2="{num(x + w)}" y2="0" gradientUnits="userSpaceOnUse">'
                        f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="{num(lo / peak)}"/>'
                        f'<stop offset="1" stop-color="#FFFFFF" stop-opacity="{num(ro / peak)}"/></linearGradient>'
                        f'<mask id="prm{i}" maskUnits="userSpaceOnUse" x="0" y="0" width="{n}" height="{n}">'
                        f'<rect x="0" y="0" width="{n}" height="{n}" fill="url(#prh{i})"/></mask>')
            stroke = f'<g mask="url(#prm{i})">{stroke}</g>'
        inner.append(stroke)

    body = "".join(inner)
    extra = ""
    if shape == "file":
        fd, body, extra = folded(p, n, i, x, y, w, body, ev, first, ns)
        defs.append(fd)
    if shape == "drive":
        led = solid(ev(p.get("led") or e.get("color", "#FFFFFF")), first)[0]
        lx, ly = x + w - side * 0.15, y + h - side * 0.15
        if n <= 24:
            lx, ly = round(lx), round(ly)
            extra += f'<rect x="{lx - 2}" y="{ly - 2}" width="2" height="2" fill="{led}"/>'
        else:
            lr = side * 0.04
            defs.append(f'<radialGradient id="pl{i}" cx="{num(lx)}" cy="{num(ly)}" r="{num(lr * 3.2)}" '
                        f'gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{led}" stop-opacity="0.65"/>'
                        f'<stop offset="1" stop-color="{led}" stop-opacity="0"/></radialGradient>')
            extra += (f'<circle cx="{num(lx)}" cy="{num(ly)}" r="{num(lr * 3.2)}" fill="url(#pl{i})"/>'
                      f'<circle cx="{num(lx)}" cy="{num(ly)}" r="{num(lr)}" fill="{led}"/>')
    body = f'<g clip-path="url(#pc{i})">{body}</g>' + extra
    ds = s.get("drop_shadow")
    if ds and n >= frm.get("drop_shadow", 32):
        color = solid(ev(ds.get("color", "#000000")), first)[0]
        fd, body = filtered(f"pd{i}", body, f'<feDropShadow dx="0" dy="{num(max(0.5, n * ds.get("dy", 0.02)))}" '
                                            f'stdDeviation="{num(max(0.4, n * ds.get("blur", 0.02)))}" '
                                            f'flood-color="{color}" flood-opacity="{ds.get("opacity", 0.3)}"/>', "150%")
        defs.append(fd)
    return "".join(defs), body


def folded(p, n, i, x, y, w, body, ev, first, ns):
    """A file: the plate's top right corner cut off and folded down in front of it."""
    num, filtered = ns["num"], ns["filtered"]
    f = w * 0.30
    if n <= 24:
        f = max(4, round(f))
    fx, fy = x + w - f, y + f
    defs = (f'<clipPath id="pk{i}"><path d="M{num(x - 1)},{num(y - 1)} H{num(fx - 1)} L{num(x + w + 1)},{num(fy + 1)} '
            f'V{num(n + 1)} H{num(x - 1)} Z"/></clipPath>')
    body = f'<g clip-path="url(#pk{i})">{body}</g>'
    flap = solid(ev(p.get("flap", "#FFFFFF")), first)[0]
    rr = f * 0.22
    fp = (f'<path d="M{num(fx)},{num(y)} L{num(x + w)},{num(fy)} H{num(fx + rr)} '
          f'Q{num(fx)},{num(fy)} {num(fx)},{num(fy - rr)} Z" fill="{flap}"/>')
    if n >= 32:
        fd, fp = filtered(f"pfs{i}", fp, f'<feDropShadow dx="{num(-n / 96)}" dy="{num(n / 96)}" stdDeviation="{num(n / 96)}" '
                                         f'flood-color="#000000" flood-opacity="0.4"/>', "150%")
        defs += fd
    return defs, body, fp


def place(d, n, e, x, y, w, h, shape, ns) -> dict:
    """The emblem centered at the plate's center moved by `center` (shares of the side). With
    `area`, its box covers that share of the plate's area (a tall or wide emblem as much as a
    square one) without its longer side passing `box`; else its longer side is `share`."""
    num, pixel_box = ns["num"], ns["pixel_box"]
    side = min(w, h)
    dx, dy = e.get("center") or (0.0, 0.0)
    cx, cy = x + w / 2 + dx * side, y + h / 2 + dy * side
    if shape == "file":
        cx, cy = cx - side * 0.035, cy + side * 0.035
    x0, y0, x1, y1 = pixel_box(d)
    bw, bh = max(1e-6, x1 - x0), max(1e-6, y1 - y0)
    if e.get("area"):
        size = math.sqrt(e["area"]) * side * max(bw, bh) / math.sqrt(bw * bh)
        size = min(size, e.get("box", 0.9) * side)
    else:
        size = e.get("share", 0.62) * side
    if d["pixel"]:
        k = max(1, int(size // max(bw, bh)))
        tx, ty = round(cx - bw * k / 2) - x0 * k, round(cy - bh * k / 2) - y0 * k
        if d["transform"]:
            return d
        return {**d, "transform": f"translate({tx} {ty}) scale({k})", "scale": k, "tx": tx, "ty": ty}
    s = (d["scale"] if d["transform"] else 1.0) * size / max(bw, bh)
    bx0, by0, bx1, by1 = d["box"]
    tx, ty = cx - (bx0 + bx1) / 2 * s, cy - (by0 + by1) / 2 * s
    return {**d, "scale": s, "tx": tx, "ty": ty, "transform": f"translate({num(tx)} {num(ty)}) scale({num(s)})"}


def paint_emblem(e, d, n, i, ev, first, ns, frm) -> tuple:
    """The emblem in one paint: `gradient` {angle, stops}, `split` {at, left, right}, or `color`
    (a color or a [top, bottom] gradient); `shadow` {color, opacity, dy, blur}; `opacity`."""
    num, paint_mono, filtered, pixel_box = ns["num"], ns["paint_mono"], ns["filtered"], ns["pixel_box"]
    x0, y0, x1, y1 = pixel_box(d)
    defs = ""
    if e.get("paint", "mono") != "mono":
        legacy = {"color": ns["paint_color"], "glow": ns["paint_glow"]}[e["paint"]]
        top, bottom = (lambda v: v if isinstance(v, tuple) else (v, v))(ev(e.get("color", "#FFFFFF")))
        if e["paint"] == "color":
            return legacy(d, n, i, top, bottom, first(ev(e.get("detail", "#FFFFFF"))))
        return legacy(d, n, i, top, bottom)
    grad = e.get("gradient")
    if e.get("split"):
        grad = {"angle": 0, "stops": split_stops(e["split"])}
    if grad:
        ax0, ay0, ax1, ay1 = axis(x0, y0, x1, y1, grad.get("angle", 90))
        defs += linear(f"pe{i}", ax0, ay0, ax1, ay1, grad["stops"], ev, first, num)
        color = f"url(#pe{i})"
    else:
        v = ev(e.get("color", "#FFFFFF"))
        if isinstance(v, tuple) and v[0] != v[1]:
            defs += linear(f"pe{i}", 0, y0, 0, y1, [[0, e["color"][0]], [1, e["color"][1]]], ev, first, num)
            color = f"url(#pe{i})"
        else:
            color = solid(v, first)[0]
    de, be = paint_mono(d, n, i, color)
    defs += de
    sh = e.get("shadow")
    if sh and n >= sh.get("from", 32) and not d["pixel"]:
        c = solid(ev(sh.get("color", "#000000")), first)[0]
        fd, be = filtered(f"pes{i}", be, f'<feDropShadow dx="0" dy="{num(n * sh.get("dy", 0.012))}" '
                                         f'stdDeviation="{num(max(0.3, n * sh.get("blur", 0.018)))}" '
                                         f'flood-color="{c}" flood-opacity="{num(sh.get("opacity", 0.4))}"/>', "150%")
        defs += fd
    if e.get("opacity", 1) < 1:
        be = f'<g opacity="{num(e["opacity"])}">{be}</g>'
    return defs, be


def draw_layer(L: dict, n: int, i, plate: tuple, d: dict, ev, first, ns, folder: Path) -> tuple:
    """(defs, under, over) of one decor layer: `under` is drawn before the emblem (or after it
    for a layer with "over": true), `over` always after it (a ribbon's front half)."""
    num, paint_mono, filtered = ns["num"], ns["paint_mono"], ns["filtered"]
    x, y, w, h = plate
    side = min(w, h)

    def px(u, v):
        return x + u * w, y + v * h

    kind = L["type"]
    if kind == "radial":
        cx, cy = px(L.get("cx", 0.5), L.get("cy", 0.5))
        rr = L.get("r", 0.5) * side
        sy = L.get("scale_y", 1.0)
        tr = f' gradientTransform="translate({num(cx)} {num(cy)}) scale(1 {num(sy)}) translate({num(-cx)} {num(-cy)})"' if sy != 1 else ""
        g = (f'<radialGradient id="ly{i}" cx="{num(cx)}" cy="{num(cy)}" r="{num(rr)}" gradientUnits="userSpaceOnUse"{tr}>'
             f'{stops_svg(L["stops"], ev, first, num)}</radialGradient>')
        return g, f'<rect x="-1" y="-1" width="{n + 2}" height="{n + 2}" fill="url(#ly{i})"/>', ""
    if kind == "linear":
        x1, y1 = px(L.get("x1", 0.5), L.get("y1", 0))
        x2, y2 = px(L.get("x2", 0.5), L.get("y2", 1))
        g = linear(f"ly{i}", x1, y1, x2, y2, L["stops"], ev, first, num)
        return g, f'<rect x="-1" y="-1" width="{n + 2}" height="{n + 2}" fill="url(#ly{i})"/>', ""
    if kind == "sheen":
        a, b = L.get("start", 0.0), L.get("end", 0.5)
        color = L.get("color", "#FFFFFF")
        g = linear(f"ly{i}", 0, y + a * h, 0, y + b * h, [[0, color, L.get("opacity", 0.25)], [1, color, 0]], ev, first, num)
        return g, f'<rect x="-1" y="-1" width="{n + 2}" height="{n + 2}" fill="url(#ly{i})"/>', ""
    if kind == "ghost":
        if d["pixel"]:
            return "", "", ""
        de, be = paint_mono(d, n, f"{i}g", solid(ev(L.get("color", "#FFFFFF")), first)[0])
        dx, dy = L.get("dx", 0.035) * side, L.get("dy", -0.035) * side
        return de, f'<g transform="translate({num(dx)} {num(dy)})" opacity="{num(L.get("opacity", 0.3))}">{be}</g>', ""
    if kind == "image":
        uri = picture_uri(folder / L.get("picture", "decor"), n)
        if not uri:
            return "", "", ""
        return "", f'<image href="{uri}" x="0" y="0" width="{n}" height="{n}"/>', ""
    if kind == "ribbon":
        return ribbon(L, n, i, px, side, ev, first, ns)
    raise ValueError(f"unknown layer type {kind}")


def ribbon_polygon(L: dict, half: str, steps: int = 48) -> list:
    """Points of a ribbon's half ("front": the lower half, "back": the upper one) in the
    ellipse's own frame, before rotation, for a ribbon of unit side: the band between an outer
    ellipse (rx, ry + width/2) and an inner one (rx (1 - taper), ry - width/2), so that it is
    `width` thick at its middle and thinner towards its ends."""
    rx, ry, t = L["rx"], L["ry"], L["width"]
    ax, ay = rx, ry + t / 2
    bx, by = rx * (1 - L.get("taper", 0.025)), max(1e-4, ry - t / 2)
    a0, a1 = (0, math.pi) if half == "front" else (math.pi, 2 * math.pi)
    outer = [(ax * math.cos(a0 + (a1 - a0) * k / steps), ay * math.sin(a0 + (a1 - a0) * k / steps)) for k in range(steps + 1)]
    inner = [(bx * math.cos(a1 - (a1 - a0) * k / steps), by * math.sin(a1 - (a1 - a0) * k / steps)) for k in range(steps + 1)]
    return outer + inner


def ribbon(L, n, i, px, side, ev, first, ns) -> tuple:
    """An orbit: a tilted elliptic band, its back half under the emblem (`back`: its opacity),
    its front half over it, colored along its length (`stops`), with a bright `edge` on its
    outer rim and an optional `glow` (blur, a share of the size)."""
    num, filtered = ns["num"], ns["filtered"]
    cx, cy = px(L.get("cx", 0.5), L.get("cy", 0.6))
    S = {k: L[k] * side for k in ("rx", "ry", "width")}
    shape = {**L, **S}

    def path(half):
        pts = ribbon_polygon(shape, half)
        return "M" + " L".join(f"{num(a)},{num(b)}" for a, b in pts) + " Z"

    rx = S["rx"]
    defs = linear(f"lr{i}", -rx, 0, rx, 0, L.get("stops") or [[0, "#FFFFFF", 0.8], [1, "#FFFFFF", 0.8]], ev, first, num)
    front = f'<path d="{path("front")}" fill="url(#lr{i})"/>'
    edge = L.get("edge")
    if edge:
        ay = S["ry"] + S["width"] / 2
        ec = edge.get("stops") or [[0, edge.get("color", "#FFFFFF"), edge.get("opacity", 0.9)],
                                   [1, edge.get("color", "#FFFFFF"), edge.get("opacity", 0.9)]]
        defs += linear(f"lre{i}", -rx, 0, rx, 0, ec, ev, first, num)
        front += (f'<path d="M{num(-rx)},0 A{num(rx)},{num(ay)} 0 0 0 {num(rx)},0" fill="none" '
                  f'stroke="url(#lre{i})" stroke-width="{num(max(0.8, edge.get("width", 0.007) * n))}"/>')
    if L.get("glow"):
        fd, front = filtered(f"lrg{i}", front, f'<feGaussianBlur stdDeviation="{num(n * L["glow"])}" result="b"/>'
                                               f'<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>',
                             "200%")
        defs += fd
    turn = f"translate({num(cx)} {num(cy)}) rotate({num(L.get('angle', 0))})"
    back = ""
    if L.get("back", 0.2) > 0:
        back = f'<g transform="{turn}"><path d="{path("back")}" fill="url(#lr{i})" opacity="{num(L.get("back", 0.2))}"/></g>'
    return defs, back, f'<g transform="{turn}">{front}</g>'
