"""Small opaque color regions at native scale, independent of global alignment."""
from dataclasses import dataclass
import math
import re
from statistics import median

from PIL import Image


@dataclass
class Mark:
    kind: str
    center: tuple
    size: tuple
    color: tuple
    core: tuple = ()


def regions(image):
    """Scan runs of the same adaptive palette index. Ignore antialiased transparency."""
    rgb = image.convert("RGB")
    labels = rgb.quantize(24, method=Image.Quantize.MEDIANCUT)
    labels.paste(255, mask=image.getchannel("A").point(lambda v: 255 if v < 242 else 0))
    data = labels.tobytes()
    w, h = image.size
    groups, previous = {}, []
    for y in range(h):
        row = []
        j = 0
        for match in re.finditer(rb"(.)\1*", data[y*w:(y+1)*w], re.S):
            color = match[1][0]
            if color == 255:
                continue
            left, right = match.span()
            while j < len(previous) and previous[j][1] <= left:
                j += 1
            near = []
            for k in range(j, len(previous)):
                a, b, c, comp = previous[k]
                if a >= right:
                    break
                if c == color and comp not in near:
                    near.append(comp)
            if near:
                region = min(near)
                for other in near:
                    if other != region:
                        groups[region].extend(groups.pop(other))
                        for span in previous + row:
                            if span[3] == other:
                                span[3] = region
            else:
                region = y*w + left
                groups[region] = []
            groups[region].append((left, right, y))
            row.append([left, right, color, region])
        previous = row
    for runs in groups.values():
        area = sum(b-a for a, b, _ in runs)
        if max(4, w*h*.00006) <= area <= w*h*.065:
            yield runs, area


def color_at(pixels, points):
    return tuple(round(median(ch)) for ch in zip(*(pixels[p][:3] for p in points)))


def compact(pixels, w, h, center, size, fullness, color):
    """Look for a differently colored closed band around a compact component."""
    x, y = center
    a, b = size
    if min(size) >= .64 * max(size) and fullness > .53:
        for factor in (.74, .91):
            r = (a + b) * factor / 2
            if min(x, y, w-1-x, h-1-y) <= r:
                continue
            points = [(round(x+r*math.cos(t*math.pi/8)), round(y+r*math.sin(t*math.pi/8)))
                      for t in range(16)]
            band = color_at(pixels, points)
            if math.dist(band, color) < 82:
                continue
            if sum(pixels[p][3] > 240 and math.dist(band, pixels[p][:3]) < 42 for p in points) >= 14:
                # A solid spot surrounded by a featureless field has no outer edge.
                outer = [(round(x+1.75*(u-x)), round(y+1.75*(v-y))) for u, v in points]
                if sum(0 <= u < w and 0 <= v < h and pixels[u, v][3] > 240
                       and math.dist(band, pixels[u, v][:3]) > 50 for u, v in outer) >= 9:
                    return Mark("ring", center, (2*r, 2*r), band, color)
    if fullness > .89:
        return Mark("rectangle", center, size, color)
    if .62 < fullness < .87 and min(size) >= .8 * max(size):
        return Mark("circle", center, size, color)


def primitives(image):
    """Return small marks and narrow components, with a work limit for noisy artwork."""
    pixels = image.load()
    w, h = image.size
    side = min(w, h)
    marks, strokes = [], []
    if side < 64:
        return marks, strokes
    for runs, area in regions(image):
        x0 = min(a for a, _, _ in runs)
        x1 = max(b for _, b, _ in runs)
        y0, y1 = min(c for _, _, c in runs), max(c for _, _, c in runs) + 1
        a, b = x1-x0, y1-y0
        span = max(a, b)
        if min(a, b) < 2:
            continue
        color = color_at(pixels, [((l+r-1)//2, y) for l, r, y in runs[::max(1, len(runs)//12)]])
        fullness = area / (a*b)
        if span <= .105 * side and min(a, b) >= .35*span and fullness >= .53:
            mark = compact(pixels, w, h, ((x0+x1-1)/2, (y0+y1-1)/2), (a, b), fullness, color)
            if mark:
                marks.append(mark)
        elif (.09*side <= span <= side*.96 and .005*side <= area/span <= .084*side
              and (fullness < .56 or min(a, b) <= span*.27)):
            strokes.append((area, runs, color))
    marks.sort(key=lambda m: (m.kind != "ring", -max(m.size)))
    strokes.sort(key=lambda item: -item[0])
    unique = []
    for m in marks:
        # A hole and its outer band describe one node, even across palette bins.
        if not any(math.dist(m.center, other.center) < .25*max(other.size) for other in unique):
            unique.append(m)
        if len(unique) == 96:
            break
    return unique, strokes[:24]
