"""The 17 Windows cursor roles: their drawing on a 32-unit grid, hotspot and animation, in three
forms (families of silhouettes): classic, rounded, modern.

Units are the pixels of the 32 px cursor. As in Windows' own cursors, the art sits in the top-left
of the canvas (the arrow uses 12 x 19 units, tip at 0,0) and the hotspot is a point; its pixel at
size n is floor(x * n / 32). Straight edges lie on whole units so that the 32 px cursor is crisp.

A drawing is made of parts, each ("shape", svg element) or ("stroke", path, width, cap):
- body: the cursor itself; the style fills it and outlines the union of its parts;
- accent: badges and glyphs (the "?", the pin, the person, orbiting dots) in the accent color,
  outlined too;
- marks: accent parts without outline (the spinner arc on its track, the sand of the hourglass);
- details: (paint, part) drawn last, paint being "line", "body" or "accent" (finger lines, holes).
"""
import math
from dataclasses import dataclass, field

# Registry value names, in the order of a scheme string (HKCU\Control Panel\Cursors\Schemes).
ROLES = ("Arrow", "Help", "AppStarting", "Wait", "Crosshair", "IBeam", "NWPen", "No", "SizeNS",
         "SizeWE", "SizeNWSE", "SizeNESW", "SizeAll", "UpArrow", "Hand", "Pin", "Person")
SETTINGS_NAMES = {
    "Arrow": "Normal select", "Help": "Help select", "AppStarting": "Working in background",
    "Wait": "Busy", "Crosshair": "Precision select", "IBeam": "Text select", "NWPen": "Handwriting",
    "No": "Unavailable", "SizeNS": "Vertical resize", "SizeWE": "Horizontal resize",
    "SizeNWSE": "Diagonal resize 1", "SizeNESW": "Diagonal resize 2", "SizeAll": "Move",
    "UpArrow": "Alternate select", "Hand": "Link select", "Pin": "Location select",
    "Person": "Person select",
}
ANIMATED = ("AppStarting", "Wait")
FRAMES = 36       # 30 images a second (Windows' aero_busy.ani: 18 frames of 3 jiffies, 20 a second)
JIFFIES = 2       # 2/60 s per frame: 1.2 s per loop
FORMS = {
    "classic": "Windows' silhouettes: arrow with a tail, double arrows, ring spinner",
    "rounded": "soft and thicker classic silhouettes: wide tail with a round end, thick shafts, round corners",
    "modern": "tailless dart, split resize heads around a dot, reticle, a Windows 11-like progress "
              "ring, disc badges; soft shadow",
}
ROUND = 2.0       # corner radius of the rounded and modern forms, in units (1 barely shows at 32 px)


def file_name(role: str) -> str:
    return role.lower() + (".ani" if role in ANIMATED else ".cur")


@dataclass
class Drawing:
    body: list = field(default_factory=list)
    accent: list = field(default_factory=list)
    marks: list = field(default_factory=list)
    details: list = field(default_factory=list)
    hotspot: tuple = (0.0, 0.0)
    box: tuple = (0.0, 0.0, 32.0, 32.0)    # extent of the art, for gradients
    role: str = ""
    orbit: tuple | None = None
    line_min: float = 0.0       # the form's thinnest outline (modern: 1), whatever the look
    shadow: tuple | None = None  # the form's soft shadow, used when the look has none
    spinner: list = field(default_factory=list)   # trackless arcs: a thin rim, then the spinner color


# ── SVG helpers ────────────────────────────────────────────────────────────

def f(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".")


def poly(points) -> str:
    """Polygon; a point may carry a third value (its corner radius in rounded forms), ignored here."""
    return '<polygon points="' + " ".join(f"{f(p[0])},{f(p[1])}" for p in points) + '"/>'


def rounded_path(points, r: float = ROUND) -> str:
    """Closed path through the points, each corner cut by up to r units and joined by a quadratic
    curve through the corner; a point (x, y, radius) sets its own radius (0: a sharp tip)."""
    pts = [(p[0], p[1], p[2] if len(p) > 2 else r) for p in points]
    corners = []
    for i in range(len(pts)):
        (x0, y0, _), (x1, y1, rr), (x2, y2, _) = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
        l0, l2 = math.hypot(x0 - x1, y0 - y1), math.hypot(x2 - x1, y2 - y1)
        rr = min(rr, l0 / 2, l2 / 2)
        corners.append(((x1 + (x0 - x1) * rr / l0, y1 + (y0 - y1) * rr / l0), (x1, y1),
                        (x1 + (x2 - x1) * rr / l2, y1 + (y2 - y1) * rr / l2), rr))
    d = f"M{f(corners[0][2][0])} {f(corners[0][2][1])}"
    for i in range(1, len(corners) + 1):
        a, p, b, rr = corners[i % len(corners)]
        d += f"L{f(a[0])} {f(a[1])}"
        if rr > 0:
            d += f"Q{f(p[0])} {f(p[1])} {f(b[0])} {f(b[1])}"
    return d + "Z"


def shape(points, form: str, r: float = ROUND) -> tuple:
    """A polygon part: sharp corners in the classic form, rounded ones in the others."""
    if form == "classic":
        return ("shape", poly(points))
    return ("shape", f'<path d="{rounded_path(points, r)}"/>')


def cap(name: str, form: str) -> str:
    return name if form == "classic" else "round"


def rect(x, y, w, h, r=0) -> str:
    rr = f' rx="{f(r)}"' if r else ""
    return f'<rect x="{f(x)}" y="{f(y)}" width="{f(w)}" height="{f(h)}"{rr}/>'


def circle(cx, cy, r) -> str:
    return f'<circle cx="{f(cx)}" cy="{f(cy)}" r="{f(r)}"/>'


def ring_path(cx, cy, r) -> str:
    return f"M{f(cx - r)} {f(cy)}a{f(r)} {f(r)} 0 1 0 {f(2 * r)} 0a{f(r)} {f(r)} 0 1 0 {f(-2 * r)} 0"


def arc_path(cx, cy, r, start, sweep) -> str:
    """Arc from angle `start` (degrees, 0 = right, clockwise on screen) over `sweep` degrees."""
    a0, a1 = math.radians(start), math.radians(start + sweep)
    x0, y0 = cx + r * math.cos(a0), cy + r * math.sin(a0)
    x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
    return f"M{f(x0)} {f(y0)}A{f(r)} {f(r)} 0 {int(sweep > 180)} 1 {f(x1)} {f(y1)}"


def line(x0, y0, x1, y1) -> str:
    return f"M{f(x0)} {f(y0)}L{f(x1)} {f(y1)}"


def placed(points, angle, cx, cy) -> list:
    """Points rotated by `angle` degrees (clockwise on screen) about the origin, then moved to
    cx, cy; a third value (corner radius) is kept."""
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    return [(cx + p[0] * c - p[1] * s, cy + p[0] * s + p[1] * c) + tuple(p[2:]) for p in points]


# ── shapes ─────────────────────────────────────────────────────────────────

ARROW = [(1, 1, 0), (1, 16), (4.6, 12.5), (7.4, 18.6), (9.6, 17.6), (6.9, 11.5), (11.5, 11.5)]
QUESTION = "M15.4 12.4A3.1 3.1 0 1 1 20 15.1Q18.5 15.9 18.5 17.6"
PEN = [(1.2, 1.2, 0), (6.58, 2.9), (17.89, 14.21), (14.21, 17.89), (2.9, 6.58)]
PEN_CAP = [(15.77, 12.09), (17.89, 14.21), (14.21, 17.89), (12.09, 15.77)]
UP = [(4.5, 1, .5), (8, 5), (5.5, 5), (5.5, 20), (3.5, 20), (3.5, 5), (1, 5)]
MOVE = [(11.5, 1, .5), (15, 5), (12.5, 5), (12.5, 10.5), (18, 10.5), (18, 8), (22, 11.5, .5), (18, 15),
        (18, 12.5), (12.5, 12.5), (12.5, 18), (15, 18), (11.5, 22, .5), (8, 18), (10.5, 18),
        (10.5, 12.5), (5, 12.5), (5, 15), (1, 11.5, .5), (5, 8), (5, 10.5), (10.5, 10.5), (10.5, 5),
        (8, 5)]
PIN = "M24 28.5C21.5 25 20 23.2 20 19.5A4 4 0 0 1 28 19.5C28 23.2 26.5 25 24 28.5Z"
# rounded form: a tail 3.4 units wide (2.5 in classic) whose end is a half circle
SOFT_ARROW = [(1, 1, 0), (1, 16, 2), (4.4, 12.6, 1), (6.9, 18.38, 1.7), (10.02, 17.03, 1.7), (7.63, 11.5, 1),
              (11.8, 11.5, 2)]
SOFT_UP = [(5, 1, .8), (9, 5.5), (6.5, 5.5), (6.5, 20, 1.5), (3.5, 20, 1.5), (3.5, 5.5), (1, 5.5)]
# modern form: a full dart with a softened tip (hotspot 1,1): 13 x 17 px with a 1 px outline, the
# size of Windows 11-style packs. A screen capture showed their outline is 1 px of pure black, not
# the 1.5 px a zoomed file suggested: MODERN_LINE adds no weight any more.
DART = [(1, 1, .8), (1, 16, 2.0), (5.8, 12.6, 1.6), (12.4, 11.6, 2.0)]   # left edge on a whole unit: crisp
QUESTION_M = "M17 13.8A3.1 3.1 0 1 1 21.6 16.5Q20.1 17.3 20.1 19"
MODERN_LINE = 1.0
MODERN_SHADOW = (1.2, 1.2, "#000000", 1.1, 0.30)   # dx, dy, color, blur, opacity (units): down and right
SLIM_PEN = [(1.8, 1.8, 0), (6.39, 3.57, .4), (16.65, 13.83, 1.4), (13.83, 16.65, 1.4), (3.57, 6.39, .4)]
SLIM_PEN_CAP = [(14.52, 11.7, .3), (16.65, 13.83, 1.4), (13.83, 16.65, 1.4), (11.7, 14.52, .3)]


def double_arrow(length, head_w=3.5, head_h=4.0, shaft=1.0) -> list:
    """A vertical double-headed arrow centered on the origin."""
    h = length / 2
    return [(0, -h, .5), (head_w, -h + head_h), (shaft, -h + head_h), (shaft, h - head_h),
            (head_w, h - head_h), (0, h, .5), (-head_w, h - head_h), (-shaft, h - head_h),
            (-shaft, -h + head_h), (-head_w, -h + head_h)]


def four_arrow(tip=10.5, head_w=3.5, head_h=4.0, shaft=1.0) -> list:
    """A four-headed cross centered on the origin (the classic form keeps its MOVE points)."""
    arm = [(-shaft, -(tip - head_h)), (-head_w, -(tip - head_h)), (0, -tip, .5),
           (head_w, -(tip - head_h)), (shaft, -(tip - head_h)), (shaft, -shaft)]
    return [p for a in (0, 90, 180, 270) for p in placed(arm, a, 0, 0)]


def head(tip, base, half) -> list:
    """An arrowhead pointing up from the origin (modern resize cursors)."""
    return [(0, -tip, .6), (half, -base, .9), (-half, -base, .9)]


def _spinner(d: Drawing, cx, cy, r, width, frame) -> None:
    """A ring track (body) and an accent arc that turns 360 / FRAMES degrees per frame."""
    d.body.append(("stroke", ring_path(cx, cy, r), width, "butt"))
    start = -90 + (frame or 0) * 360 / FRAMES
    d.marks.append(("stroke", arc_path(cx, cy, r, start, 120), width - 0.4, "round"))


def ring_arc(t: float) -> tuple:
    """(start, sweep) in degrees of the progress ring at time t of the loop (0 to 1), as Windows
    11's indeterminate ring: the head runs ahead while the tail creeps (the arc grows from 20 to
    260 degrees), then the tail catches up. Over a loop head and tail both turn 360 degrees, so
    the last frame flows into the first."""
    def smooth(x):
        return x * x * (3 - 2 * x)
    if t < 0.5:
        tail, sweep = 120 * t, 20 + 240 * smooth(2 * t)
    else:
        tail, sweep = 120 * t + 240 * smooth(2 * t - 1), 260 - 240 * smooth(2 * t - 1)
    return tail - 90, sweep


def _progress_ring(d: Drawing, cx, cy, r, width, frame) -> None:
    d.orbit = (cx, cy, r)
    start, sweep = ring_arc((frame or 0) / FRAMES)
    d.spinner.append(("stroke", arc_path(cx, cy, r, start, sweep), width, "round"))


def _hourglass(d: Drawing, x0, y0, w, h, frame) -> None:
    """Pixel-art hourglass (for the retro look): glass in the body, sand as accent marks that run
    from the top bulb to the bottom one over the loop."""
    x1, y1, cx, cy, bar = x0 + w, y0 + h, x0 + w / 2, y0 + h / 2, 2
    d.body += [("shape", rect(x0, y0, w, bar)), ("shape", rect(x0, y1 - bar, w, bar)),
               ("shape", poly([(x0 + 1, y0 + bar), (x1 - 1, y0 + bar), (cx + 1, cy),
                               (x1 - 1, y1 - bar), (x0 + 1, y1 - bar), (cx - 1, cy)]))]
    t = (frame or 0) / FRAMES
    room = cy - (y0 + bar) - 1.5                       # height of the sand in a full bulb
    half = w / 2 - 2.5
    top = room * (1 - t)
    if top > 0.5:
        d.marks.append(("shape", poly([(cx - half * (1 - t), cy - 1 - top), (cx + half * (1 - t), cy - 1 - top),
                                       (cx, cy - 1)])))
    bottom = room * t
    if bottom > 0.5:
        base = y1 - bar
        d.marks.append(("shape", poly([(cx - half * t ** 0.5, base), (cx + half * t ** 0.5, base),
                                       (cx, base - bottom)])))
    if 0 < t:
        d.marks.append(("stroke", line(cx, cy, cx, y1 - bar), 1, "butt"))


def _hand(d: Drawing) -> None:
    d.body += [
        ("shape", rect(4, 1, 4, 13, 2)),              # index finger, tip at (6, 0) with the outline
        ("shape", rect(7.6, 7.6, 3.8, 8, 1.9)),       # folded fingers
        ("shape", rect(11, 8.6, 3.6, 7.4, 1.8)),
        ("shape", rect(14.2, 10, 3.4, 6.6, 1.7)),
        ("shape", "<path d=\"M4 12.5H17.6V17Q17.6 22.5 12.5 22.5H8.5Q4 22.5 4 18Z\"/>"),  # palm
        ("stroke", line(2.7, 13.6, 5.4, 18.2), 3.4, "round"),                          # thumb
    ]
    d.details += [("line", ("stroke", line(7.5, 9, 7.5, 13), 1, "butt")),      # whole pixels at 32 px
                  ("line", ("stroke", line(11.5, 10, 11.5, 13), 1, "butt")),
                  ("line", ("stroke", line(14.5, 11, 14.5, 14), 1, "butt"))]


def _smooth_hand(d: Drawing) -> None:
    """Modern hand: the index finger and one rounded fist, no finger lines (placed so that the
    outline of the form stays inside the canvas)."""
    d.body += [("shape", rect(4.2, 1.6, 4, 12.4, 2)), ("shape", rect(4.2, 8.6, 13.6, 14.2, 4.2)),
               ("stroke", line(3.4, 13.8, 6, 18.2), 3.4, "round")]


def _disc_badge(d: Drawing, glyph: str) -> None:
    """Modern badge: an accent disc with a pin or a person cut in the body color."""
    d.accent.append(("shape", circle(24, 23.5, 6)))
    if glyph == "pin":
        d.details += [("body", ("shape", '<path d="M24 28.2C22.6 26.4 21.6 25.2 21.6 23.4'
                                          'A2.4 2.4 0 0 1 26.4 23.4C26.4 25.2 25.4 26.4 24 28.2Z"/>')),
                      ("accent", ("shape", circle(24, 23.3, 0.9)))]
    else:
        d.details += [("body", ("shape", circle(24, 21.4, 1.9))),
                      ("body", ("shape", '<path d="M20.4 27.6Q20.4 24.2 24 24.2Q27.6 24.2 27.6 27.6Z"/>'))]


# ── roles ──────────────────────────────────────────────────────────────────

def draw(role: str, frame: int | None = None, variant: str | None = None, form: str = "classic") -> Drawing:
    """The drawing of a role in a form (frame: 0 to FRAMES - 1 for the animated ones). variant
    "hourglass" replaces the spinner of the busy cursors by an hourglass."""
    if form not in FORMS:
        raise ValueError(f"unknown form {form}; forms: {', '.join(FORMS)}")
    if role not in ROLES:
        raise ValueError(f"unknown role {role}")
    d = Drawing(role=role)
    (_modern if form == "modern" else _classic)(d, role, frame, variant, form)
    return d


def _classic(d: Drawing, role: str, frame, variant, form: str) -> None:
    """The classic form, and the rounded one (the same roles made softer and thicker)."""
    soft = form == "rounded"
    if role in ("Arrow", "Help", "AppStarting"):
        d.body.append(shape(SOFT_ARROW if soft else ARROW, form))
        d.box = (0, 0, 13, 20)
    if role == "Help":
        d.accent += [("stroke", QUESTION, 2.2, "round"), ("shape", circle(18.5, 20.9, 1.25))]
        d.box = (0, 0, 24, 24)
    elif role == "AppStarting":
        if variant == "hourglass":
            _hourglass(d, 15, 15, 9, 14, frame)
        else:
            _spinner(d, 17.6, 21.6, 4.4, 2.9 if soft else 2.4, frame)
        d.box = (0, 0, 25, 29)
    elif role == "Wait":
        if variant == "hourglass":
            _hourglass(d, 9, 5, 14, 22, frame)
        else:
            _spinner(d, 16, 16, 7.6, 3.9 if soft else 3.2, frame)
        d.hotspot, d.box = (16, 16), (6, 6, 26, 26)
    elif role == "Crosshair":
        c = 15.5
        for x0, y0, x1, y1 in ((c, 5.5, c, 12.5), (c, 18.5, c, 25.5), (5.5, c, 12.5, c), (18.5, c, 25.5, c)):
            d.body.append(("stroke", line(x0, y0, x1, y1), 1, cap("square", form)))
        d.hotspot, d.box = (c, c), (4, 4, 27, 27)
    elif role == "IBeam":
        d.body += [("stroke", line(4.5, 2.5, 4.5, 21.5), 1, cap("square", form)),
                   ("stroke", line(1.5, 2.5, 7.5, 2.5), 1, cap("square", form)),
                   ("stroke", line(1.5, 21.5, 7.5, 21.5), 1, cap("square", form))]
        d.hotspot, d.box = (4.5, 12), (0, 1, 9, 23)
    elif role == "NWPen":
        d.body.append(shape(PEN, form))
        d.accent.append(shape(PEN_CAP, form, .6))
        d.details.append(("line", ("stroke", line(6.58, 2.9, 2.9, 6.58), 0.8, "butt")))
        d.box = (0, 0, 19, 19)
    elif role == "No":
        c, r, w = 8.5, 6.0, (3.0 if soft else 2.4)
        k = r * math.sqrt(0.5)
        d.body += [("stroke", ring_path(c, c, r), w, "butt"),
                   ("stroke", line(c - k, c - k, c + k, c + k), w, cap("butt", form))]
        d.hotspot, d.box = (c, c), (0, 0, 17, 17)
    elif role in ("SizeNS", "SizeWE"):
        vertical = role == "SizeNS"
        m = 5 if soft else 4.5                 # thicker arrows need a wider box
        cx, cy = (m, 11.5) if vertical else (11.5, m)
        arrow = double_arrow(21, 4, 4.5, 1.5) if soft else double_arrow(21)
        d.body.append(shape(placed(arrow, 0 if vertical else 90, cx, cy), form))
        d.hotspot, d.box = (cx, cy), ((0, 0, 2 * m, 23) if vertical else (0, 0, 23, 2 * m))
    elif role in ("SizeNWSE", "SizeNESW"):
        arrow = double_arrow(19, 3.8, 4.2, 1.4) if soft else double_arrow(19)
        d.body.append(shape(placed(arrow, -45 if role == "SizeNWSE" else 45, 8.5, 8.5), form))
        d.hotspot, d.box = (8.5, 8.5), (0, 0, 17, 17)
    elif role == "SizeAll":
        d.body.append(shape(placed(four_arrow(10.5, 3.5, 4.2, 1.5), 0, 11.5, 11.5) if soft else MOVE, form))
        d.hotspot, d.box = (11.5, 11.5), (0, 0, 23, 23)
    elif role == "UpArrow":
        d.body.append(shape(SOFT_UP if soft else UP, form))
        d.hotspot, d.box = ((5, 0), (0, 0, 10, 21)) if soft else ((4.5, 0), (0, 0, 9, 21))
    elif role in ("Hand", "Pin", "Person"):
        _hand(d)
        d.hotspot, d.box = (6, 0), (0, 0, 19, 24)
        if role == "Pin":
            d.accent.append(("shape", f'<path d="{PIN}"/>'))
            d.details.append(("body", ("shape", circle(24, 19.5, 1.6))))
            d.box = (0, 0, 29, 30)
        elif role == "Person":
            d.accent += [("shape", circle(24, 18.6, 2.7)),
                         ("shape", '<path d="M18.6 28.4Q18.6 22.6 24 22.6Q29.4 22.6 29.4 28.4Z"/>')]
            d.box = (0, 0, 30, 30)


def _modern(d: Drawing, role: str, frame, variant, form: str) -> None:
    """The modern form: other silhouettes for the same roles, an outline of at least one unit and a
    soft shadow (when the look has none)."""
    d.line_min, d.shadow = MODERN_LINE, MODERN_SHADOW
    if role in ("Arrow", "Help", "AppStarting"):
        d.body.append(shape(DART, form))
        d.hotspot, d.box = (1, 1), (0, 0, 15, 18)
    if role == "Help":
        d.accent += [("stroke", QUESTION_M, 2.2, "round"), ("shape", circle(20.1, 22.3, 1.25))]
        d.box = (0, 0, 26, 26)
    elif role == "AppStarting":
        if variant == "hourglass":
            _hourglass(d, 15, 15, 9, 14, frame)
        else:
            _progress_ring(d, 19.5, 21.5, 4.2, 2.4, frame)
        d.box = (0, 0, 27, 29)
    elif role == "Wait":
        if variant == "hourglass":
            _hourglass(d, 9, 5, 14, 22, frame)
        else:
            _progress_ring(d, 16, 16, 7.4, 2.8, frame)
        d.hotspot, d.box = (16, 16), (4, 4, 28, 28)
    elif role == "Crosshair":
        c = 15.5
        d.body += [("stroke", ring_path(c, c, 6.5), 1.2, "butt"), ("shape", circle(c, c, .9))]
        for x0, y0, x1, y1 in ((c, 4.5, c, 10.5), (c, 20.5, c, 26.5), (4.5, c, 10.5, c), (20.5, c, 26.5, c)):
            d.body.append(("stroke", line(x0, y0, x1, y1), 1, "round"))
        d.hotspot, d.box = (c, c), (3, 3, 28, 28)
    elif role == "IBeam":
        d.body += [("stroke", line(5, 4.6, 5, 19.4), 1, "butt"),
                   ("stroke", "M2.5 2.5Q5 2.5 5 4.6Q5 2.5 7.5 2.5", 1, "round"),
                   ("stroke", "M2.5 21.5Q5 21.5 5 19.4Q5 21.5 7.5 21.5", 1, "round")]
        d.hotspot, d.box = (5, 12), (0, 1, 10, 23)
    elif role == "NWPen":
        d.body.append(shape(SLIM_PEN, form))
        d.accent.append(shape(SLIM_PEN_CAP, form))
        d.details.append(("line", ("stroke", line(6.39, 3.57, 3.57, 6.39), 0.8, "butt")))
        d.hotspot, d.box = (1, 1), (0, 0, 18, 18)
    elif role == "No":
        c, k = 9, 4.3
        d.body.append(("shape", circle(c, c, 7)))
        d.details.append(("line", ("stroke", line(c - k, c - k, c + k, c + k), 2.0, "round")))
        d.hotspot, d.box = (c, c), (0, 0, 18, 18)
    elif role in ("SizeNS", "SizeWE", "SizeNWSE", "SizeNESW", "SizeAll"):
        # heads and center dot apart even with the outline of the form
        if role == "SizeNS":
            (cx, cy), angles, tip = (5.5, 11.5), (0, 180), (10.5, 5.2, 4)
            d.box = (0, 0, 11, 23)
        elif role == "SizeWE":
            (cx, cy), angles, tip = (11.5, 5.5), (90, 270), (10.5, 5.2, 4)
            d.box = (0, 0, 23, 11)
        elif role == "SizeAll":
            (cx, cy), angles, tip = (11.5, 11.5), (0, 90, 180, 270), (10.5, 6, 3)
            d.box = (0, 0, 23, 23)
        else:
            a = -45 if role == "SizeNWSE" else 45
            (cx, cy), angles, tip = (9, 9), (a, a + 180), (9.3, 4.8, 3.4)
            d.box = (0, 0, 18, 18)
        for a in angles:
            d.body.append(shape(placed(head(*tip), a, cx, cy), form))
        d.body.append(("shape", circle(cx, cy, 1.3)))
        d.hotspot = (cx, cy)
    elif role == "UpArrow":
        d.body += [shape([(5.5, 1, .5), (9.5, 6.4, .9), (1.5, 6.4, .9)], form),   # tip on row 0: pixel art keeps it
                   ("stroke", line(5.5, 6, 5.5, 20), 2, "round")]
        d.hotspot, d.box = (5.5, .5), (0, 0, 11, 22)
    elif role in ("Hand", "Pin", "Person"):
        _smooth_hand(d)
        d.hotspot, d.box = (6.2, .5), (0, 0, 20, 25)
        if role != "Hand":
            _disc_badge(d, "pin" if role == "Pin" else "person")
            d.box = (0, 0, 31, 31)


def hotspot_pixel(d: Drawing, n: int) -> tuple:
    x, y = d.hotspot
    return min(n - 1, int(x * n / 32)), min(n - 1, int(y * n / 32))
