"""Fit inferred graph fragments to broad surfaces using the public layer vocabulary."""
import math

from PIL import ImageColor

from material_analysis import hex_color
from cursor_engine import luminance
from pattern_geometry import validate_pattern


ARROWS = ["Arrow", "Help", "AppStarting"]
HANDS = ["Hand", "Pin", "Person"]


def clamp(x, low, high):
    return round(max(low, min(x, high)), 4)


def fit_path(fragment, center, bearing, reach):
    """Align the final run away from a protected tip. Keep the learned turn sequence."""
    angles = fragment.get("turns", [])
    lengths = fragment.get("lengths", [1])
    if angles and angles[0] < 0:
        angles = [-a for a in angles]
    direction = bearing - sum(angles)
    points = [center]
    for length, angle in zip(lengths, angles+[0]):
        distance = reach * length/sum(lengths)
        theta = math.radians(direction)
        x, y = points[-1]
        points.append([round(x+distance*math.cos(theta), 4), round(y+distance*math.sin(theta), 4)])
        direction += angle
    return points


def path_layers(part, key, roles, center, bearing, reach, size):
    points = fit_path(part, center, bearing, reach)
    # A thin trace needs higher contrast on the small and shaded cursor surface.
    rgb = ImageColor.getrgb(part["stroke"])
    target = 255 if sum(rgb) < 420 else 0
    trace = hex_color([v*.53 + target*.47 for v in rgb])
    width = clamp(part["width"]*40, .61, 1.12)
    props = dict(roles=roles, align="fixed", minSize=size)
    yield dict(id=key, primitive=dict(type="path", points=points),
               stroke=dict(color=trace, width=width), **props)
    if "size" in part:
        radius = clamp(part["size"][0]*1.95, .058, .085)
        if roles == HANDS:
            radius = round(radius*.86, 4)
        yield dict(id=key+"-end", primitive=dict(type="circle", center=center, radius=radius),
                   fill=part.get("core", part["color"]),
                   stroke=dict(color=part["color"], width=clamp(width*1.17, .77, 1.2),
                               metallic=.26, bevel=.12), **props)


def repetition(part, key, roles, start, span, size):
    n = min(part["count"], 6)
    pitch = span/n
    w, h = [clamp(pitch*d/part["width"], .02, pitch*.84) for d in part["size"]]
    x, y = start
    if part["kind"] == "rectangle-repeat":
        primitive = {"type": "rectangle", "from": start, "to": [round(x+w, 4), round(y+h, 4)]}
    else:
        primitive = dict(type="circle", center=[x+w/2, y+h/2], radius=min(w, h)*.44)
    return dict(id=key, roles=roles, minSize=size, primitive=primitive,
                transform=dict(type="repeat", delta=[round(pitch, 4), 0], count=n),
                stroke=dict(color=part["color"], width=.32 if "core" in part else .18),
                fill=part.get("core", part["color"]))


def adapt_palette(material, graph):
    """Reserve stable, contrasting node colors for accents on auto-analyzed artwork."""
    palette = material["palette"]
    body = luminance(ImageColor.getrgb(palette["primary"]))

    def contrast(color):
        y = luminance(ImageColor.getrgb(color))
        return (max(body, y)+.05)/(min(body, y)+.05)

    # Keep the stroke visible across the full gradient on broad surfaces.
    if any(c["confidence"] == "high" and c["kind"].endswith("path") for c in graph["candidates"]):
        primary, secondary = (ImageColor.getrgb(palette[k]) for k in ("primary", "secondary"))
        if contrast(palette["secondary"]) > 1.65:
            palette["secondary"] = hex_color([.73*a+.27*b for a, b in zip(primary, secondary)])
    for candidate in graph["candidates"]:
        color = candidate.get("color")
        if candidate["confidence"] != "high" or not color or contrast(color) < 3:
            continue
        if candidate["kind"].endswith("-path"):
            palette["highlight"] = color
        elif contrast(color) > contrast(palette["outline"]):
            palette["outline"] = color


def synthesize(graph):
    high = [c for c in graph["candidates"] if c["confidence"] == "high"]
    paths = [c for c in high if c["kind"].endswith("path")]
    repeat = next((c for c in high if c["kind"].endswith("-repeat")), None)
    layers = []
    if paths:
        main = max(paths, key=lambda p: ("size" in p, p["score"]))
        layers.extend(path_layers(main, "lead", ARROWS, [.49, .53], -90, .64, 32))
        layers.extend(path_layers(main, "stem", HANDS, [.505, .55], -90, .48, 32))
        if main["occurrences"] > main["support"]:
            layers.extend(path_layers(main, "side", HANDS, [.67, .84], 0, .39, 48))
            layers.extend(path_layers(main, "branch", ARROWS, [.306, .80], 0, .54, 96))
        layers.append(dict(id="axis", primitive=dict(type="path", points=fit_path(main, [.54, .60], -90, .67)),
                           stroke=layers[0]["stroke"], roles=["NWPen"], minSize=48,
                           align="principalAxis", anchor="centroid"))
    if repeat:
        layers.extend([repetition(repeat, "tabs", HANDS, [.29, .79], .34, 32 if repeat["count"] <= 3 else 64),
                       repetition(repeat, "ticks", ARROWS, [.10, .57], .26, 64 if paths else 32)])
        layers.append(dict(id="orbit", clip="spinner", roles=["Wait", "AppStarting"],
                           primitive={"type":"line", "from":[.5, .5], "to":[.5, -.1]},
                           transform=dict(type="radialRepeat", center=[.5, .5], count=repeat["count"]*3,
                                          startAngle=0, endAngle=360),
                           stroke=dict(color=repeat["color"], width=1.35), anchor="center"))
    if layers:
        validate_pattern({"motifs": layers})
    return layers
