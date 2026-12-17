"""Procedural glass, metallic finishes and Mosaic. Imported only when NumPy is needed."""

import random
from math import pi

import engine
import numpy as np
from PIL import Image, ImageFilter



def clip(t):
    return np.clip(t, 0, 1)


def channel(a):
    """Broadcast a scalar field across RGB channels."""
    return a[..., None] if isinstance(a, np.ndarray) and a.ndim == 2 else a


def col(s):
    return np.array(list(bytes.fromhex(s)), np.float32) / 255 if isinstance(s, str) else s


def mix(a, b, t):
    a = col(a)
    b = col(b)
    return a + (b - a) * channel(clip(t))


def rgb(a):
    return np.uint8(clip(a) * 255 + 0.5)


def blur(a, r):
    return np.asarray(Image.fromarray(rgb(a)).filter(ImageFilter.GaussianBlur(r)), np.float32) / 255


def rim(a, r):
    m = Image.fromarray(rgb(a))
    return np.asarray(m.filter(ImageFilter.MaxFilter(2 * r + 1)), np.float32) / 255


def sq(x, y, s, r):
    a = abs(x) - s + r
    b = abs(y) - s + r
    return np.hypot(np.maximum(a, 0), np.maximum(b, 0)) + np.minimum(np.maximum(a, b), 0) - r


def gauss(x, c, w):
    return np.exp(-(((x - c) / w) ** 2))


def ramp(t, palette):
    cs = palette.split()
    c = col(cs[0])
    for j in range(len(cs) - 1):
        c = mix(c, cs[j + 1], clip(t) * (len(cs) - 1) - j)
    return c


def field(x, y, seed=5):
    u, v = np.floor(x), np.floor(y)
    a = x - u
    b = y - v
    a *= a * (3 - 2 * a)
    b *= b * (3 - 2 * b)

    def h(k, l):
        q = (u + k) * 0.113 + (v + l) * 1.781 + seed
        return np.mod(np.sin(q * 7.83) * 4571.75, 1)

    return ((1 - a) * h(0, 0) + a * h(1, 0)) * (1 - b) + ((1 - a) * h(0, 1) + a * h(1, 1)) * b


def supersample(n):
    return 2 if n >= 96 else 4


def frame(n, f, alpha):
    return (
        Image.fromarray(np.dstack((rgb(f), rgb(alpha))))
        .convert("RGBa")
        .reduce(supersample(n))
        .convert("RGBA")
    )


class Mosaic:
    """Shade staggered tesserae around the supersampled vector mask."""

    def __init__(self, n, i, mark):
        self.n = n
        self.i = i
        self.m = mark
        self.tiny = n <= 24
        self.res = (n - 2 * engine.tile_margin(n)) * supersample(n)
        self.u = self.res * 0.01
        self.y, self.x = (np.indices(mark.shape, dtype=np.float32) + 0.5 - mark.shape[0] * 0.5) / self.u
        self.t = np.arctan2(self.y, self.x)
        self.noise = np.random.default_rng(413 + i).standard_normal(self.x.shape, dtype=np.float32)

    def edge(self, a):
        return clip(0.5 - a * self.u)

    def render(self):
        x, y, m = self.x, self.y, self.m
        d = sq(x, y, 49.8, 17)
        alpha = self.edge(d)
        # A curved field of staggered tesserae with a double border and separate gold bed.
        a, b, c = [
            "3f0e2c b32344 f77855",
            "1a144a 6737a4 b466dc",
            "17155c 5245be c383fb",
            "041740 005eab 23e0f9",
            "012c35 058985 4af4c9",
            "0b223c 3c5a89 94caeb",
        ][self.i].split()
        rnd = self.noise
        flow = x * 0.16 + 1.6 * np.cos(y * 0.073) + 0.67 * np.sin(x * 0.071)
        v = (y - 0.16 * x) * 0.18 + 1.14 * np.sin(x * 0.117 + y * 0.025) + 0.45 * np.cos(0.07 * y)
        if self.n <= 48:
            flow *= 0.6
            v *= 0.55
        u = flow + 0.5 * (np.floor(v) % 2)
        border = d > -9.4
        t = np.where(abs(x) > abs(y), y, x)
        v = np.where(border, (d + 0.2) / 4.6, v)
        u = np.where(border, (t + d * 0.3) / 4.9, u)
        gr = field(np.floor(u) * 1.7, np.floor(v) * 1.96)
        w = 1.5 * np.abs(u % 1 - 0.5) + 0.15 * np.abs(v % 1 - 0.5)
        fg = clip(0.51 + 0.84 * (gr - 0.5) + 0.17 * np.sin(self.t * 4) + 0.03 * rnd)
        f = ramp(fg, a + " " + b + " " + c)
        f = mix(f, ramp(0.2 + 0.81 * gr, "834319 efac38 fff3a8"), (d > -4.7) * 0.98)
        f = mix(f, "fbdb81", self.edge(abs(d + 9.7) - 0.38))
        glyph = ramp(0.37 + 0.62 * gr + 0.05 * rnd, "d58521 ffcf52 fff8ca fff9ea")
        if self.n <= 48:
            glow = mix(a, b, 0.55 + 0.23 * np.cos(self.t * 7))
            f = mix(f, glow, clip((-d - 7) / 6) * (0.58 if not self.tiny else 0.88))
            glyph = col("fff4c0")
            if self.n >= 32:
                joint = clip((np.maximum(abs(u % 1 - 0.5), abs(v % 1 - 0.5)) - 0.386) * 12)
                f = mix(f, "120d23", joint * 0.48)
                f = mix(f, "1d0b1c", rim(m, 1) * 0.52)
        else:
            grout = np.maximum(abs(u % 1 - 0.5), abs(v % 1 - 0.5))
            seam = clip((grout - 0.414) * 16)
            f += channel(
                0.27 * gauss(v % 1, 0.12, 0.04)
                + 0.17 * gauss(u % 1, 0.10, 0.043)
                - 0.21 * gauss(v % 1, 0.88, 0.04)
            )
            f = mix(f, "170e21", seam * 0.94)
            f = mix(f, "1b0f24", rim(m, max(1, round(1.2 * self.u))))
            f = mix(f, "ffca59", rim(m, max(1, round(0.33 * self.u))))
            glyph = mix(glyph, "b56b2c", seam * 0.71)
            glyph += channel(gauss(w, 0.5, 0.21) * 0.065)
        f = mix(f, glyph, m)
        f = mix(f, "f5cb6b", self.edge(abs(d + 0.69) - 0.43))
        return frame(self.n, f, alpha)


def patine(buffer, strength):
    """Weathered copper with less fine grain on small Windows icons."""
    data = np.asarray(buffer, dtype=np.float32) / 255
    n = len(data)
    source = data[:, :, :3]
    y, x = (np.indices((n, n), dtype=np.float32) + 0.5 - n * 0.5) / (n - 2 * engine.tile_margin(n)) * 2
    level = clip((n - 20) / 64)
    z = 0.24 * source[:, :, 0] + 0.68 * source[:, :, 1] + 0.08 * source[:, :, 2]
    d = sq(x, y, 1, 0.42)
    dy, dx = np.gradient(z)
    edges = clip(np.hypot(dx, dy) * 3.2)
    noise = np.random.default_rng(103).standard_normal(z.shape, dtype=np.float32)
    weather = (
        field(x * 3.1, y * 3.1, 2) * 0.46
        + field(x * 8, y * 8, 6) * 0.31
        + field(x * 30, y * 30, 14) * 0.23
    )
    edge = blur(edges, max(n * 0.01, 0.6))
    ox = clip((weather + 0.25 * edge + 0.23 * gauss(d, -0.09, 0.16) - 0.46) * 6.8)
    corrosion = ramp(weather + 0.09 * noise * level, "092321 0c3935 0e655b 319e88 9dcc9e")
    copper = ramp(
        z * 0.81 + 0.095 * (1 - weather) + 0.055 * noise * level,
        "27110e 612611 b95e34 e99759 ffe3ae fff2ca",
    )
    f = mix(copper, corrosion, ox * clip(1.43 - z * 2.15) * (0.43 + 0.49 * level))
    f = mix(f, source, 0.13)
    f += channel(0.42 * (dx + dy) * level + 0.08 * gauss(d, -0.034, 0.022))
    return source + (f - source) * (strength * .87 if n <= 24 else strength)


def render_mosaic(n, palette, mask):
    alpha = np.asarray(mask.getchannel("A"), np.float32) / 255
    return Mosaic(n, palette, alpha).render()
