"""Infer a two-dimensional lattice of compact marks in opaque artwork."""
from collections import Counter
import math
from statistics import median

from geometry_detection import regions
from material_analysis import hex_color


def centers(image):
    """Keep distinct compact components, including dim cells missed by edge voting."""
    side = min(image.size)
    marks = []
    for runs, area in regions(image):
        l = min(a for a, _, _ in runs)
        r = max(b for _, b, _ in runs)
        t = min(y for _, _, y in runs)
        b = max(y for _, _, y in runs) + 1
        w, h = r-l, b-t
        fullness = area / (w*h)
        if (min(w, h) >= max(3, .61*max(w, h)) and max(w, h) <= side*.15
                and fullness >= .55):
            marks.append(((l+r-1)/2, (t+b-1)/2, (w+h)/2, fullness))
    # A palette boundary may split one dot into several concentric regions.
    used = set()
    for x, y, d, fill in sorted(marks, key=lambda mark: -mark[2]):
        key = round(x/3), round(y/3)
        if key not in used:
            used.add(key)
            yield x, y, d, fill
            if len(used) == 1200:
                break


def cross(a, b):
    return a[0]*b[1] - a[1]*b[0]


def basis(marks, side):
    """Vote for short independent translations rather than fixed horizontal scan lines."""
    hist = Counter()
    points = sorted(marks)
    for i, (x, y, size, _) in enumerate(points):
        for j in range(i+1, len(points)):
            u, v, d, _ = points[j]
            dx, dy = u-x, v-y
            if dx > side*.23:
                break
            if not .58 <= size/d <= 1.72 or not max(size, d)*1.03 <= math.hypot(dx, dy) <= side*.23:
                continue
            hist[round(dx), round(dy)] += 1
            hist[round(-dx), round(-dy)] += 1
    modes = []
    for (x, y), _ in hist.most_common(128):
        p = [(x+i, y+j) for i in (-1, 0, 1) for j in (-1, 0, 1)]
        votes = sum(hist[k] for k in p)
        if votes < max(7, len(marks)*.23):
            continue
        vector = tuple(sum(k[i]*hist[k] for k in p)/votes for i in (0, 1))
        modes.append((votes/math.hypot(*vector)**.55, vector))
    if not modes:
        return None
    a = max(modes)[1]
    others = [(weight, v) for weight, v in modes
              if abs(cross(a, v)) > .68*math.hypot(*a)*math.hypot(*v)]
    if not others:
        return None
    b = max(others)[1]
    def horizontal(v):
        x, y = v
        # Canonicalize square grids near 45 degrees despite pixel rounding.
        return (round(abs(y)/math.hypot(x, y), 1), x*y < 0)
    if horizontal(a) > horizontal(b):
        a, b = b, a
    if a[0] < 0:
        a = (-a[0], -a[1])
    if cross(a, b) < 0:
        b = (-b[0], -b[1])
    return a, b


def phase(values):
    angles = [v*math.tau for v in values]
    return math.atan2(sum(map(math.sin, angles)), sum(map(math.cos, angles))) / math.tau


def register(marks, a, b):
    """Fit the phase independently per image, then refine both steps over longer runs."""
    det = cross(a, b)
    xs = [cross(p, b)/det for p in marks]
    ys = [cross(a, p)/det for p in marks]
    ox, oy = phase(xs), phase(ys)
    cells = {}
    for mark, x, y in zip(marks, xs, ys):
        i, j = round(x-ox), round(y-oy)
        if max(abs(x-ox-i), abs(y-oy-j)) < .16:
            cells.setdefault((i, j), mark)
    return cells


def refine(cells, axis, step):
    distances = []
    for (i, j), mark in cells.items():
        for n in (8, 4, 2):
            end = cells.get((i+n, j) if axis == 0 else (i, j+n))
            if end:
                distances.append([(end[k]-mark[k])/n for k in (0, 1)])
                break
    if len(distances) < 5:
        return step
    return tuple(median(row) for row in zip(*distances))


def fit(image):
    side = min(image.size)
    if side < 64:
        return None
    marks = list(centers(image))
    if len(marks) < 16:
        return None
    vectors = basis(marks, side)
    if not vectors:
        return None
    a, b = vectors
    initial = register(marks, a, b)
    a, b = refine(initial, 0, a), refine(initial, 1, b)
    if (cross(a, b) < 9 or not .125 <= math.hypot(*b)/math.hypot(*a) <= 8
            or cross(a, b) < .51*math.hypot(*a)*math.hypot(*b)):
        return None
    cells = register(marks, a, b)
    if len(cells) < max(16, .51*len(marks)) or math.hypot(*a) > side*.4:
        return None
    nx, ny = (len(set(row)) for row in zip(*cells))
    adjacent = [sum((i+dx, j+dy) in cells for i, j in cells)/len(cells)
                for dx, dy in ((1, 0), (0, 1))]
    squares = sum(all((i+x, j+y) in cells for x, y in ((1, 0), (0, 1), (1, 1))) for i, j in cells)
    if (min(nx, ny) < 4 or min(adjacent) < .44 or squares < max(4, .18*len(cells))
            or len(cells)*cross(a, b) < .12*side**2):
        return None
    step = min(math.hypot(*a), math.hypot(*b))
    diameter = median(c[2] for c in cells.values())
    if not .16 <= diameter/step <= .94:
        return None
    return dict(pitch=math.hypot(*a)/side, ratio=math.hypot(*b)/math.hypot(*a),
                angle=math.degrees(math.atan2(a[1], a[0])),
                skew=math.degrees(math.atan2(cross(a, b), a[0]*b[0]+a[1]*b[1])),
                diameter=diameter/step, columns=nx, rows=ny, points=len(cells),
                occupancy=len(cells)/(nx*ny), regularity=len(cells)/len(marks),
                **tones(image, cells))


def middle(colors):
    return tuple(round(median(row)) for row in zip(*colors))


def tones(image, cells):
    """Split by contrast against the spaces between marks, independent of polarity."""
    data = image.load()
    gaps, samples = [], []
    for (i, j), (x, y, _, fill) in cells.items():
        samples.append((x, data[round(x), round(y)][:3], fill))
        for key in ((i+1, j), (i, j+1)):
            if key in cells:
                u, v = cells[key][:2]
                pixel = data[round((x+u)/2), round((y+v)/2)]
                if pixel[3] >= 240:
                    gaps.append(pixel[:3])
    background = middle(gaps or [item[1] for item in samples])
    values = [math.dist(item[1], background) for item in samples]
    lo, hi = min(values), max(values)
    for _ in range(6):
        split = (lo+hi)/2
        low = [v for v in values if v <= split]
        high = [v for v in values if v > split]
        if not low or not high:
            break
        lo, hi = median(low), median(high)
    two = min(len(low), len(high)) >= max(4, .055*len(values)) and hi-lo > max(45, hi*.38)
    on = sorted(item for item, v in zip(samples, values) if not two or v > split)
    off = [item[1] for item, v in zip(samples, values) if two and v <= split]
    n = max(1, len(on)//3)
    return dict(background=background, inactive=middle(off) if off else None,
                active=middle(item[1] for item in on),
                start=middle(item[1] for item in on[:n]), end=middle(item[1] for item in on[-n:]),
                fullness=median(item[2] for item in on), fraction=len(on)/len(samples))


def analyze_lattice(images):
    """One vote per sample. Match the basis even when phase and emblem vary."""
    if len(images) < 3:
        return None
    fits = [r for image in images if (r := fit(image))]
    def compatible(r, s):
        return (.89 <= r["pitch"]/s["pitch"] <= 1.12 and .88 <= r["ratio"]/s["ratio"] <= 1.14
                and abs(r["skew"]-s["skew"]) <= 7 and abs(r["angle"]-s["angle"]) <= 7
                and abs(r["diameter"]-s["diameter"]) <= .20)
    group = max(([s for s in fits if compatible(r, s)] for r in fits), key=len, default=[])
    if len(group) < max(3, len(images)*.55):
        return None
    metrics = {k: round(median(s[k] for s in group), 5) for k in
               ("pitch", "ratio", "angle", "skew", "diameter", "regularity", "occupancy", "fraction")}
    # Keep one coherent gradient from a representative icon, avoiding a grey average.
    dual = [s for s in group if s["inactive"]]
    two = len(dual) >= len(group)/2
    pool = dual if two else group
    def agreement(sample):
        return sum(math.exp(-(math.dist(sample["active"], t["active"])/55)**2) for t in pool)

    representative = max(pool, key=agreement)
    colors = {k: hex_color(representative[k]) for k in ("background", "start", "end", "active")}
    if two:
        colors["inactive"] = hex_color(representative["inactive"])
    coverage = len(group)/len(images)
    score = .5*coverage + .3*metrics["regularity"] + .2*metrics["occupancy"]
    return dict(samples=len(images), support=len(group), score=round(score, 3),
                confidence="high" if score >= .66 else "medium",
                columns=round(median(r["columns"] for r in group)),
                rows=round(median(r["rows"] for r in group)),
                shape="rounded" if median(r["fullness"] for r in group) > .855 else "circle",
                colors=colors, **metrics)


def lattice_layers(info):
    """Keep the geometry and sampled color stops in the portable material."""
    colors = info["colors"]
    cell = {key: info[key] for key in ("pitch", "ratio", "angle", "skew", "diameter", "shape")}
    cell.update(type="pointLattice", endColor=colors["end"])
    if "inactive" in colors:
        cell["inactive"] = colors["inactive"]
    stroke = dict(color=colors["start"], width=1)
    return [dict(id="surface-points", primitive=cell, stroke=stroke),
            dict(id="orbit-points", primitive=cell, stroke=stroke, clip="spinner",
                 roles=["Wait", "AppStarting"])]


def adapt_surface(material, info):
    colors = info["colors"]
    palette = material["palette"]
    palette.update(primary=colors["background"], secondary=colors.get("inactive", colors["background"]),
                   highlight=colors["active"], outline=colors["active"])
    # Keep extracted luminance tiles from printing a second, incompatible pitch.
    material["surface"]["textureStrength"] *= .12
    material["geometry"]["bevel"] *= .38
    material["lighting"]["reflection"] *= .25
