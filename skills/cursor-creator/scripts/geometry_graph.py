"""Stroke skeletons, attached marks and equal-spacing groups in local coordinates."""
from dataclasses import dataclass
import math

from geometry_detection import primitives


@dataclass
class Edge:
    points: list
    width: float
    color: tuple
    mark: object = None
    branches: int = 0


def removable(bits, step):
    # Zhang-Suen thinning preserves endpoints and 8-connected components.
    p = [(bits >> i) & 1 for i in range(8)]
    n, e, s, w = p[::2]
    if not 2 <= sum(p) <= 6 or sum(p[i] < p[i-1] for i in range(8)) != 1:
        return False
    return not (n*w*(e+s) if step else e*s*(n+w))


TABLES = [[removable(i, step) for i in range(256)] for step in (0, 1)]


def skeleton(runs, width):
    pitch = width+2
    active = {(y+1)*pitch+x+1 for a, b, y in runs for x in range(a, b)}
    data = bytearray(max(active)+pitch+2)
    for i in active:
        data[i] = 1
    for _ in range(12):
        changed = False
        for table in TABLES:
            drop = []
            for i in active:
                a, b = i-pitch, i+pitch
                code = (data[a] + 2*data[a+1] + 4*data[i+1] + 8*data[b+1] +
                        16*data[b] + 32*data[b-1] + 64*data[i-1] + 128*data[a-1])
                if table[code]:
                    drop.append(i)
            for i in drop:
                data[i] = 0
            active.difference_update(drop)
            changed |= bool(drop)
        if not changed:
            break
    graph = {}
    for i in active:
        adjacent = [i+d for d in (-pitch, 1, pitch, -1) if data[i+d]]
        for x in (-1, 1):
            for y in (-pitch, pitch):
                if data[i+x+y] and not (data[i+x] or data[i+y]):
                    adjacent.append(i+x+y)
        graph[i] = adjacent
    return graph, pitch


def simplify(points, tolerance):
    """Split at the largest normal deviation and keep a bounded polyline."""
    first, last = points[0], points[-1]
    dx, dy = last[0]-first[0], last[1]-first[1]
    scale = math.hypot(dx, dy)
    if not scale:
        return [first, last]
    offset, i = max((abs(dx*(y-first[1])-dy*(x-first[0])), i)
                    for i, (x, y) in enumerate(points))
    if offset <= tolerance*scale:
        return [first, last]
    return simplify(points[:i+1], tolerance)[:-1] + simplify(points[i:], tolerance)


def chains(graph, pitch):
    """Undirected graph arcs between leaves and junctions. Skip closed silhouettes."""
    used = set()
    for start in sorted(k for k in graph if len(graph[k]) != 2):
        for other in graph[start]:
            if (start, other) in used:
                continue
            path = [start, other]
            while len(graph[path[-1]]) == 2:
                a, b = graph[path[-1]]
                path.append(a if a != path[-2] else b)
            used.add((path[-1], path[-2]))
            if len(path) >= 5 and start != path[-1]:
                branches = sum(len(graph[p]) > 2 for p in (start, path[-1]))
                yield [(p % pitch-1, p // pitch-1) for p in path], branches


def repeated(marks, side):
    """Find equally spaced compact marks under arbitrary translations and rotations."""
    used = set()
    for i, a in enumerate(marks):
        if i in used:
            continue
        similar = [j for j, b in enumerate(marks) if j not in used and a.kind == b.kind
                   and math.dist(a.color, b.color) < 38
                   and all(.68 <= x/y <= 1.48 for x, y in zip(a.size, b.size))]
        best = []
        for j in similar:
            b = marks[j]
            gap = math.dist(a.center, b.center)
            if not max(a.size)*.86 < gap < side*.19:
                continue
            seq = [i, j]
            for k in range(2, 10):
                target = [x+k*(y-x) for x, y in zip(a.center, b.center)]
                nxt = min(similar, key=lambda p: math.dist(target, marks[p].center))
                if math.dist(marks[nxt].center, target) > gap*.18:
                    break
                seq.append(nxt)
            if len(seq) >= 3 and len(seq) > len(best):
                best = seq
        if best:
            used.update(best)
            yield [marks[k] for k in best]


def graph_for(image):
    marks, strokes = primitives(image)
    side = min(image.size)
    edges = []
    for area, runs, color in strokes:
        graph, pitch = skeleton(runs, image.width)
        width = area / max(1, len(graph))
        if not side*.005 <= width <= side*.055:
            continue
        for path, branches in chains(graph, pitch):
            if not side*.075 <= len(path) <= side*1.3 or len(path) < width*2.7:
                continue
            # Clip excessive detail before simplification, even on very noisy inputs.
            points = simplify(path, max(1.6, width*.49))
            if len(points) > 9:
                continue
            ends = (points[0], points[-1])
            candidates = [(math.dist(p, m.center)/max(m.size), i, j)
                          for i, p in enumerate(ends) for j, m in enumerate(marks)
                          if m.kind in ("ring", "circle") and math.dist(m.color, color) > 32]
            gap, reverse, idx = min(candidates, default=(10, 0, None))
            mark = None
            if gap < 1.48:
                mark = marks[idx]
                if reverse:
                    points.reverse()
                # Reject tangencies: the stroke must point radially away from the node.
                a, b = points[:2]
                if math.dist(b, mark.center) < math.dist(a, mark.center) + math.dist(a, b)*.63:
                    mark = None
                else:
                    points[0] = mark.center
            edges.append(Edge(points, width, color, mark, branches))
    return marks, edges, list(repeated(marks, side))
