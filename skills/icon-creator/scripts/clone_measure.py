# -*- coding: utf-8 -*-
"""Measurements of a model icon for theme_from_source.py clone (references/themes.md), with PIL
alone: which pixels are the tile, the emblem and the decor (segment), the tile's exact outline
(margins, corner radius in the engine's quadratic curve or a superellipse exponent), the fill as
gradient stops fitted in OKLab, halos left over, the rim along each side, the emblem's box, paint
and shadow, and decor fitted to primitives (a ribbon for an orbit, a radial glow for a blob).

Every function takes square RGBA pictures; a mask is a bytearray of n*n bytes (1 inside). Colors
are compared in OKLab; a "ΔE" printed or tested is 100 x the OKLab distance.
"""
from __future__ import annotations

import math
import statistics

from PIL import Image, ImageDraw, ImageFilter

from engine import oklab_rgb
from theme_from_source import lab_to_hex
import theme_plate

_lab = {}


def lab_of(c) -> tuple:
    key = (c[0] << 16) | (c[1] << 8) | c[2]
    v = _lab.get(key)
    if v is None:
        v = _lab[key] = oklab_rgb((c[0], c[1], c[2]))
    return v


def labs(im: Image.Image) -> list:
    """OKLab of every pixel (alpha left out), row by row."""
    data = im.convert("RGBA").tobytes()
    return [lab_of(data[k:k + 3]) for k in range(0, len(data), 4)]


def alphas(im: Image.Image) -> bytes:
    return im.convert("RGBA").getchannel("A").tobytes()


def dist(p, q) -> float:
    return math.sqrt((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2)


def lab_hex(lab) -> str:
    return lab_to_hex(max(0.0, min(1.0, lab[0])), lab[1], lab[2])


def hex_lab(h: str) -> tuple:
    return lab_of(bytes(int(h[k:k + 2], 16) for k in (1, 3, 5)))


def median_lab(values) -> tuple:
    values = list(values)
    return tuple(statistics.median(v[k] for v in values) for k in range(3))


# ── Masks ───────────────────────────────────────────────────────────────────

def mask_image(mask, n: int) -> Image.Image:
    return Image.frombytes("L", (n, n), bytes(255 if v else 0 for v in mask))


def image_mask(im: Image.Image) -> bytearray:
    return bytearray(1 if v > 127 else 0 for v in im.tobytes())


def morph(mask, n: int, k: int, grow: bool) -> bytearray:
    if k <= 0:
        return bytearray(mask)
    f = ImageFilter.MaxFilter if grow else ImageFilter.MinFilter
    im = mask_image(mask, n)
    while k > 0:            # PIL's rank filters are square: a few small passes stay round enough
        step = min(k, 3)
        im = im.filter(f(2 * step + 1))
        k -= step
    return image_mask(im)


def erode(mask, n, k):
    return morph(mask, n, k, False)


def dilate(mask, n, k):
    return morph(mask, n, k, True)


def union(*masks) -> bytearray:
    return bytearray(1 if any(m[p] for m in masks) else 0 for p in range(len(masks[0])))


def minus(a, b) -> bytearray:
    return bytearray(1 if a[p] and not b[p] else 0 for p in range(len(a)))


def count(mask) -> int:
    return sum(mask)


def bbox(mask, n: int):
    xs = [p % n for p in range(len(mask)) if mask[p]]
    if not xs:
        return None
    ys = [p // n for p in range(len(mask)) if mask[p]]
    return min(xs), min(ys), max(xs) + 1, max(ys) + 1


def components(mask, n: int) -> list:
    """8-connected components, largest first: lists of pixel indices."""
    seen = bytearray(len(mask))
    out = []
    for start in range(len(mask)):
        if not mask[start] or seen[start]:
            continue
        stack, comp = [start], []
        seen[start] = 1
        while stack:
            p = stack.pop()
            comp.append(p)
            x, y = p % n, p // n
            for dy in (-1, 0, 1):
                yy = y + dy
                if not 0 <= yy < n:
                    continue
                for dx in (-1, 0, 1):
                    xx = x + dx
                    if 0 <= xx < n:
                        q = yy * n + xx
                        if mask[q] and not seen[q]:
                            seen[q] = 1
                            stack.append(q)
        out.append(comp)
    return sorted(out, key=len, reverse=True)


def of_pixels(pixels, n: int) -> bytearray:
    m = bytearray(n * n)
    for p in pixels:
        m[p] = 1
    return m


def hull(points) -> list:
    """Convex hull (monotone chain) of (x, y) points."""
    pts = sorted(set(points))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def hull_mask(pixels, n: int) -> bytearray:
    """The filled convex hull of pixels (their corners, so that a 1 px line keeps its width)."""
    pts = []
    for p in pixels:
        x, y = p % n, p // n
        pts += [(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)]
    im = Image.new("L", (n, n))
    h = hull(pts)
    if len(h) >= 3:
        ImageDraw.Draw(im).polygon([(x - 0.5, y - 0.5) for x, y in h], fill=255)
    return image_mask(im)


def polygon_mask(points, n: int) -> bytearray:
    im = Image.new("L", (n, n))
    if len(points) >= 3:
        ImageDraw.Draw(im).polygon(points, fill=255)
    return image_mask(im)


# ── Small linear algebra ────────────────────────────────────────────────────

def solve(A: list, b: list) -> list:
    """Gaussian elimination with partial pivoting; b may hold several right-hand sides."""
    k = len(A)
    M = [list(A[i]) + list(b[i]) for i in range(k)]
    width = len(M[0])
    for c in range(k):
        piv = max(range(c, k), key=lambda r: abs(M[r][c]))
        M[c], M[piv] = M[piv], M[c]
        if abs(M[c][c]) < 1e-12:
            M[c][c] = 1e-12
        for r in range(k):
            if r != c:
                f = M[r][c] / M[c][c]
                if f:
                    M[r] = [M[r][j] - f * M[c][j] for j in range(width)]
    return [[M[i][j] / M[i][i] for j in range(k, width)] for i in range(k)]


def nelder_mead(f, x0: list, step: list, iterations: int = 300, tol: float = 1e-6) -> tuple:
    """Minimum of f near x0: (x, f(x))."""
    dim = len(x0)
    simplex = [list(x0)] + [[x0[j] + (step[j] if j == i else 0) for j in range(dim)] for i in range(dim)]
    values = [f(x) for x in simplex]
    for _ in range(iterations):
        order = sorted(range(dim + 1), key=lambda i: values[i])
        simplex, values = [simplex[i] for i in order], [values[i] for i in order]
        if abs(values[-1] - values[0]) < tol:
            break
        centroid = [sum(simplex[i][j] for i in range(dim)) / dim for j in range(dim)]
        worst = simplex[-1]
        refl = [centroid[j] + (centroid[j] - worst[j]) for j in range(dim)]
        fr = f(refl)
        if fr < values[0]:
            exp = [centroid[j] + 2 * (centroid[j] - worst[j]) for j in range(dim)]
            fe = f(exp)
            simplex[-1], values[-1] = (exp, fe) if fe < fr else (refl, fr)
        elif fr < values[-2]:
            simplex[-1], values[-1] = refl, fr
        else:
            con = [centroid[j] + 0.5 * (worst[j] - centroid[j]) for j in range(dim)]
            fc = f(con)
            if fc < values[-1]:
                simplex[-1], values[-1] = con, fc
            else:
                best = simplex[0]
                simplex = [best] + [[best[j] + 0.5 * (s[j] - best[j]) for j in range(dim)] for s in simplex[1:]]
                values = [values[0]] + [f(s) for s in simplex[1:]]
    i = min(range(dim + 1), key=lambda i: values[i])
    return simplex[i], values[i]


def golden(f, lo: float, hi: float, tol: float) -> tuple:
    g = (math.sqrt(5) - 1) / 2
    a, b = lo, hi
    c, d = b - g * (b - a), a + g * (b - a)
    fc, fd = f(c), f(d)
    while b - a > tol:
        if fc < fd:
            b, d, fd = d, c, fc
            c = b - g * (b - a)
            fc = f(c)
        else:
            a, c, fc = c, d, fd
            d = a + g * (b - a)
            fd = f(d)
    x = (a + b) / 2
    return x, f(x)


# ── Segmentation: tile, emblem, decor ───────────────────────────────────────

BASIS = 10


def surface_basis(x, y, cx, cy, h):
    """A cubic surface: a gradient, a halo and a light in a corner all fit in it."""
    u, v = (x + 0.5 - cx) / h, (y + 0.5 - cy) / h
    return (1.0, u, v, u * u, v * v, u * v, u * u * u, v * v * v, u * u * v, u * v * v)


def fit_surface(pixels, lab, n, cx, cy, h, rounds: int = 5, seed=None, terms: int = BASIS) -> tuple:
    """A smooth background (a quadratic surface per OKLab channel) fitted on pixels by robust
    least squares, starting from the seed pixels (a band along the border, where the background
    shows), then on every pixel close to the fit: (coefficients, residual of each pixel,
    median residual of the pixels kept)."""
    keep = list(seed or pixels)
    coef, res, med = None, {}, 0.0
    for r in range(rounds):
        A = [[0.0] * terms for _ in range(terms)]
        B = [[0.0] * 3 for _ in range(terms)]
        step = max(1, len(keep) // 20000)
        for p in keep[::step]:
            phi = surface_basis(p % n, p // n, cx, cy, h)
            c = lab[p]
            for i in range(terms):
                pi = phi[i]
                Ai = A[i]
                for j in range(i, terms):
                    Ai[j] += pi * phi[j]
                Bi = B[i]
                Bi[0] += pi * c[0]
                Bi[1] += pi * c[1]
                Bi[2] += pi * c[2]
        for i in range(terms):
            A[i][i] += 1e-6
            for j in range(i):
                A[i][j] = A[j][i]
        coef = solve(A, B)
        res = {p: dist(lab[p], surface_at(coef, p % n, p // n, cx, cy, h)) for p in pixels}
        med = statistics.median(res[p] for p in keep) if keep else 0.0
        limit = max(0.015, 3 * 1.4826 * med)
        keep = [p for p in pixels if res[p] <= limit] or list(pixels)
    return coef, res, med


def surface_at(coef, x, y, cx, cy, h) -> tuple:
    phi = surface_basis(x, y, cx, cy, h)
    return tuple(sum(phi[i] * coef[i][k] for i in range(len(coef))) for k in range(3))


def otsu(values: list, bins: int = 128) -> float:
    """The value that splits a list into two groups of least spread (Otsu's threshold)."""
    if not values:
        return 0.0
    top = max(values) or 1e-9
    hist = [0] * bins
    for v in values:
        hist[min(bins - 1, int(v / top * bins))] += 1
    total = len(values)
    mean_all = sum(k * h for k, h in enumerate(hist)) / total
    best, best_k, w0, sum0 = -1.0, 0, 0, 0.0
    for k in range(bins):
        w0 += hist[k]
        if w0 == 0 or w0 == total:
            continue
        sum0 += k * hist[k]
        m0, m1 = sum0 / w0, (mean_all * total - sum0) / (total - w0)
        between = w0 * (total - w0) * (m0 - m1) ** 2
        if between > best:
            best, best_k = between, k
    return (best_k + 1) / bins * top


def segment(im: Image.Image, prior=None) -> dict:
    """Which pixels are the tile (its filled convex outline), the emblem (what stands out from a
    smooth background and sits compact near the center) and the decor (what stands out
    elsewhere: an orbit, a glow, a sparkle). prior: the background measured on a larger image
    of the same icon (its "coef"), used when it still fits this one (small images have too few
    background pixels to measure their own)."""
    im = im.convert("RGBA")
    n = im.width
    A = alphas(im)
    lab = labs(im)
    opaque = bytearray(1 if a > 127 else 0 for a in A)
    comps = components(opaque, n)
    if not comps:
        raise ValueError("nothing opaque in the picture")
    tile = hull_mask(comps[0], n)
    tb = bbox(tile, n)
    x0, y0, x1, y1 = tb
    side = min(x1 - x0, y1 - y0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    solid = bytearray(1 if tile[p] and A[p] > 250 else 0 for p in range(n * n))
    eb = max(1, round(3 * n / 256))
    inner = erode(solid, n, eb)
    pixels = [p for p in range(n * n) if inner[p]]
    if len(pixels) < 9:
        pixels = [p for p in range(n * n) if solid[p]]
    band = minus(inner, erode(inner, n, max(1, n // 20)))
    seed = [p for p in range(n * n) if band[p]]
    coef = None
    if prior:
        res = {p: dist(lab[p], surface_at(prior, p % n, p // n, cx, cy, side / 2)) for p in pixels}
        med = statistics.median(res[p] for p in seed) if seed else 1.0
        if med <= 0.05 or n <= 24:
            coef = prior
            med = statistics.median(v for v in res.values() if v <= max(0.03, 3 * med))
    if coef is None:
        terms = 10 if n >= 96 else 6 if n >= 32 else 3
        coef, res, med = fit_surface(pixels, lab, n, cx, cy, side / 2, seed=seed if len(seed) >= 9 else None, terms=terms)
    # between the background's own spread and Otsu's split of background and foreground: a faint
    # emblem is kept, the slightly lit holes of a hollow emblem stay holes
    split = otsu(list(res.values()))
    threshold = max(0.045, min(split, max(5 * 1.4826 * med, 0.5 * split)))
    fg = bytearray(1 if inner[p] and res.get(p, 0) > threshold else 0 for p in range(n * n))
    least = max(2, round(n * n / 6000))
    parts = [c for c in components(fg, n) if len(c) >= least]
    emblem, decor = bytearray(n * n), bytearray(n * n)

    def info(c):
        xs, ys = [p % n for p in c], [p // n for p in c]
        bw, bh = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        return {"area": len(c), "bw": bw, "bh": bh, "fill": len(c) / (bw * bh),
                "cx": sum(xs) / len(xs) + 0.5, "cy": sum(ys) / len(ys) + 0.5}

    def ringlike(i):
        return (i["bw"] > 0.8 * side or i["bh"] > 0.8 * side) and i["fill"] < 0.4

    # the main part first: the emblem, or the emblem with an orbit run into it
    if parts:
        i = info(parts[0])
        spans = i["bw"] > 0.8 * side or i["bh"] > 0.8 * side
        e, d = split_merged(parts[0], n, cx, cy, side) if spans and len(parts[0]) > 0.02 * side * side else (None, None)
        if e is not None and count(d) >= 0.004 * side * side:
            emblem, decor = e, d
        elif ringlike(i):
            decor = of_pixels(parts[0], n)
        else:
            emblem = of_pixels(parts[0], n)
    eb_box = bbox(emblem, n) or (cx - side / 4, cy - side / 4, cx + side / 4, cy + side / 4)
    pad = 0.08 * side
    for c in parts[1:]:
        i = info(c)
        xs, ys = [p % n for p in c], [p // n for p in c]
        inside = (min(xs) >= eb_box[0] - pad and max(xs) < eb_box[2] + pad and min(ys) >= eb_box[1] - pad
                  and max(ys) < eb_box[3] + pad)
        target = emblem if inside and not ringlike(i) else decor
        for p in c:
            target[p] = 1
    dev = [res.get(p, 0.0) for p in range(n * n)]
    return {"n": n, "tile": tile, "solid": solid, "inner": inner, "emblem": emblem, "decor": decor, "box": tb,
            "side": side, "center": (cx, cy), "coef": coef, "threshold": threshold, "lab": lab, "alpha": A, "dev": dev}


def membership(seg: dict, key: str = "emblem") -> list:
    """How much each pixel belongs to the emblem (or the decor), 0..1: its distance from the
    background against the typical distance inside the part, so that an anti-aliased edge
    counts in part (a fairer overlap at small sizes, and a smoother outline to trace)."""
    n, dev = seg["n"], seg["dev"]
    part = seg[key]
    core = erode(part, n, 1) if count(erode(part, n, 1)) >= 8 else part
    vals = [dev[p] for p in range(n * n) if core[p]]
    if not vals:
        return [0.0] * (n * n)
    full = statistics.median(vals)
    low = 0.35 * seg["threshold"]
    near = dilate(part, n, 1)
    return [min(1.0, max(0.0, (dev[p] - low) / max(1e-6, full - low))) if near[p] else 0.0 for p in range(n * n)]


def soft_iou(a: list, b: list) -> float:
    lo = sum(min(x, y) for x, y in zip(a, b))
    hi = sum(max(x, y) for x, y in zip(a, b))
    return lo / hi if hi else 1.0


def split_merged(c, n, cx, cy, side) -> tuple:
    """An emblem an orbit runs into (one component spanning the tile): an opening removes the
    thin orbit; what it removed next to the emblem's body (thin strokes of the emblem, the orbit
    where it crosses it) stays the emblem, the rest of the orbit is decor. fit_decor fits the
    orbit on that rest; the clone then gives the decor back what the orbit covers."""
    m = of_pixels(c, n)
    k = max(1, round(0.03 * side))
    opened = dilate(erode(m, n, k), n, k)
    cores = [x for x in components(opened, n) if x]
    if not cores:
        return bytearray(n * n), m
    # every body the opening leaves (a face, the panes of a logo) is the emblem's; the orbit,
    # thin, leaves none
    near = [x for x in cores if len(x) >= 0.01 * side * side] or cores[:1]
    h = dilate(of_pixels([p for x in near for p in x], n), n, k + 1)
    emblem = bytearray(1 if m[p] and h[p] else 0 for p in range(n * n))
    return emblem, minus(m, emblem)


def control_sheet(im: Image.Image, seg: dict) -> Image.Image:
    """The picture, then its masks: tile grey, emblem white, decor orange."""
    n = seg["n"]
    out = Image.new("RGB", (2 * n + 12, n + 8), (40, 40, 40))
    out.paste(im.convert("RGBA"), (4, 4), im.convert("RGBA"))
    m = Image.new("RGB", (n, n), (0, 0, 0))
    px = m.load()
    for p in range(n * n):
        if seg["emblem"][p]:
            px[p % n, p // n] = (255, 255, 255)
        elif seg["decor"][p]:
            px[p % n, p // n] = (255, 140, 0)
        elif seg["tile"][p]:
            px[p % n, p // n] = (90, 90, 90)
    out.paste(m, (n + 8, 4))
    return out


# ── The tile's outline ──────────────────────────────────────────────────────

def edges(alpha, mask, n) -> dict:
    """Sub-pixel edge positions of an opaque shape: left and right of each row, top and bottom of
    each column (coverage summed from the middle), None where the row or column is empty."""
    a = [alpha[p] / 255 if mask[p] else 0.0 for p in range(n * n)]
    b = bbox(mask, n)
    if not b:
        return {"left": [], "right": [], "top": [], "bottom": []}
    xc, yc = (b[0] + b[2]) // 2, (b[1] + b[3]) // 2
    left, right, top, bottom = [], [], [], []
    for y in range(n):
        row = a[y * n:(y + 1) * n]
        if row[xc] < 0.5:
            left.append(None)
            right.append(None)
            continue
        left.append(xc - sum(row[:xc]))
        right.append(xc + sum(row[xc:]))
    for x in range(n):
        col = a[x::n]
        if col[yc] < 0.5:
            top.append(None)
            bottom.append(None)
            continue
        top.append(yc - sum(col[:yc]))
        bottom.append(yc + sum(col[yc:]))
    return {"left": left, "right": right, "top": top, "bottom": bottom}


def margins_of(e: dict, n: int, box) -> list:
    """[left, top, right, bottom] in px: the edge's median over the middle third of each side."""
    x0, y0, x1, y1 = box
    rows = range(y0 + (y1 - y0) // 3, y1 - (y1 - y0) // 3)
    cols = range(x0 + (x1 - x0) // 3, x1 - (x1 - x0) // 3)

    def med(values, default):
        values = [v for v in values if v is not None]
        return statistics.median(values) if values else default
    return [med((e["left"][y] for y in rows), x0), med((e["top"][x] for x in cols), y0),
            n - med((e["right"][y] for y in rows), x1), n - med((e["bottom"][x] for x in cols), y1)]


def raster_plate(p: dict, n: int) -> list:
    """Coverage of a plate's outline, pixel by pixel (0..1), without a browser."""
    ss = 8 if n <= 64 else 4
    big = Image.new("L", (n * ss, n * ss))
    pts = [(x * ss, y * ss) for x, y in theme_plate.outline_points(p, n, steps=32)]
    ImageDraw.Draw(big).polygon(pts, fill=255)
    small = big.resize((n, n), Image.BOX)
    return [v / 255 for v in small.tobytes()]


def fit_outline(im: Image.Image, seg: dict) -> dict:
    """Margins, corner shape and radius of the tile at this size, fitted on its coverage:
    {"margin": [l, t, r, b] (shares of n), "corner", "ratio" or "exponent", "error"}."""
    n = seg["n"]
    A = seg["alpha"]
    near = dilate(seg["tile"], n, 1)
    e = edges(A, near, n)
    m = margins_of(e, n, seg["box"])
    ref = [A[p] / 255 if near[p] else 0.0 for p in range(n * n)]
    w, h = n - m[0] - m[2], n - m[1] - m[3]
    zone = 0.5 * min(w, h)
    corners = []
    for y in range(n):
        for x in range(n):
            if ((x < m[0] + zone or x > n - m[2] - zone) and (y < m[1] + zone or y > n - m[3] - zone)):
                corners.append(y * n + x)
    margin = [v / n for v in m]

    def err(p):
        cov = raster_plate(p, n)
        return sum(abs(cov[q] - ref[q]) for q in corners)

    r_best, e_quad = golden(lambda r: err({"margin": margin, "ratio": r}), 0.0, 0.5, 0.002)
    x_best, e_sup = golden(lambda x: err({"margin": margin, "corner": "superellipse", "exponent": x}), 2.2, 14.0, 0.05)
    out = {"margin": [round(v, 5) for v in margin], "corner": "quadratic", "ratio": round(r_best, 4),
           "error": round(e_quad / max(1, len(corners)), 4)}
    if e_sup < 0.85 * e_quad:
        out.update({"corner": "superellipse", "exponent": round(x_best, 2), "error": round(e_sup / max(1, len(corners)), 4)})
    return out


# ── The fill: gradient stops and halos ──────────────────────────────────────

def interp(knots, colors, t) -> tuple:
    if t <= knots[0]:
        return colors[0]
    for k in range(1, len(knots)):
        if t <= knots[k]:
            a = (t - knots[k - 1]) / max(1e-9, knots[k] - knots[k - 1])
            return tuple(colors[k - 1][j] + a * (colors[k][j] - colors[k - 1][j]) for j in range(3))
    return colors[-1]


def ls_knots(knots, ts, values, weights) -> list:
    """Colors at the knots of a piecewise linear curve that fits the samples best (a light
    smoothness term keeps a knot without samples defined)."""
    k = len(knots)
    A = [[0.0] * k for _ in range(k)]
    B = [[0.0] * 3 for _ in range(k)]
    for t, v, w in zip(ts, values, weights):
        j = 1
        while j < k - 1 and t > knots[j]:
            j += 1
        a = min(1.0, max(0.0, (t - knots[j - 1]) / max(1e-9, knots[j] - knots[j - 1])))
        for (i, wi) in ((j - 1, 1 - a), (j, a)):
            for (l, wl) in ((j - 1, 1 - a), (j, a)):
                A[i][l] += w * wi * wl
            for c in range(3):
                B[i][c] += w * wi * v[c]
    lam = 1e-4 * (sum(weights) or 1)
    for i in range(k - 1):
        A[i][i] += lam
        A[i + 1][i + 1] += lam
        A[i][i + 1] -= lam
        A[i + 1][i] -= lam
    return [tuple(r) for r in solve(A, B)]


def fit_stops(ts, values, weights=None, tol: float = 0.008, max_stops: int = 6) -> list:
    """The fewest gradient stops [(offset, OKLab)] whose linear interpolation follows the
    samples within tol (OKLab distance)."""
    weights = weights or [1.0] * len(ts)
    knots = [0.0, 1.0]
    while True:
        colors = ls_knots(knots, ts, values, weights)
        errs = [dist(interp(knots, colors, t), v) for t, v in zip(ts, values)]
        worst = max(range(len(errs)), key=errs.__getitem__) if errs else None
        if worst is None or errs[worst] <= tol or len(knots) >= max_stops:
            return list(zip(knots, colors))
        t = ts[worst]
        if min(abs(t - k) for k in knots) < 0.02:
            return list(zip(knots, colors))
        knots = sorted(knots + [t])


def background_region(seg: dict, band: int | None = None, grow: int | None = None) -> bytearray:
    """The tile's plain background: the solid tile less its edge band (rim) and less the emblem
    and the decor grown by a margin (their shadow and glow)."""
    n = seg["n"]
    band = band if band is not None else max(1, round(4 * n / 256))
    grow = grow if grow is not None else max(1, round(n / 32))
    parts = union(seg["emblem"], seg["decor"])
    least = max(4, 0.06 * count(seg["solid"]))
    for b, g in ((band, grow), (band, grow // 2), (max(0, band - 1), 0), (0, 0)):
        region = minus(erode(seg["solid"], n, b), dilate(parts, n, g) if g else parts)
        if count(region) >= least:
            return region
    return region


def plate_box(margin, n) -> tuple:
    l, t, r, b = (v * n for v in margin)
    return l, t, n - l - r, n - t - b


def fill_profile(seg: dict, region, margin, angle: float = 90) -> tuple:
    """(offsets, median OKLab, pixel counts) of the background across the plate along a
    gradient at `angle` (90: row by row from the top), one bin per pixel of the plate."""
    n, lab = seg["n"], seg["lab"]
    x, y, w, h = plate_box(margin, n)
    x1, y1, x2, y2 = theme_plate.axis(x, y, x + w, y + h, angle)
    dx, dy = x2 - x1, y2 - y1
    length2 = dx * dx + dy * dy or 1.0
    nb = max(4, round(math.sqrt(length2)))
    rows = {}
    for p in range(n * n):
        if region[p]:
            t = ((p % n + 0.5 - x1) * dx + (p // n + 0.5 - y1) * dy) / length2
            rows.setdefault(min(nb - 1, max(0, int(t * nb))), []).append(lab[p])
    ts, vs, ws = [], [], []
    for r in sorted(rows):
        if len(rows[r]) >= 2 or n <= 24:
            ts.append((r + 0.5) / nb)
            vs.append(median_lab(rows[r]))
            ws.append(len(rows[r]))
    return ts, vs, ws


def fit_fill(seg: dict, margin, tol: float = 0.008, max_stops: int | None = None) -> dict:
    """The fill as gradient stops along the plate's height: {"angle": 90, "stops": [[o, hex]]},
    or a single hex when it is flat."""
    region = background_region(seg)
    n, lab = seg["n"], seg["lab"]
    max_stops = max_stops or (2 if n <= 24 else 3 if n <= 48 else 6)
    pts = [p for p in range(n * n) if region[p]]
    if not pts:
        return "#202020"
    x, y, w, h = plate_box(margin, n)
    best = None
    for angle in (90, 0, 45, 135, 60, 120, 30, 150):
        ts, vs, ws = fill_profile(seg, region, margin, angle)
        if len(ts) < 2:
            continue
        stops = fit_stops(ts, vs, ws, tol, max_stops)
        x1, y1, x2, y2 = theme_plate.axis(x, y, x + w, y + h, angle)
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy or 1.0
        knots, colors = [o for o, _ in stops], [c for _, c in stops]
        err = sum(dist(lab[p], interp(knots, colors, ((p % n + 0.5 - x1) * dx + (p // n + 0.5 - y1) * dy) / L2)) for p in pts)
        # the vertical gradient unless another angle is clearly better
        if best is None or err < best[0] * (0.85 if best[1] == 90 else 1.0):
            best = (err, angle, stops, vs)
    if best is None:
        return lab_hex(median_lab(lab[p] for p in pts))
    _, angle, stops, vs = best
    if len(stops) == 2 and dist(stops[0][1], stops[1][1]) < 0.006:
        return lab_hex(median_lab(vs))
    return {"angle": angle, "stops": [[round(o, 3), lab_hex(c)] for o, c in stops]}


def fill_lab_at(fill, t: float) -> tuple:
    """The fill's color at offset t along its own axis (a rough value for an angled fill)."""
    if isinstance(fill, str):
        return hex_lab(fill)
    stops = fill["stops"]
    return interp([s[0] for s in stops], [hex_lab(s[1]) for s in stops], t)


def fit_halos(seg: dict, margin, fill, limit: int = 2) -> list:
    """Glows the vertical gradient leaves over (a soft light at a corner, a halo behind the
    emblem): gaussians fitted on the residual, as radial layers."""
    n, lab = seg["n"], seg["lab"]
    if n < 96:
        return []
    x, y, w, h = plate_box(margin, n)
    region = background_region(seg)
    pts = [p for p in range(n * n) if region[p]][::3]
    if len(pts) < 200:
        return []
    res = {}
    for p in pts:
        base = fill_lab_at(fill, (p // n + 0.5 - y) / h)
        res[p] = tuple(lab[p][k] - base[k] for k in range(3))
    layers = []
    for _ in range(limit):
        rms0 = math.sqrt(sum(sum(v * v for v in r) for r in res.values()) / len(res))
        if rms0 < 0.015:
            break

        def fitted(params):
            ux, uy, s = params
            s = max(0.04, abs(s))
            g = {p: math.exp(-(((p % n + 0.5 - x) / w - ux) ** 2 + ((p // n + 0.5 - y) / h - uy) ** 2) / (2 * s * s)) for p in pts}
            gg = sum(v * v for v in g.values()) or 1e-9
            amp = tuple(sum(g[p] * res[p][k] for p in pts) / gg for k in range(3))
            return g, amp

        def cost(params):
            g, amp = fitted(params)
            return sum(sum((res[p][k] - g[p] * amp[k]) ** 2 for k in range(3)) for p in pts)

        best = min(((ux, uy, s) for ux in (0.15, 0.5, 0.85) for uy in (0.15, 0.5, 0.85) for s in (0.15, 0.3)), key=cost)
        params, c = nelder_mead(cost, list(best), [0.1, 0.1, 0.05], iterations=120)
        rms1 = math.sqrt(c / len(res))
        g, amp = fitted(params)
        ux, uy, s = params
        s = max(0.04, abs(s))
        # a glow on the plate (its center near it, its size the plate's at most), clearly helping
        if (rms1 > 0.8 * rms0 or math.sqrt(sum(a * a for a in amp)) < 0.02 or not -0.3 <= ux <= 1.3
                or not -0.3 <= uy <= 1.3 or s > 0.8):
            break
        alpha0 = 0.75
        base = fill_lab_at(fill, uy)
        color = lab_hex(tuple(base[k] + amp[k] / alpha0 for k in range(3)))
        layers.append({"type": "radial", "cx": round(ux, 3), "cy": round(uy, 3), "r": round(3 * s, 3),
                       "stops": [[o, color, round(alpha0 * math.exp(-(3 * o) ** 2 / 2), 3) if o < 1 else 0]
                                 for o in (0, 0.2, 0.4, 0.6, 0.8, 1)]})
        for p in pts:
            res[p] = tuple(res[p][k] - g[p] * amp[k] for k in range(3))
    return layers


# ── The rim ─────────────────────────────────────────────────────────────────

def rings(seg: dict, depth: int = 4) -> list:
    """The solid tile's border, one pixel ring per depth."""
    n = seg["n"]
    layers = [seg["solid"]]
    for _ in range(depth):
        layers.append(erode(layers[-1], n, 1))
    return [minus(layers[k], layers[k + 1]) for k in range(depth)]


def side_of(x, y, box) -> str | None:
    x0, y0, w, h = box
    u, v = (x + 0.5 - x0) / w, (y + 0.5 - y0) / h
    if 0.25 < u < 0.75:
        return "top" if v < 0.25 else "bottom" if v > 0.75 else None
    if 0.25 < v < 0.75:
        return "left" if u < 0.25 else "right" if u > 0.75 else None
    return None


def rim_deviation(seg: dict, margin, fill, depth: int = 3) -> dict:
    """{side: [mean lightness of the ring at depth k minus the fill's]} for k < depth."""
    n, lab = seg["n"], seg["lab"]
    box = plate_box(margin, n)
    out = {s: [[] for _ in range(depth)] for s in ("top", "bottom", "left", "right")}
    emblem = dilate(union(seg["emblem"], seg["decor"]), n, 1)
    for k, ring in enumerate(rings(seg, depth)):
        for p in range(n * n):
            if ring[p] and not emblem[p]:
                s = side_of(p % n, p // n, box)
                if s:
                    out[s][k].append(lab[p][0] - fill_lab_at(fill, (p // n + 0.5 - box[1]) / box[3])[0])
    return {s: [statistics.mean(v) if v else 0.0 for v in ks] for s, ks in out.items()}


def fit_rim(seg: dict, margin, fill) -> dict | None:
    """A hairline along the outline lighter (or darker) than the fill: its width (px at 256), its
    color and its opacity on top, on the sides and at the bottom; None when there is none."""
    n = seg["n"]
    dev = rim_deviation(seg, margin, fill)
    first = {s: v[0] for s, v in dev.items()}
    strongest = max(first.values(), key=abs)
    if abs(strongest) < 0.012:
        return None
    light = strongest > 0
    # the effective width: how far in the light (or the dark) still reaches, ring by ring
    strong = [s for s in dev if abs(dev[s][0]) >= 0.012]
    width = statistics.mean(min(3.0, max(1.0, sum(max(0.0, v * (1 if light else -1)) for v in dev[s]) /
                                         abs(dev[s][0]))) for s in strong)
    x, y, w, h = plate_box(margin, n)

    def opacity(s):
        base = fill_lab_at(fill, 0.0 if s == "top" else 1.0 if s == "bottom" else 0.5)[0]
        room = (1.0 - base) if light else base
        return round(min(1.0, max(0.0, (first[s] if light else -first[s]) / max(0.05, room))), 3)
    out = {"width": round(width * 256 / n, 3), "color": "#FFFFFF" if light else "#000000", "top": opacity("top"),
           "sides": round((opacity("left") + opacity("right")) / 2, 3), "bottom": opacity("bottom"), "band": 0.05}
    if abs(opacity("left") - opacity("right")) > 0.02:
        out.update({"left": opacity("left"), "right": opacity("right")})
    return out


def fit_shadow(im: Image.Image, seg: dict) -> dict | None:
    """A drop shadow under the tile: half-transparent pixels below it."""
    n, A = seg["n"], seg["alpha"]
    near = dilate(seg["tile"], n, max(1, n // 128))
    x0, y0, x1, y1 = seg["box"]
    soft = [p for p in range(n * n) if 8 < A[p] <= 250 and not near[p]]
    below = [p for p in soft if p // n >= y1 - 1]
    if len(below) < max(4, 0.003 * count(seg["solid"])) or len(below) < 2 * (len(soft) - len(below)):
        return None
    extent = max(p // n for p in below) - y1 + 1
    al = sorted(A[p] for p in below)
    return {"color": "#000000", "opacity": round(min(0.6, al[int(0.9 * (len(al) - 1))] / 255 * 1.1), 2),
            "dy": round(max(1, extent) / n / 3, 3), "blur": round(max(1, extent) / n / 3, 3)}


# ── The emblem ──────────────────────────────────────────────────────────────

def emblem_box(seg: dict, margin) -> dict | None:
    """Box, area and center of the emblem as shares of the plate's side."""
    n = seg["n"]
    b = bbox(seg["emblem"], n)
    if not b:
        return None
    x, y, w, h = plate_box(margin, n)
    side = min(w, h)
    bw, bh = b[2] - b[0], b[3] - b[1]
    return {"area": round(bw * bh / side ** 2, 4), "box": round(max(bw, bh) / side, 4),
            "center": [round(((b[0] + b[2]) / 2 - (x + w / 2)) / side, 4), round(((b[1] + b[3]) / 2 - (y + h / 2)) / side, 4)],
            "pixels": b}


def emblem_paint(seg: dict) -> dict:
    """The emblem's paint: a gradient {angle, stops} along the direction its lightness changes
    most, or a single color."""
    n, lab = seg["n"], seg["lab"]
    full = membership(seg)          # its plain pixels only: an anti-aliased edge is half background
    pts = [p for p in range(n * n) if full[p] >= 0.8 and seg["emblem"][p]] or [p for p in range(n * n) if seg["emblem"][p]]
    if not pts:
        return {"color": "#FFFFFF"}
    xs, ys = [p % n + 0.5 for p in pts], [p // n + 0.5 for p in pts]
    mx, my = statistics.mean(xs), statistics.mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs) or 1e-9
    syy = sum((y - my) ** 2 for y in ys) or 1e-9
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxl = sum((x - mx) * lab[p][0] for x, p in zip(xs, pts))
    syl = sum((y - my) * lab[p][0] for y, p in zip(ys, pts))
    det = sxx * syy - sxy * sxy or 1e-9
    gx, gy = (syy * sxl - sxy * syl) / det, (sxx * syl - sxy * sxl) / det
    angle = math.degrees(math.atan2(gy, gx)) if (gx or gy) else 90.0
    angle = round(angle / 5) * 5          # a round angle: stops are refitted along it anyway
    b = bbox(seg["emblem"], n)
    a = math.radians(angle)
    ux, uy = math.cos(a), math.sin(a)
    ecx, ecy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    half = abs((b[2] - b[0]) / 2 * ux) + abs((b[3] - b[1]) / 2 * uy) or 1
    bins = {}
    nb = 24 if n >= 96 else 8
    for x, y, p in zip(xs, ys, pts):
        t = min(1.0, max(0.0, 0.5 + ((x - ecx) * ux + (y - ecy) * uy) / (2 * half)))
        bins.setdefault(min(nb - 1, int(t * nb)), []).append(lab[p])
    ts = [(k + 0.5) / nb for k in sorted(bins) if len(bins[k]) >= 2]
    vs = [median_lab(bins[k]) for k in sorted(bins) if len(bins[k]) >= 2]
    ws = [len(bins[k]) for k in sorted(bins) if len(bins[k]) >= 2]
    if len(vs) < 2 or max(dist(v, w) for v in vs for w in vs) < 0.03:
        return {"color": lab_hex(median_lab(lab[p] for p in pts))}
    stops = fit_stops(ts, vs, ws, tol=0.012, max_stops=5)
    return {"gradient": {"angle": angle, "stops": [[round(o, 3), lab_hex(c)] for o, c in stops]}}


def emblem_shadow(seg: dict, margin, fill) -> dict | None:
    """A shadow below the emblem: the background just under its lower edges darker than the fill."""
    n, lab = seg["n"], seg["lab"]
    emb = seg["emblem"]
    x, y, w, h = plate_box(margin, n)
    s0, s1 = max(1, round(n / 128)), max(2, round(n / 40))
    other = dilate(seg["decor"], n, 1)
    diffs = []
    for p in range(n * n):
        if not emb[p] or (p + n < n * n and emb[p + n]):
            continue
        for k in range(s0, s1 + 1):
            q = p + k * n
            if q < n * n and seg["solid"][q] and not emb[q] and not other[q]:
                diffs.append(lab[q][0] - fill_lab_at(fill, (q // n + 0.5 - y) / h)[0])
    if len(diffs) < 10:
        return None
    d = statistics.median(diffs)
    if d > -0.012:
        return None
    return {"color": "#000000", "opacity": round(min(0.8, max(0.15, -d * 5)), 2), "dy": 0.012, "blur": 0.018, "from": 32}


def trace_emblem(im: Image.Image, seg: dict, folder, label: str, override: bool = False, bias: float = 0.0) -> dict:
    """The emblem's mask vectorized (vtracer, at 1024 px) into an emblem folder: master.svg
    (viewBox = the emblem's box) and emblem.json; with override, <size>.svg instead, the drawing
    the model holds at that size (in its pixels, data-box its box), for a size its publisher drew
    apart. Returns the box in pixels of the picture."""
    try:
        import vtracer
    except ImportError:
        raise SystemExit("vtracer is needed to trace the model's emblem: python -m pip install --user vtracer")
    n = seg["n"]
    k = 1024 // n
    # a ramp centered on the segmentation's threshold: the traced outline is the mask's own
    # (a small image, blurred by its own anti-aliasing, is traced at half its emblem's contrast
    # instead, so that thin strokes and the gaps between them stay apart)
    thr, dev, near = seg["threshold"], seg["dev"], dilate(seg["emblem"], n, 1)
    if override:
        core = [dev[p] for p in range(n * n) if seg["emblem"][p]]
        full = sorted(core)[int(0.9 * (len(core) - 1))] if core else 1.0
        soft = [min(1.0, max(0.0, dev[p] / full)) if near[p] else 0.0 for p in range(n * n)]
    else:
        # bias > 0 thickens the outline a little (the comparison found the render thinner)
        soft = [min(1.0, max(0.0, 0.5 + bias + (dev[p] - thr) / (2 * thr))) if near[p] else 0.0 for p in range(n * n)]
    m = Image.frombytes("L", (n, n), bytes(round(255 * v) for v in soft))
    m = m.resize((n * k, n * k), Image.BICUBIC).filter(ImageFilter.GaussianBlur(k / (8 if override else 4)))
    m = m.point(lambda v: 255 if v >= 128 else 0)
    big = Image.new("RGBA", m.size, (255, 255, 255, 255))
    big.paste((0, 0, 0, 255), (0, 0), m)
    svg = vtracer.convert_pixels(big.tobytes(), big.width, big.height, vtracer.Config.bw())
    import re
    paths = re.findall(r'<path d="([^"]+)"(?: transform="([^"]*)")?', svg)
    b = m.getbbox()
    if not paths or not b:
        raise ValueError("the emblem could not be traced")
    body = "".join(f'<path fill-rule="evenodd" d="{d}"' + (f' transform="{t}"' if t else "") + "/>" for d, t in paths)
    folder.mkdir(parents=True, exist_ok=True)
    if override:
        bx = [round(v / k, 3) for v in b]
        (folder / f"{n}.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" data-box="{bx[0]} {bx[1]} {bx[2]} {bx[3]}">\n'
            f"  <!-- {label} at {n} px: traced from the model's own {n} px image, which its publisher drew apart. -->\n"
            f'  <g id="shape" transform="scale({1 / k})">{body}</g>\n</svg>\n', encoding="utf-8")
        return {"box": bx, "paths": len(paths)}
    (folder / "master.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{b[0]} {b[1]} {b[2] - b[0]} {b[3] - b[1]}">\n'
        f"  <!-- {label}: traced from the model's own {n} px image enlarged to {n * k} px (vtracer). The style decides "
        f"the colors: do not add any fill attribute. -->\n  <g id=\"shape\">{body}</g>\n</svg>\n", encoding="utf-8")
    import json
    (folder / "emblem.json").write_text(json.dumps({"name": folder.name, "description": f"{label}, traced by "
                                                    "theme_from_source.py clone", "license": "the model's", "pixels": {}},
                                                   indent=2) + "\n", encoding="utf-8")
    return {"box": [v / k for v in b], "paths": len(paths)}


# ── Decor: primitives fitted on its components ─────────────────────────────

def fit_conic(points) -> dict | None:
    """Ellipse through points (x, y): least squares on A x^2 + B xy + C y^2 + D x + E y = 1."""
    A = [[0.0] * 5 for _ in range(5)]
    B = [[0.0] for _ in range(5)]
    for x, y in points:
        phi = (x * x, x * y, y * y, x, y)
        for i in range(5):
            for j in range(5):
                A[i][j] += phi[i] * phi[j]
            B[i][0] += phi[i]
    a, b, c, d, e = (v[0] for v in solve(A, B))
    det = 4 * a * c - b * b
    if det <= 0:
        return None
    x0, y0 = (b * e - 2 * c * d) / det, (b * d - 2 * a * e) / det
    f0 = (d * x0 + e * y0) / 2 - 1
    th = 0.5 * math.atan2(b, a - c)
    co, si = math.cos(th), math.sin(th)
    a2 = a * co * co + b * co * si + c * si * si
    c2 = a * si * si - b * si * co + c * co * co
    if -f0 / a2 <= 0 or -f0 / c2 <= 0:
        return None
    rx, ry = math.sqrt(-f0 / a2), math.sqrt(-f0 / c2)
    angle = math.degrees(th)
    if ry > rx:
        rx, ry, angle = ry, rx, angle + 90
    angle = (angle + 90) % 180 - 90
    return {"cx": x0, "cy": y0, "rx": rx, "ry": ry, "angle": angle}


def ribbon_points(L: dict, half: str, n: int, side: float, origin: tuple) -> list:
    """A ribbon's half as a polygon in pixels (L in shares of the side, origin the plate's top left)."""
    shape = {**L, "rx": L["rx"], "ry": L["ry"], "width": L["width"]}
    a = math.radians(L["angle"])
    co, si = math.cos(a), math.sin(a)
    ox, oy = origin
    cx, cy = ox + L["cx"] * side, oy + L["cy"] * side
    return [(cx + side * (u * co - v * si), cy + side * (u * si + v * co))
            for u, v in theme_plate.ribbon_polygon(shape, half, steps=40)]


def half_arc(pts) -> dict | None:
    """An orbit seen by its front half only: its two ends (the extremes along the points' main
    direction) give the center and the long axis, its depth below that chord the short one."""
    if len(pts) < 20:
        return None
    mx, my = statistics.mean(u for u, _ in pts), statistics.mean(v for _, v in pts)
    sxx = sum((u - mx) ** 2 for u, _ in pts)
    syy = sum((v - my) ** 2 for _, v in pts)
    sxy = sum((u - mx) * (v - my) for u, v in pts)
    th = 0.5 * math.atan2(2 * sxy, sxx - syy)
    co, si = math.cos(th), math.sin(th)
    proj = [((u - mx) * co + (v - my) * si, -(u - mx) * si + (v - my) * co, u, v) for u, v in pts]
    lo, hi = min(proj), max(proj)
    cx, cy = (lo[2] + hi[2]) / 2, (lo[3] + hi[3]) / 2
    rx = math.hypot(hi[2] - lo[2], hi[3] - lo[3]) / 2
    depth = [-(u - cx) * si + (v - cy) * co for _, _, u, v in proj]
    ry = abs(statistics.median(sorted(depth, key=abs)[-max(3, len(depth) // 10):]))
    if rx < 0.1 or ry < 0.01:
        return None
    return {"cx": cx, "cy": cy, "rx": rx, "ry": min(ry, 0.9 * rx), "angle": math.degrees(th)}


def iou(a, b, where=None) -> float:
    both = either = 0
    for p in range(len(a)):
        if where is not None and not where[p]:
            continue
        x, y = a[p], b[p]
        both += x and y
        either += x or y
    return both / either if either else 1.0


def fit_ribbon(comp, seg: dict, margin) -> dict | None:
    """An orbit: an ellipse fitted on the component, refined (Nelder-Mead) for the overlap of the
    ribbon drawn with it and the component, outside the emblem. None when it is no ellipse."""
    n, lab = seg["n"], seg["lab"]
    x, y, w, h = plate_box(margin, n)
    side = min(w, h)
    pts = [((p % n + 0.5 - x) / side, (p // n + 0.5 - y) / side) for p in comp]
    starts = []
    e = fit_conic(pts[::max(1, len(pts) // 3000)])
    if e and 0.15 < e["rx"] < 1.0 and 0.02 < e["ry"] < e["rx"]:
        starts.append(e)
    chord = half_arc(pts)
    if chord:
        starts.append(chord)
    if not starts:
        return None
    e = starts[0]
    target = of_pixels(comp, n)
    outside = bytearray(1 - v for v in dilate(seg["emblem"], n, 1))
    co, si = math.cos(math.radians(e["angle"])), math.sin(math.radians(e["angle"]))
    upper = sum(1 for (u, v) in pts if -(u - e["cx"]) * si + (v - e["cy"]) * co < 0)
    back_seen = upper > 0.15 * (len(pts) - upper)

    def model(params):
        cx, cy, rx, ry, angle, width, taper = params
        L = {"cx": cx, "cy": cy, "rx": abs(rx), "ry": abs(ry), "angle": angle, "width": max(0.004, abs(width)),
             "taper": min(0.9, max(0.0, taper))}
        m = polygon_mask(ribbon_points(L, "front", n, side, (x, y)), n)
        if back_seen:
            m = union(m, polygon_mask(ribbon_points(L, "back", n, side, (x, y)), n))
        return L, m

    def cost(params):
        _, m = model(params)
        return 1 - iou(m, target, outside)

    best = None
    for e in starts:
        width0 = max(0.01, min(0.12, len(comp) / (side * side) / (math.pi * (e["rx"] + e["ry"]) * (1 if back_seen else 0.5))))
        start = [e["cx"], e["cy"], e["rx"], e["ry"], e["angle"], width0, 0.03]
        params, c = nelder_mead(cost, start, [0.02, 0.02, 0.03, 0.02, 4, width0 * 0.4, 0.02], iterations=260)
        if best is None or c < best[1]:
            best = (params, c)
    params, c = best
    L, m = model(params)
    front = polygon_mask(ribbon_points(L, "front", n, side, (x, y)), n)
    back = polygon_mask(ribbon_points(L, "back", n, side, (x, y)), n)

    def strength(mask):
        vals = [seg["lab"][p] for p in comp if mask[p]]
        return len(vals), vals
    nf, fv = strength(front)
    nb, bv = strength(back)
    L["back"] = round(min(1.0, nb / max(1, nf)), 2) if back_seen else 0.0
    # colors along its length, from the component's pixels in the front half
    a = math.radians(L["angle"])
    bins = {}
    for p in comp:
        if not front[p]:
            continue
        u = ((p % n + 0.5 - x) / side - L["cx"]) * math.cos(a) + ((p // n + 0.5 - y) / side - L["cy"]) * math.sin(a)
        t = min(0.999, max(0.0, (u / L["rx"] + 1) / 2))
        bins.setdefault(int(t * 5), []).append(lab[p])
    if len(bins) >= 2:
        L["stops"] = [[round((k + 0.5) / 5, 2), lab_hex(median_lab(v)), 0.95] for k, v in sorted(bins.items())]
        L["stops"][0][0], L["stops"][-1][0] = 0, 1
    else:
        c0 = lab_hex(median_lab(lab[p] for p in comp))
        L["stops"] = [[0, c0, 0.95], [1, c0, 0.95]]
    L = {"type": "ribbon", **{k: round(v, 4) if isinstance(v, float) else v for k, v in L.items()}}
    return {"layer": L, "iou": round(1 - c, 3)}


def fit_blob(comp, seg: dict, margin) -> dict:
    """A glow or a spot: a radial layer of its color around its centroid."""
    n, lab = seg["n"], seg["lab"]
    x, y, w, h = plate_box(margin, n)
    side = min(w, h)
    cx = statistics.mean(p % n + 0.5 for p in comp)
    cy = statistics.mean(p // n + 0.5 for p in comp)
    r = math.sqrt(len(comp) / math.pi)
    disk = bytearray(1 if math.hypot(p % n + 0.5 - cx, p // n + 0.5 - cy) <= r else 0 for p in range(n * n))
    color = lab_hex(median_lab(lab[p] for p in comp))
    return {"layer": {"type": "radial", "cx": round((cx - x) / w, 4), "cy": round((cy - y) / h, 4),
                      "r": round(1.6 * r / side, 4), "stops": [[0, color, 0.85], [0.6, color, 0.5], [1, color, 0]]},
            "iou": round(iou(disk, of_pixels(comp, n)), 3)}


def fit_decor(seg: dict, margin) -> list:
    """[{"layer", "iou", "pixels"}] for each component of the decor large enough to matter."""
    n = seg["n"]
    side = seg["side"]
    out = []
    comps = components(seg["decor"], n)
    every = [p for c in comps for p in c]
    b = bbox(seg["decor"], n)
    if b and (b[2] - b[0] > 0.6 * side or b[3] - b[1] > 0.6 * side) and len(every) >= 0.004 * side * side:
        # pieces of one orbit (its two ends on each side of the emblem): one ribbon for all
        fit = fit_ribbon(every, seg, margin)
        if fit and fit["iou"] >= 0.6:
            out.append({**fit, "pixels": len(every)})
            x, y, w, h = plate_box(margin, n)
            band = dilate(polygon_mask(ribbon_points(fit["layer"], "front", n, min(w, h), (x, y)), n), n, 1)
            comps = [c for c in comps if sum(1 for p in c if band[p]) < 0.5 * len(c)]
    for comp in comps:
        if len(comp) < 0.002 * side * side:
            continue
        fit = fit_ribbon(comp, seg, margin)
        blob = fit_blob(comp, seg, margin)
        best = fit if fit and fit["iou"] >= blob["iou"] else blob
        out.append({**best, "pixels": len(comp)})
    return out
