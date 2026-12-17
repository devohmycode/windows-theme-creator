"""Find recurring contours and converging line groups in registered icon thumbnails."""
import base64
import math
from collections import Counter
from statistics import median

from PIL import Image, ImageChops, ImageFilter

from material_analysis import hex_color, sources
from pattern_learning import learn
from pattern_synthesis import synthesize
from periodic_geometry import analyze_lattice, lattice_layers

SIDE = 144


def references(folder):
    samples = list(sources(folder))
    n = min(len(samples), 8)
    return [samples[i * len(samples) // n] for i in range(n)]


def consensus(images):
    """Vote on aligned, opaque internal edges so changing emblems have less weight."""
    if not images:
        raise ValueError("No readable icon references")
    maps, colors = [], []
    for im in images:
        rgba = im.resize((SIDE, SIDE), Image.Resampling.LANCZOS)
        opaque = rgba.getchannel("A").filter(ImageFilter.MinFilter(5))
        rgb = rgba.convert("RGB")
        difference = Image.new("L", opaque.size)
        for dx, dy in ((1, 0), (0, 1)):
            a, b = ImageChops.offset(rgb, dx, dy), ImageChops.offset(rgb, -dx, -dy)
            for channel in ImageChops.difference(a, b).split():
                difference = ImageChops.lighter(difference, channel)
        maps.append(ImageChops.multiply(difference, opaque).tobytes())
        colors.append(rgb)
    data = [sum(v > 62 for v in group) * 255 // len(images) for group in zip(*maps)]
    mask = Image.new("L", (SIDE, SIDE))
    mask.putdata(data)
    mask = mask.point(lambda v: 255 if v >= 188 else 0)
    # Trim the outer frame. A square outline is common to many unrelated icons.
    for i in range(10):
        for j in range(SIDE):
            for point in ((i, j), (SIDE - 1 - i, j), (j, i), (j, SIDE - 1 - i)):
                mask.putpixel(point, 0)
    return mask, colors


def ray_group(mask):
    """Search an interior and edge grid for narrow spokes with empty gaps on both sides."""
    pixels = mask.load()
    rays = [(math.sin(math.radians(a)), -math.cos(math.radians(a))) for a in range(-72, 73, 2)]
    best = None
    for direction in (0, 90, 180, 270):
        for across in (.35, .425, .5, .575, .65):
            for depth in (.5, .65, .8, .86, .9, .94, .98, 1.02):
                def rotate(x, y):
                    for _ in range(direction // 90):
                        x, y = SIDE - 1 - y, x
                    return round(x), round(y)
                scores = []
                for dx, dy in rays:
                    hits = 0
                    for r in range(13, 57):
                        x, y = rotate(across * SIDE + dx * r, depth * SIDE + dy * r)
                        hits += int(0 <= x < SIDE and 0 <= y < SIDE and pixels[x, y] > 0)
                    scores.append(hits)
                peaks = []
                for i in sorted(range(3, len(scores) - 3), key=scores.__getitem__, reverse=True):
                    value = scores[i]
                    if value < 13:
                        break
                    prominence = value - max(min(scores[i - 3:i]), min(scores[i + 1:i + 4]))
                    if prominence >= 6 and all(abs(i - j) >= 5 for j in peaks):
                        peaks.append(i)
                if len(peaks) < 4:
                    continue
                angles = sorted(i * 2 - 72 for i in peaks)
                if angles[-1] - angles[0] < 55:
                    continue
                symmetry = sum(min(abs(a + b) for b in angles) <= 6 for a in angles) / len(angles)
                score = sum(scores[i] - median(scores) for i in peaks) * (.7 + .3 * symmetry)
                if not best or score > best["score"]:
                    x, y = rotate(across * SIDE, depth * SIDE)
                    best = dict(score=round(score, 2), origin=[round(x / SIDE, 3), round(y / SIDE, 3)],
                                direction=direction, angles=angles, symmetry=round(symmetry, 2))
    return best


def periodic(mask, vertical):
    pixels = mask.load()
    scores = [sum(bool(pixels[x, y] if vertical else pixels[y, x]) for y in range(12, SIDE - 12))
              for x in range(SIDE)]
    centers = []
    for i in sorted(range(10, SIDE - 10), key=scores.__getitem__, reverse=True):
        if scores[i] < SIDE * .5:
            break
        if all(abs(i - p) > 5 for p in centers):
            centers.append(i)
    centers.sort()
    gaps = [b - a for a, b in zip(centers, centers[1:])]
    if len(gaps) >= 3 and max(abs(g / median(gaps) - 1) for g in gaps) < .23:
        return len(centers)
    return 0


def edge_style(edges, colors):
    """Estimate recurring edge color and typical transverse edge-band width."""
    pixels = edges.load()
    widths, palette = [], Counter()
    for y in range(10, SIDE - 10, 2):
        for x in range(10, SIDE - 10, 2):
            if not pixels[x, y]:
                continue
            samples = [im.getpixel((x, y)) for im in colors]
            midpoint = tuple(median(c) for c in zip(*samples))
            if median(math.dist(c, midpoint) for c in samples) > 40:
                continue
            palette[tuple(int(c // 24) * 24 + 8 for c in midpoint)] += 1
            def half_width(dx, dy):
                return next((i for i in range(1, 9) if not pixels[x+i*dx, y+i*dy]), 9)
            widths.append(min(half_width(1, 0) + half_width(-1, 0),
                              half_width(0, 1) + half_width(0, -1)) - 1)
    if not widths:
        return None, None
    color = palette.most_common(1)[0][0]
    return hex_color(color), round(median(widths) / SIDE, 4)


def detect(folder, extract=False):
    images = references(folder)
    edges, colors = consensus(images)
    group = ray_group(edges) if edges.getbbox() else None
    columns, rows = periodic(edges, True), periodic(edges, False)
    color, width = edge_style(edges, colors)
    evidence = dict(samples=len(images), convergence=group, columns=columns, rows=rows,
                    edgeColor=color, edgeBandWidth=width,
                    edgeCoverage=round(edges.histogram()[255] / SIDE ** 2, 4))
    layers = []
    if len(images) < 2:
        return layers, evidence
    if not extract:
        originals = list(sources(folder, size=320))
        lattice = analyze_lattice(originals)
        if lattice:
            evidence["lattice"] = lattice
            if lattice["confidence"] == "high":
                evidence["selection"] = "pointLattice"
                return lattice_layers(lattice), evidence
    if extract and evidence["edgeCoverage"] < .002:
        return layers, evidence
    if extract and edges.getbbox():
        field = edges.resize((96, 96), Image.Resampling.BOX).point(lambda v: 255 if v > 100 else 0)
        data = base64.b64encode(field.convert("1").tobytes()).decode("ascii")
        layers.append(dict(id="shared-edges", primitive=dict(type="stencil", data=data),
                           stroke=dict(color="outline", width=.52, metallic=.6)))
    elif evidence["edgeCoverage"] >= .002 and group and group["score"] >= 47 and group["symmetry"] >= .5:
        anchor = {0: "base", 90: "left", 180: "top", 270: "right"}[group["direction"]]
        if math.dist(group["origin"], [.5, .5]) < .16:
            anchor = "center"
        reach = min(78, max(45, max(map(abs, group["angles"]))))
        layers.append(dict(id="rays", primitive={"type": "line", "from": [.5, 1], "to": [.5, -.6]},
                           anchor=anchor, align="inward",
                           transform=dict(type="radialRepeat", center=[.5, 1], startAngle=-reach,
                                          endAngle=reach, count=min(17, len(group["angles"]) * 2 + 1)),
                           stroke=dict(color="outline", width=.62, metallic=.85, bevel=.34)))
    elif evidence["edgeCoverage"] >= .002 and (columns or rows):
        layers.append(dict(id="lattice", primitive=dict(type="grid", columns=columns, rows=rows),
                           stroke=dict(color="outline", width=.5)))
    if layers and color:
        layers[0]["stroke"]["color"] = color
        layers[0]["stroke"]["width"] = round(max(.46, min(.82, width * 19)), 2)
    if not layers and not extract:
        graph = learn(originals)
        evidence["graph"] = graph
        layers = synthesize(graph)
        evidence["selection"] = "graph" if layers else "none"
    else:
        evidence["selection"] = layers[0]["id"] if layers else "none"
    return layers, evidence
