"""Front elevations for Eclat. All coordinates use a 100-unit square."""
import colorsys
import random
from math import cos, pi, sin

from shapely import Polygon, affinity, box, get_parts

from vitrail_cuts import bezier, disk, glyph, smooth


# Rotate the warm accents of each original composition to a project palette.
# The sea, the gold frame and the sapphire stay in their own colors.
ROTATIONS = (0, 237, 276, 210, 169, 209, 34, 327, 188, 106)


def tint(color, palette):
    if palette == 0:
        return color
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in bytes.fromhex(color)))
    if palette == 5:
        s *= .58
        v *= .86
    rgb = colorsys.hsv_to_rgb((h + ROTATIONS[palette] / 360) % 1, s, v)
    return "".join(f"{round(c*255):02X}" for c in rgb)


def rounded(r):
    limit = 49.5 - r
    return box(-limit, -limit, limit, limit).buffer(r, quad_segs=30)


def coords(ring):
    return [(round(x*.02, 6), round(y*.02, 6)) for x, y in list(ring.coords)[:-1]]


def shield():
    return Polygon(bezier((0, 49), (21, 48), (36, 41), (46, 37))
                   + bezier((46, 37), (46, -1), (44, -33), (0, -49))
                   + bezier((0, -49), (-44, -33), (-46, -1), (-46, 37))
                   + bezier((-46, 37), (-36, 41), (-21, 48), (0, 49)))


def mount(style, name, art, compact, gamepad, palette):
    """Fit the complete emblem to the available space, including broad and tall logos."""
    panel, scale, y = rounded(22), .95, 0
    bright, metal, symbol = "F2C974", "532A11", "AMBER"
    if style == "artdeco":
        panel, scale = rounded(12), .855
    elif style == "lowpoly":
        bright, metal, symbol = tint("FFB8AD", palette), tint("701425", palette), "PEARL"
    elif style == "sapphire":
        bright, metal, symbol = "72D9FF", "0D3766", "ICE"
    elif style == "regalia":
        panel, scale, y = shield(), .81, 6
    elif style == "tide":
        panel, scale, y = disk(0, 0, 49.5), .72, 10
    else:
        raise ValueError(f"No Eclat panel for {style}")
    if compact:
        if style == "tide":
            scale += .055
            y -= 3
        elif style in ("regalia", "artdeco"):
            scale += .025
    ink = glyph(name, art, compact, gamepad)
    safe = panel.buffer(-5)
    for _ in range(32):
        mark = affinity.translate(affinity.scale(ink, scale, scale, origin=(0, 0)), 0, y)
        if safe.covers(mark):
            return panel, mark, bright, metal, symbol
        scale *= .975
    raise ValueError(f"{name} cannot fit the {style} frame")


class Panel:
    """Reserve the sign and lead joints, then cut non-overlapping pieces in draw order."""
    def __init__(self, style, name, art, compact, gamepad, palette, joints):
        self.style = style
        self.compact = compact
        self.palette = palette
        self.name = name
        panel, mark, bright, metal, symbol = mount(style, name, art, compact, gamepad, palette)
        self.mark, self.symbol = mark, symbol
        self.gap = (2.05 if compact else (1.08 if style == "lowpoly" else 1.64)) * joints
        self.base = panel.buffer(-2.6)
        border = 2.5 if compact else 1.48
        if name == "Docker":
            border *= .7
        self.rest = self.base.difference(mark.buffer(border * joints))
        self.pieces = []
        self.frame = dict(metal=metal, bright=bright, outline=coords(panel.exterior),
                          rim=coords(panel.buffer(-1.3).exterior), inner=coords(self.base.exterior))

    def catalog(self, geom, color, kind):
        for p in get_parts(geom):
            small = .25 if kind == "amber" else 1.3
            if p.geom_type == "Polygon" and p.area > small:
                loops = [coords(p.exterior)] + [coords(t) for t in p.interiors]
                self.pieces.append(dict(loops=loops, color=color, kind=kind))

    def add(self, geo, color, accent=False):
        # Even a disjoint subtraction can change the starting vertex of a ring.
        # Keep the cut order stable for the beveled curves in Blender.
        fragment = self.rest.intersection(geo)
        self.rest = self.rest.difference(geo)
        inset = fragment.buffer(-self.gap*.5, quad_segs=6)
        piece = smooth(inset, .42).simplify(.035)
        self.catalog(piece, tint(color, self.palette) if accent else color, "glass")

    def fan(self, center, x0, x1, count, cols, accent=True):
        x, y = center
        for i in range(count):
            a = x0 + (x1-x0)*i/count
            b = x0 + (x1-x0)*(i+1)/count
            triangle = [(x, y), (x+180*cos(a), y+180*sin(a)), (x+180*cos(b), y+180*sin(b))]
            self.add(Polygon(triangle), cols[i % len(cols)], accent)

    def wave(self, line, color, accent=False):
        self.add(Polygon(line + [(62, -70), (-62, -70)]), color, accent)

    def artdeco(self):
        if not self.compact:
            jewel = Polygon([(0, 38), (4, 44), (0, 50), (-4, 44)])
            for k in range(4):
                self.add(affinity.rotate(jewel, k*90, origin=(0, 0)), "FFE171")
            self.add(self.base.difference(self.base.buffer(-3.55)), "A84E1D")
        self.add(disk(0, -48, 13), "FFBB28")
        colors = "631336 D9551D 911541 320E38 C43223 621036 310E39 A7253B".split()
        if self.compact:
            colors = ["631336", "B93624", "320E38", "911541"]
        self.fan((0, -49), 0, pi, 2*len(colors), colors + colors[::-1])

    def lowpoly(self):
        seed = 236 if self.name == "Music" else sum((i+1)*ord(c) for i, c in enumerate(self.name))
        rng = random.Random(seed)
        grid = range(-66, 67, 44) if self.compact else range(-65, 66, 26)
        colors = "8F083D C61049 FF3F5A CC1936 E3337B D71435 F68331 FF5D4A".split()
        nodes = [[(x+rng.uniform(-9, 9), y+rng.uniform(-9, 9)) for x in grid] for y in grid]
        for r, r2 in zip(nodes, nodes[1:]):
            for k in range(len(r)-1):
                group = [r[k], r[k+1], r2[k+1], r2[k]]
                if rng.random() < .5:
                    group = group[1:] + group[:1]
                for g in [group[:3], group[2:] + group[:1]]:
                    self.add(Polygon(g), rng.choice(colors), True)

    def sapphire(self):
        oval = affinity.rotate(affinity.scale(disk(0, -7, 31), 1.85, .61), 18)
        self.add(oval.boundary.buffer(3.2 if self.compact else 2.24), "50EFFF")
        if not self.compact:
            self.add(oval.boundary.buffer(5.2), "0070C3")
        self.add(oval, "033798")
        self.add(self.base.intersection(box(-60, -62, 60, -4)), "020F53")
        self.add(self.base, "0755CF")

    def tide(self):
        waves = [(-32, "087CB6", 1), (-25, "073078", 2), (-21, "12C5E7", 2),
                 (-16, "074694", .8), (-11, "16ABCA", .15), (-7, "FFF4DA", .15), (-3, "0C3871", 1.8)]
        if self.compact:
            waves = [waves[0], waves[2], waves[4]]
        for depth, color, phase in waves:
            self.wave([(x, depth+6.6*sin(x*.073+phase)+.0035*x*x) for x in range(-62, 63)], color)
        self.add(disk(0, 0, 27), "AC1545", True)
        self.fan((0, 6), -pi, pi, 8 if self.compact else 16, ["F8603C", "FEAE51", "C92E4E", "FF8A3F"])


    def regalia(self):
        self.add(self.base.difference(self.base.buffer(-4.2)), "E79629")
        if not self.compact:
            self.add(self.base.buffer(-5).difference(self.base.buffer(-8.1)), "600F39", True)
        dx, dy = (24, 21) if self.compact else (13, 11)
        for k in range(-4, 5):
            x = k*dx
            for j in range(-3, 4):
                y = j*2.*dy + (dy if k % 2 else 0)
                color = ["8A082B", "AB0B27", "D5202E", "B11241"][(k+j) % 4]
                self.add(Polygon([(x-dx, y), (x, y+dy), (x+dx, y), (x, y-dy)]), color, True)

    def cut(self):
        methods = {"artdeco": self.artdeco, "lowpoly": self.lowpoly, "sapphire": self.sapphire,
                   "tide": self.tide, "regalia": self.regalia}
        methods[self.style]()
        if not self.rest.is_empty:
            self.add(self.rest, "59172E", True)
        self.catalog(self.mark, self.symbol, "amber")
        if not any(piece["kind"] == "amber" for piece in self.pieces):
            raise ValueError(f"{self.name} has no visible symbol")
        return dict(self.frame, pieces=self.pieces)
