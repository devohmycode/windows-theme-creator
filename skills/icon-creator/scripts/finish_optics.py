"""Front-facing optical finishes for generated icon frames. No texture assets."""
from functools import lru_cache

import numpy as np
from PIL import Image, ImageFilter

import atelier_materials
import engine


def unit(x):
    return np.clip(x, 0, 1)


def mix(a, b, t):
    return a + (b - a) * t


def rgb(r, g, b):
    return np.array([r, g, b], dtype=np.float32)


def bell(x, width):
    return np.exp(-np.square(x / width))


def smooth(x):
    t = unit(x)
    return t * t * (3 - 2 * t)


def blur(channel, radius):
    image = Image.fromarray((unit(channel[..., 0]) * 255 + .5).astype("uint8"))
    data = image.filter(ImageFilter.GaussianBlur(radius))
    return np.asarray(data, dtype=np.float32)[..., None] / 255


def field(rng, w, h, n):
    small = Image.fromarray(rng.standard_normal((h, w), dtype=np.float32))
    return np.asarray(small.resize((n, n), Image.Resampling.BICUBIC))[..., None]


@lru_cache(maxsize=10)
def water(n):
    """Trace refracted rays of a rippled surface, accumulating light at folds."""
    scale = max(260, min(1024, n * 2))
    side = int(scale * 1.4)
    t = (np.arange(side, dtype=np.float32) - side / 2) / scale
    y, x = t[:, None], t[None, :]
    dx = np.zeros((side, side), np.float32)
    dy = np.zeros_like(dx)
    rng = np.random.default_rng(91)
    for i in range(15):
        a = i * 2.4
        f = rng.uniform(13, 36) if i < 10 else rng.uniform(38, 64)
        u, v = np.cos(a), np.sin(a) * 1.36
        slope = np.sin(f * (u * x + v * y) + rng.uniform(0, 6.28)) * (.015 if i < 10 else .003)
        dx += u * slope
        dy += v * slope
    ix, iy = [np.floor((p + .5) * scale).astype(int) for p in (dx + x, dy + y)]
    keep = (ix >= 0) & (iy >= 0) & (ix < scale) & (iy < scale)
    rays = np.bincount((iy * scale + ix)[keep], minlength=scale * scale)
    caustic = Image.fromarray(np.minimum(255, rays.reshape(scale, scale) * 29).astype("uint8"))
    caustic = caustic.filter(ImageFilter.GaussianBlur(.0017 * scale))
    light = caustic.resize((n, n), Image.Resampling.LANCZOS)
    return np.asarray(light, dtype=np.float32)[..., None] / 255


class Surface:
    def __init__(self, source):
        data = np.asarray(source, dtype=np.float32) / 255
        self.n = n = len(data)
        t = (np.arange(n, dtype=np.float32) + .5) * (2 / n) - 1
        self.x, self.y = x, y = t[None, :, None], t[:, None, None]
        r = np.sqrt(x*x + y*y)
        self.color = c = data[..., :3]
        self.light = l = np.sum(c * rgb(.24, .65, .11), axis=2, keepdims=True)
        self.s = smooth((n - 16) / 72)
        self.alpha = a = data[..., 3:]
        rim = unit(2.2 * (a - blur(a, max(.7, n * .011))))
        self.bevel = unit(2.3 * (a - blur(a, max(.75, n * .034))))
        side = unit((r - .27) * 1.48)
        protect = 1 - .7 * (1-side) * smooth((l-.58)*3)
        self.cover = (.42 + .58 * side) * protect
        h = blur(l * a, max(.56, n * .006))
        gy, gx = np.gradient(h, axis=(0, 1))
        self.edge = unit(np.hypot(gx, gy) * n * .07)
        self.glint = unit((.58 * gx + gy) * n * .052)
        self.key = .5 - .5 * np.sin(.9*x + 1.55*y)
        self.spec = rim * (.12 + .8 * self.key) + self.glint * .6


    def caustique(self):
        light = water(self.n)
        glow = blur(light, self.n * .016)
        energy = (.74*light + .47*glow) * (.84+.16*self.s)
        aqua = rgb(.39, 1, .95)
        c = self.color * rgb(.79, .92, .99)
        c = mix(c, c * aqua + rgb(0, .13, .16), .46*self.cover)
        c += (.12*self.bevel + energy*1.19) * self.cover * (aqua - .37*c)
        return c + .29*self.spec + .27*light*light

    def anodisation(self):
        x,y,n = self.x, self.y, self.n
        t = x*.64 + y - .12*x*x
        satin = .43*bell(t+.59,.28) + .28*bell(t-.78,.20) + .12*bell(t-.43,.12)
        shadow = .17*bell(t+.14,.26) + .20*bell(t-.97,.24)
        rng = np.random.default_rng(3871)
        grain = field(rng, 9,n,n)*.028 + field(rng, 60,n,n)*.022
        sheen = satin - shadow + grain * self.s
        c = self.color
        chroma = (c-self.light)*1.13
        tint = unit(.64 + chroma*.92 + rgb(-.08,.015,.11)*np.sin(4*t))
        metal = .85*self.light + .068 + chroma*.87
        return metal + sheen*(.66 + .34*self.cover)*tint + .44*self.spec - .10*self.edge

    def laque(self):
        x,y = self.x,self.y
        u = y + .34*x + .17*x*x + .12*self.bevel
        window = smooth((-u-.34)*58)
        strip = window*(.026+.24*bell(u+.34, .27)) + .29*bell(u+.35, .012)
        left = x + .096*y - .17*y*y
        strip += (.48*bell(left+.81, .027) + .185*bell(left+.73,.014))*bell(y+.4,.51)
        strip += .16*bell(u-.74, .11)*smooth(.9+x)
        edge = .48*self.bevel*bell(self.bevel-.56,.19) * (.35+self.key)
        c = unit(self.color**1.34*1.04 + .13*(self.color-self.light))
        shine = (.93*strip*self.cover + .68*self.spec + edge + .09*self.glint)
        return c + (rgb(.91,.97,1)-.79*c)*shine

    def vernis(self, materials=None):
        """A semi-gloss clear coat. PCB supplies separate trace, solder and gold coverage."""
        x, y, n = self.x, self.y, self.n
        # A softbox reflected in the slightly curved resin, interrupted by raised features.
        u = y + .33*x + .18*x*x + .08*self.bevel
        panel = smooth((-.31-u) * min(45, n*.45)) * (.03 + .18*bell(u+.37, .35))
        strip = .13*bell(u+.34, .018) + .09*bell(u-.77, .12)
        side = .18*bell(x+.82+.12*y-.16*y*y, .046) * bell(y+.42, .62)
        rim = unit(2.2*(self.alpha - blur(self.alpha, max(.6, n*.012))))
        gloss = (panel + strip + side)*(.42 + .58*self.cover) + rim*(.08 + .48*self.key)
        c = self.color
        resin = c**1.15 * (.86 + .15*self.key) + .045*(c-self.light)
        resin += gloss * (rgb(.87, .95, 1) - .72*resin)
        if materials is None:
            # Keep the original palette on other styles. Raise only the printed detail.
            return resin + (.28*self.glint - .085*self.edge) * (1 - .5*self.light)

        # A broad fill light separates the dark solder mask from a dark desktop.
        # Retain color on the shadow side and leave the bright silkscreen alone.
        power = np.sqrt(np.sum(c*c*rgb(.213, .715, .072), axis=2, keepdims=True))
        level = .255 + .285*self.key - .068*smooth(2*self.key - 1)
        # Preserve the dark drill holes. Smaller drawings have no metallic traces.
        compact = 1 - smooth((n-20)/20)
        fill = unit(level + .116*compact - .84*power) * smooth((power-.09)/.08)
        resin += fill * (c+.14)/(power+.14)
        trace, pad, mark = np.split(np.asarray(materials.convert("RGB"), np.float32)/255, 3, axis=2)

        def slope(mask, width):
            radius = max(.45, n*width)
            gy, gx = np.gradient(blur(mask, radius), axis=(0, 1))
            return np.clip((.6*gx + .8*gy) * (3.3*radius), -1, 1)

        # A warm glint follows the upper edge of each trace. Darken the resin at its foot.
        t = .59*x + y - .12*x*x
        shine = .52*bell(t+.44, .21) + .74*bell(t-.25, .085) + .38*bell(t-.63, .22)
        board = resin
        if n >= 32:
            copper = rgb(.65, .30, .135) + rgb(.32, .31, .24)*shine
            metal = unit(copper + slope(trace, .005)*rgb(.38, .32, .24))
            shadow = blur(trace + pad, max(.5, n*.009))
            board = resin * (1 - .50*shadow*self.s)
            board = mix(board, metal, trace*(.54 + .39*self.s))
        if n >= 48:
            silver = slope(pad, .006)
            solder = rgb(.63, .65, .68) + .43*silver + .31*bell(silver-.61, .22)
            solder += .16*shine - .32*bell(silver+.68, .21)
            board = mix(board, unit(solder), pad)

        # The gold pour has a broader polished face and a fine rolled bevel.
        gold = rgb(.91, .64, .19) + shine*rgb(.31, .44, .59)
        gold -= bell(t+.12, .12)*rgb(.18, .24, .12)
        if n >= 32:
            gold += (.34*slope(mark, .006) + .26*bell(t+.34, .024))*self.s
        return mix(board, unit(gold)*.90 + .10*c, mark)


def balance_desktop_frame(image):
    """Adjust the glass midtones only when the 48 px frame blends into Explorer."""
    for bg, target, percentile in ((engine.DARK_BG, .14, 47), (engine.LIGHT_BG, .285, 53)):
        if engine.contrast_share(image, bg) >= .5:
            continue
        pixels = np.asarray(image).copy()
        rgb = pixels[:, :, :3].astype(np.float32)/255
        linear = np.where(rgb <= .04045, rgb/12.92, ((rgb+.055)/1.055)**2.4)
        light = linear @ np.array([.2126, .7152, .0722])
        # Preserve the highlights and the black leadwork by bending the curve
        # near the median, allowing for partially transparent edges.
        opaque = light[pixels[:, :, 3] >= 128]
        if not opaque.size:
            return image
        pivot = np.percentile(opaque, percentile)
        if not 0 < pivot < 1:
            return image
        weight = np.minimum(light/pivot, (1-light)/(1-pivot))
        adjusted = light + weight*(target-pivot)
        gain = np.clip(adjusted / np.maximum(light, 1e-6), .6, 1.6)
        c = unit(linear * gain[:, :, None])
        corrected = np.where(c <= .0031308, 12.92*c, 1.055*c**(1/2.4)-.055)
        pixels[:, :, :3] = (255*corrected+.5).astype("uint8")
        return Image.fromarray(pixels)
    return image


def apply(source, effect, intensity, *, materials=None):
    """Shade RGB only. Retain the renderer's exact coverage, even at 16 px."""
    if intensity == 0:
        return source.copy()
    if effect == "patine":
        shaded = unit(atelier_materials.patine(source, intensity))
    else:
        frame = Surface(source)
        finish = frame.vernis(materials) if effect == "vernis" else getattr(frame, effect)()
        strength = intensity * (.57 + .43*smooth((source.width-16)/40))
        shaded = unit(mix(frame.color, finish, strength))
    output = Image.fromarray((shaded*255+.5).astype("uint8"))
    output.putalpha(source.getchannel("A"))
    output.paste((0, 0, 0, 0), mask=source.getchannel("A").point([255] + [0]*255))
    return output
