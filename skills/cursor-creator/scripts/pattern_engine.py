"""Fit normalized pattern layers to a cursor silhouette and rasterize their relief."""
import base64
import math
from statistics import median

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter

from pattern_geometry import EMPHASIS, operations, paths, rotate, transform


def anchors(mask, hotspot):
    scale = mask.width / 32
    x0, y0, x1, y1 = mask.getbbox()
    pixels = mask.load()
    rows = {}
    points = []
    for y in range(y0, y1):
        xs = [x for x in range(x0, x1) if pixels[x, y] > 127]
        if xs:
            rows[y] = xs
            points.extend((x, y) for x in xs)
    if not points:
        raise ValueError("Empty pattern mask")
    cx, cy = (sum(row) / len(points) for row in zip(*points))
    xx = sum((x - cx)**2 for x, y in points)
    yy = sum((y - cy)**2 for x, y in points)
    xy = sum((y - cy)*(x - cx) for x, y in points)
    axis = math.degrees(math.atan2(2*xy, xx - yy)) / 2 + 90
    widest = max(rows, key=lambda y: (len(rows[y]), -abs(y - cy)))
    def side(index, sign):
        edge = max(sign * p[index] for p in points) - 1.1 * scale
        band = [p for p in points if sign * p[index] >= edge]
        return tuple(median(row) for row in zip(*band))
    click = tuple((v + .5) * scale for v in hotspot)
    return dict(base=side(1, 1), top=side(1, -1), left=side(0, -1), right=side(0, 1),
                center=((x0+x1)/2, (y0+y1)/2), centroid=(cx, cy), hotspot=click,
                tip=min(points, key=lambda p: math.dist(p, click)),
                widestPoint=(median(rows[widest]), widest)), axis, len(points) / scale**2, points


def fit_aperture(steps, points, origin, angle, reach):
    """Keep an inward partial fan between the two visible sides of a tapered shape."""
    if not any(step["type"] == "radialRepeat" for step in steps):
        return steps
    a, b = origin
    directions = sorted((math.degrees(math.atan2(x-a, b-y)) - angle + 180) % 360 - 180
                        for x, y in points if math.hypot(x-a, y-b) > reach * .28)
    if len(directions) < 10:
        return steps
    trim = len(directions) // 15
    low, high = directions[trim], directions[-trim-1]
    fitted = []
    for step in steps:
        if step["type"] == "radialRepeat" and 0 < step["endAngle"] - step["startAngle"] < 180:
            left = max(low, step["startAngle"])
            right = min(high, step["endAngle"])
            if right - left > 12:
                step = dict(step, startAngle=left, endAngle=right,
                            count=min(step["count"], max(3, 2 * round((right - left) / 18) + 1)))
        fitted.append(step)
    return fitted


def repeat_limit(area, size, weight, width):
    """Cap stroke density at the final pixel size before supersampling."""
    span = math.sqrt(area) * size / 32
    spacing = max(2.6, 1.7 + width * (size / 32)**.5)
    limit = max(1, int(span * weight / spacing))
    return limit - 1 if limit > 2 and limit % 2 == 0 else limit


def layer_mask(mask, layer, mapping, size, weight):
    frame, axis, area, points = mapping
    scale = mask.width / 32
    x0, y0, x1, y1 = mask.getbbox()
    w, h = x1 - x0, y1 - y0
    p, stroke = layer["primitive"], layer["stroke"]
    width = max(1, round(stroke["width"] * scale * (32 / size)**.3))
    limit = repeat_limit(area, size, weight, stroke["width"])
    line = Image.new("L", mask.size)
    fill = Image.new("L", mask.size)
    if p["type"] == "stencil":
        source = Image.frombytes("1", (96, 96), base64.b64decode(p["data"])).convert("L")
        line.paste(source.resize((w, h), Image.Resampling.LANCZOS), (x0, y0))
    elif p["type"] == "contour":
        radius = round(p["inset"] * scale)
        a = mask.filter(ImageFilter.MinFilter(2 * radius + 1)) if radius else mask
        line = ImageChops.subtract(a, a.filter(ImageFilter.MinFilter(2 * width + 1)))
    else:
        factor = 3
        line = Image.new("L", (mask.width * factor, mask.height * factor))
        fill = Image.new("L", line.size)
        draw, inside = ImageDraw.Draw(line), ImageDraw.Draw(fill)
        steps = operations(layer)
        pivot = layer.get("origin", next((s["center"] for s in steps if s["type"] == "radialRepeat"), (.5, .5)))
        origin = frame[layer["anchor"]] if "anchor" in layer else (x0 + pivot[0]*w, y0 + pivot[1]*h)
        angle = 0
        if layer.get("align") == "principalAxis":
            angle = axis
        elif layer.get("align") == "inward":
            cx, cy = frame["centroid"]
            if math.dist((cx, cy), origin) > scale:
                angle = math.degrees(math.atan2(cx - origin[0], origin[1] - cy))
                steps = fit_aperture(steps, points, origin, angle, max(w, h))
        sx, sy = (max(w, h),) * 2 if "align" in layer or "anchor" in layer else (w, h)
        for pts, closed in transform(list(paths(p, limit)), steps, limit):
            mapped = [rotate((origin[0] + (x - pivot[0])*sx, origin[1] + (y - pivot[1])*sy),
                             origin, angle) for x, y in pts]
            mapped = [(factor*x, factor*y) for x, y in mapped]
            if closed and "fill" in layer:
                inside.polygon(mapped, fill=255)
            draw.line(mapped + ([mapped[0]] if closed else []), fill=255, width=width*factor, joint="curve")
        line = line.resize(mask.size, Image.Resampling.BOX)
        fill = fill.resize(mask.size, Image.Resampling.BOX)
    return line, fill


def point_field(mask, primitive, size, weight, spinner):
    """Sample a regular array in isotropic coordinates. Reduce density before rasterization."""
    x0, y0, x1, y1 = mask.getbbox()
    extent = max(x1-x0, y1-y0)
    unit = mask.width/size
    ratio = primitive["ratio"]
    # Keep a visible gap even on a 32 px pointer, while retaining the two step lengths.
    pitch = max(3.2*unit/min(1, ratio), primitive["pitch"]*extent*2.15/weight)
    step = pitch*min(1, ratio)
    radius = min(.44*step, max(.74*unit, step*primitive["diameter"]*.52))
    angle = math.radians(primitive["angle"])
    skew = math.radians(primitive["skew"])
    a = pitch*math.cos(angle), pitch*math.sin(angle)
    b = pitch*ratio*math.cos(angle+skew), pitch*ratio*math.sin(angle+skew)
    det = a[0]*b[1]-a[1]*b[0]
    cx, cy = (x0+x1-1)/2, (y0+y1-1)/2
    pixels = mask.load()
    factor = 3
    on, off = [Image.new("L", (mask.width*factor, mask.height*factor)) for _ in range(2)]
    lit, dim = ImageDraw.Draw(on), ImageDraw.Draw(off)
    corners = [(x-cx, y-cy) for x in (x0, x1) for y in (y0, y1)]
    def indices(vector):
        bound = 1+math.ceil(max(abs(x*vector[1]-y*vector[0]) for x,y in corners)/det)
        return range(-bound, bound+1)
    rows = indices(a)
    # Reinterpret the silhouette as the active graphic. Leave a dim fringe along the rim.
    inset = max(1, round(radius*1.12))
    for i in indices(b):
        for j in rows:
            x, y = cx+i*a[0]+j*b[0], cy+i*a[1]+j*b[1]
            ix, iy = round(x), round(y)
            if not (x0 <= ix < x1 and y0 <= iy < y1 and pixels[ix, iy] > 110):
                continue
            active = spinner or "inactive" not in primitive or all(
                x0 <= p < x1 and y0 <= q < y1 and pixels[p, q] > 100
                for p, q in ((ix-inset, iy), (ix+inset, iy), (ix, iy-inset), (ix, iy+inset)))
            draw = lit if active else dim
            r = radius if active else radius*.93
            box = tuple(round((v+.5)*factor-.5) for v in (x-r, y-r, x+r, y+r))
            if active and primitive["shape"] == "rounded":
                draw.rounded_rectangle(box, radius=max(1, round(r*factor*.52)), fill=255)
            else:
                draw.ellipse(box, fill=255)
    return tuple(im.resize(mask.size, Image.Resampling.BOX) for im in (on, off))


def decorate(image, mask, m, size, role, hotspot, target="body"):
    layers = [layer for layer in m.get("motifs", ())
              if layer.get("clip", "body") == target and size >= layer.get("minSize", 32)
              and ("roles" not in layer or role in layer["roles"])]
    if not layers:
        return image
    scale = mask.width / 32
    mapping = anchors(mask, hotspot)
    if target == "body" and (mapping[2] < 35 or not mask.filter(ImageFilter.MinFilter(11)).getbbox()):
        return image
    weight = EMPHASIS[m.get("ornament", "balanced")] * {"subtle": .72, "balanced": 1., "rich": 1.3}[m["detail"]]
    result = image.copy()
    coverage = Image.new("L", mask.size)
    def rgb(name):
        return ImageColor.getrgb(m["palette"].get(name, name))
    for layer in layers:
        stroke = layer["stroke"]
        p = layer["primitive"]
        field = p["type"] == "pointLattice"
        if field:
            line, fill = point_field(mask, p, size, weight, target == "spinner")
        else:
            line, fill = layer_mask(mask, layer, mapping, size, weight)
        combined = ImageChops.lighter(line, fill)
        op = layer.get("op", "paint")
        if op != "paint":
            coverage = (ImageChops.multiply(coverage, combined) if op == "intersect"
                        else ImageChops.subtract(coverage, combined))
            result = Image.composite(result, image, coverage)
            continue
        patch = result.copy()
        if field and "inactive" in p:
            patch.paste(rgb(p["inactive"]), mask=fill)
        elif "fill" in layer:
            patch.paste(rgb(layer["fill"]), mask=fill)
        bevel = stroke.get("bevel", 0)
        if bevel:
            edge = line.filter(ImageFilter.MaxFilter(3))
            patch.paste((18, 12, 14), mask=edge.point(lambda c: c * min(1., bevel * 1.65)))
            combined = ImageChops.lighter(combined, edge)
        tone = Image.new("RGB", image.size, rgb(stroke["color"]))
        if field:
            x0, _, x1, _ = mask.getbbox()
            ramp = Image.new("L", (image.width, 1))
            ramp.putdata([max(0, min(255, round(255*(x-x0)/max(1, x1-x0-1)))) for x in range(image.width)])
            tone.paste(rgb(p["endColor"]), mask=ramp.resize(image.size))
            glow = line.filter(ImageFilter.GaussianBlur(max(.8, mask.width/size*.62)))
            glow = glow.point(lambda alpha: alpha*.42)
            patch.paste(tone, mask=glow)
            combined = ImageChops.lighter(combined, glow)
        if stroke.get("metallic"):
            edge = ImageChops.subtract(line, ImageChops.offset(line, 1, 1))
            tone.paste((255, 246, 202), mask=edge.point(lambda c: c * stroke["metallic"] * .68))
        opacity = stroke.get("opacity", 1.)
        patch.paste(tone, mask=line)
        result = Image.blend(result, patch, opacity)
        coverage = ImageChops.lighter(coverage, combined.point(lambda c: min(255, c * 3)))
    return Image.composite(result, image, ImageChops.multiply(coverage, mask))
