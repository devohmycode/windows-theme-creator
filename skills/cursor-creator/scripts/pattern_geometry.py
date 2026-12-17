"""Bounded vector geometry for the public motif schema. No executable paths or SVG input."""
import json
import math
import random
import re
from pathlib import Path

from roles import ROLES

SCHEMA = json.loads((Path(__file__).parent.parent / "assets/pattern.schema.json").read_text(encoding="utf-8"))
EMPHASIS = {"subtle": .68, "balanced": 1., "faithful": 1.2, "ornate": 1.48}


def check(value, spec, path="pattern"):
    """Interpret the closed schema subset used in pattern.schema.json."""
    if "$ref" in spec:
        return check(value, SCHEMA["$defs"][spec["$ref"].split("/")[-1]], path)
    if "oneOf" in spec:
        for option in spec["oneOf"]:
            try:
                check(value, option, path)
                return
            except ValueError:
                pass
        raise ValueError(f"{path}: unknown or malformed geometry")
    kind = spec.get("type")
    if "enum" in spec:
        ok = any(type(v) is type(value) and v == value for v in spec["enum"])
    elif "const" in spec:
        ok = value == spec["const"]
    elif kind == "object":
        ok = isinstance(value, dict) and set(spec["required"]) <= value.keys() <= spec["properties"].keys()
        if ok:
            for k, v in value.items():
                check(v, spec["properties"][k], f"{path}.{k}")
    elif kind == "array":
        ok = isinstance(value, list) and spec["minItems"] <= len(value) <= spec["maxItems"]
        if ok:
            for i, v in enumerate(value):
                check(v, spec["items"], f"{path}[{i}]")
    elif kind == "string":
        ok = isinstance(value, str) and re.fullmatch(spec["pattern"], value)
    else:
        ok = (type(value) in (float, int) and (kind == "number" or type(value) is int)
              and spec["minimum"] <= value <= spec["maximum"])
    if not ok:
        raise ValueError(f"Invalid value or fields at {path}")


def operations(layer):
    seq = layer.get("transform", [])
    return seq if isinstance(seq, list) else [seq]


def validate_pattern(data):
    check(data, SCHEMA)
    ids = set()
    for i, layer in enumerate(data["motifs"]):
        if layer["id"] in ids or set(layer.get("roles", ())) - set(ROLES):
            raise ValueError("Duplicate motif ID or unknown role")
        ids.add(layer["id"])
        primitive = layer["primitive"]["type"]
        steps = operations(layer)
        if primitive in ("stencil", "contour", "pointLattice") and (steps or "anchor" in layer or "align" in layer):
            raise ValueError("Stencil, contour and point lattice use the complete mask")
        copies = math.prod(2 if s["type"] == "mirror" else s.get("count", 1) for s in steps)
        if copies > 128 or (primitive == "voronoi" and copies > 4):
            raise ValueError("Too many transformed copies")
        if i == 0 and layer.get("op", "paint") != "paint":
            raise ValueError("The first layer must paint")
    return data


def rotate(p, center, degrees):
    t = math.radians(degrees)
    c, s = math.cos(t), math.sin(t)
    x, y = p[0] - center[0], p[1] - center[1]
    return center[0] + x*c - y*s, center[1] + x*s + y*c


def lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def voronoi(sites):
    """Clip the unit square by the perpendicular bisectors of neighboring seeds."""
    for px, py in sites:
        poly = [(0., 0.), (1., 0.), (1., 1.), (0., 1.)]
        for qx, qy in sites:
            def distance(p):
                return (2*p[0]-px-qx)*(qx-px) + (2*p[1]-py-qy)*(qy-py)
            result = []
            for a, b in zip(poly, poly[1:] + poly[:1]):
                da, db = distance(a), distance(b)
                if da <= 0:
                    result.append(a)
                if (da <= 0) != (db <= 0):
                    result.append(lerp(a, b, da / (da - db)))
            poly = result
        if poly:
            yield poly, True


def paths(p, limit):
    """Yield (normalized polyline, closed) pairs."""
    kind = p["type"]
    if kind == "voronoi":
        yield from voronoi(p["points"][:max(2, limit)])
    elif kind == "grid":
        for vertical, key in enumerate(("rows", "columns")):
            count = min(limit, p[key])
            for i in range(count):
                x = (i + 1) / (count + 1)
                yield ([(x, 0), (x, 1)] if vertical else [(0, x), (1, x)]), False
    elif kind in ("polygon", "path"):
        yield p["points"], kind == "polygon" or p.get("closed", False)
    elif kind == "rectangle":
        (x, y), (a, b) = p["from"], p["to"]
        yield [(x, y), (a, y), (a, b), (x, b)], True
    elif kind == "curve":
        pts = []
        for i in range(49):
            row = p["points"]
            while len(row) > 1:
                row = [lerp(a, b, i / 48) for a, b in zip(row, row[1:])]
            pts.append(row[0])
        yield pts, False
    elif kind in ("circle", "arc", "spiral"):
        x, y = p["center"]
        start, end = p.get("startAngle", 0), p.get("endAngle", 360 * p.get("turns", 1))
        count = max(16, math.ceil(abs(end - start) / 5))
        pts = []
        for i in range(count + 1):
            t = i / count
            angle = math.radians(start + (end - start) * t)
            r = p["radius"] * (t if kind == "spiral" else 1)
            pts.append((x + r * math.cos(angle), y + r * math.sin(angle)))
        yield pts, kind == "circle"
    elif kind == "wave":
        a, b = p["from"], p["to"]
        angle = math.atan2(b[1] - a[1], b[0] - a[0])
        pts = []
        for i in range(145):
            t = i / 144
            x, y = lerp(a, b, t)
            wave = p["amplitude"] * math.sin(math.tau * p["cycles"] * t)
            pts.append((x - wave * math.sin(angle), y + wave * math.cos(angle)))
        yield pts, False
    else:
        yield [p["from"], p["to"]], False


def transform(geometry, operations, limit):
    rng = random.Random(0)
    for op in operations:
        kind = op["type"]
        center = op.get("center", (.5, .5))
        count = min(op.get("count", 1), limit)
        result = []
        for pts, closed in geometry:
            if kind == "mirror":
                result.append((pts, closed))
            if kind == "warp" and len(pts) < 20:
                segments = pts + ([pts[0]] if closed else [])
                pts = [lerp(a, b, i / 32) for a, b in zip(segments, segments[1:]) for i in range(32)] + [segments[-1]]
            for i in range(count):
                def mapped(x, y):
                    if kind == "radialRepeat":
                        span = op["endAngle"] - op["startAngle"]
                        t = i / count if abs(span) == 360 else (i / (count - 1) if count > 1 else .5)
                        return rotate((x, y), center, op["startAngle"] + t * span)
                    if kind == "rotate":
                        return rotate((x, y), center, op["angle"])
                    if kind == "scale":
                        return lerp(center, (x, y), op["factor"])
                    if kind == "mirror":
                        return (2 * center[0] - x, y) if op["axis"] == "x" else (x, 2 * center[1] - y)
                    if kind == "warp":
                        return x + op["amplitude"] * math.sin(math.tau * op["cycles"] * y), y
                    if kind == "jitter":
                        return x + rng.uniform(-1, 1) * op["amount"], y + rng.uniform(-1, 1) * op["amount"]
                    fraction = i * (op["count"] - 1) / max(1, count - 1) if kind == "repeat" else 1
                    return x + op["delta"][0] * fraction, y + op["delta"][1] * fraction
                result.append(([mapped(*p) for p in pts], closed))
        geometry = result
    return geometry
