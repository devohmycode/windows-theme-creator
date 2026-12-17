"""Match local graph fragments across different icons, without training or style labels."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import math
from statistics import median

from geometry_graph import graph_for
from material_analysis import hex_color


def tone(values):
    return hex_color([median(row) for row in zip(*values)])


def turn(a, b, c):
    u, v = b[0]-a[0], b[1]-a[1]
    x, y = c[0]-b[0], c[1]-b[1]
    return math.degrees(math.atan2(u*y-v*x, u*x+v*y))


@dataclass
class Sample:
    image: int
    kind: str
    points: list
    width: float
    color: tuple
    angles: tuple
    marks: tuple
    scale: float
    branches: int = 0


def distinct_stroke(image, edge):
    """A narrow stroke has matching background on both sides. Reject tile rims."""
    pixels = image.load()
    hits = total = 0
    for (x, y), (u, v) in zip(edge.points, edge.points[1:]):
        length = math.hypot(u-x, v-y)
        if length < 2:
            continue
        scale = max(2, edge.width*.95) / length
        for t in (.32, .5, .68):
            total += 1
            row = [(round(x+t*(u-x)+s*(v-y)), round(y+t*(v-y)-s*(u-x)))
                   for s in (-scale, 0, scale)]
            if not all(0 <= i < image.width and 0 <= j < image.height and pixels[i, j][3] > 240
                       for i, j in row):
                continue
            a, b, c = [pixels[p][:3] for p in row]
            contrast = min(math.dist(a, b), math.dist(b, c))
            if contrast >= 13 and math.dist(a, c) < max(11, min(42, contrast*.55)):
                hits += 1
    return hits >= 2 and hits >= total*.43


def fragments(image, index, counts):
    marks, edges, groups = graph_for(image)
    side = min(image.size)
    counts.update(m.kind for m in marks)
    counts["chains"] += len(edges)
    counts["repeats"] += len(groups)
    counts["junctionEnds"] += sum(e.branches for e in edges)
    for edge in edges:
        pts = edge.points
        if edge.mark:
            counts["attached"] += 1
        # Avoid the changing central emblem, and tiny spurs around its border.
        if all(math.dist(p, (image.width/2, image.height/2)) < side*.32 for p in pts):
            continue
        if min(math.dist(a, b) for a, b in zip(pts, pts[1:])) < max(edge.width, side*.021):
            continue
        angles = tuple(turn(*triple) for triple in zip(pts, pts[1:], pts[2:]))
        if not edge.mark and not angles:
            continue
        if not distinct_stroke(image, edge):
            continue
        if any(abs(a) < 14 or abs(a) > 136 for a in angles):
            continue
        if not edge.mark and pts[0] > pts[-1]:
            pts = pts[::-1]
            angles = tuple(-a for a in reversed(angles))
        kind = edge.mark.kind + "-path" if edge.mark else "path"
        yield Sample(index, kind, pts, edge.width/side, edge.color, angles,
                     (edge.mark,) if edge.mark else (), side, edge.branches)
    for group in groups:
        a, b = group[:2]
        yield Sample(index, a.kind+"-repeat", [m.center for m in group],
                     math.dist(a.center, b.center)/side, a.color, (), tuple(group), side)


def similar(a, b):
    """Match shapes up to rotation, reflection, scale drift and translation."""
    if a.kind != b.kind or len(a.angles) != len(b.angles) or not .55 <= a.width/b.width <= 1.82:
        return False
    if a.marks:
        size = lambda x: max(x.marks[0].size)/x.scale
        if not .6 <= size(a)/size(b) <= 1.65:
            return False
    if a.kind.endswith("-repeat"):
        return abs(len(a.marks)-len(b.marks)) <= 1
    if a.kind == "path" and bool(a.branches) != bool(b.branches):
        return False
    if not a.angles:
        return True
    orientations = [b.angles] if a.marks else [b.angles, b.angles[::-1]]
    return any(max(abs(x-sign*y) for x, y in zip(a.angles, angles)) < 14
               for sign in (-1, 1) for angles in orientations)


def cluster(items, total):
    """One vote per image. Repeated copies in one logo cannot raise the support."""
    best = None
    for seed in items:
        matches = [it for it in items if similar(seed, it)]
        per_image = defaultdict(list)
        for it in matches:
            per_image[it.image].append(it)
        support = len(per_image)
        if support < 2:
            continue
        votes = [min(group, key=lambda it: abs(it.width-seed.width)) for group in per_image.values()]
        coverage = support / total
        widths = [v.width for v in votes]
        typical = median(widths)
        regularity = 1 - median(abs(w/typical-1) for w in widths)
        colors = [v.marks[0].color if v.marks else v.color for v in votes]
        center = tuple(median(channel) for channel in zip(*colors))
        consistency = sum(math.dist(c, center) < 46 for c in colors) / support
        locations = {(round(v.points[0][0]/v.scale*8), round(v.points[0][1]/v.scale*8)) for v in votes}
        varied = len(locations) >= min(3, support)
        repeated = sum(len(g) > 1 for g in per_image.values()) >= support/2
        # Isolated bends have less context than a path terminating on a compact mark.
        strong = support >= 3 and coverage >= .5 and (varied or repeated or consistency >= .75)
        if seed.kind == "path":
            strong &= coverage >= .68 and varied and (repeated or len(seed.angles) >= 2)
        if seed.kind.endswith("-repeat"):
            strong &= consistency >= .6 or coverage >= .8
        score = round(.6 * coverage + .2 * regularity + .12 * consistency + .08 * (varied or repeated), 3)
        level = "high" if strong and score >= .57 else "medium" if coverage >= .31 else "low"
        rank = (level == "high", support, score, len(matches))
        if best is None or rank > best[0]:
            best = rank, votes, dict(kind=seed.kind, support=support, occurrences=len(matches),
                                     confidence=level, score=score,
                                     width=round(typical, 4), stroke=tone(v.color for v in votes),
                                     junctions=sum(bool(v.branches) for v in votes))
    if not best:
        return None
    _, votes, info = best
    sample = votes[0]
    info["example"] = dict(index=sample.image, points=[[round(c/sample.scale, 4) for c in p]
                                                      for p in sample.points])
    if sample.angles:
        info["turns"] = [round(median(abs(v.angles[i]) for v in votes)) *
                         (1 if angle > 0 else -1) for i, angle in enumerate(sample.angles)]
        info["lengths"] = [round(median(math.dist(v.points[i], v.points[i+1])/v.scale
                                        for v in votes), 4) for i in range(len(sample.angles)+1)]
    if sample.marks:
        info["color"] = tone(v.marks[0].color for v in votes)
        info["size"] = [round(median(v.marks[0].size[i]/v.scale for v in votes), 4) for i in (0, 1)]
        if sample.marks[0].core:
            info["core"] = tone(v.marks[0].core for v in votes)
        if sample.kind.endswith("-repeat"):
            info["count"] = round(median(len(v.marks) for v in votes))
    return info


def learn(images):
    counts = Counter(circle=0, ring=0, rectangle=0, chains=0, repeats=0, attached=0, junctionEnds=0)
    buckets = defaultdict(list)
    for i, image in enumerate(images):
        for part in fragments(image, i, counts):
            buckets[part.kind].append(part)
    candidates = []
    for group in buckets.values():
        winner = cluster(group, len(images))
        if winner:
            candidates.append(winner)
    candidates.sort(key=lambda c: (c["confidence"] == "high", c["score"]), reverse=True)
    return dict(samples=len(images), primitives=dict(counts), candidates=candidates)
