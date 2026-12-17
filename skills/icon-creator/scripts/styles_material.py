"""Material style: lowpoly. It draws every shape (folder, tile, file, drive) through folder_icons'
carrier() and paints the emblem with its paint_* functions; facets are finer from 32 px.

folder_icons registers it with STYLES.update(make(globals())): the helpers come from its
namespace, so this module imports nothing from it (no circular import).
"""
import math


def make(ns: dict) -> dict:
    carrier, paint_mono, tone = ns["carrier"], ns["paint_mono"], ns["tone"]
    face_of, num, DRIVE_GEOMETRY = ns["face_of"], ns["num"], ns["DRIVE_GEOMETRY"]

    def clipped(i, content):
        """Content kept inside the face of the shape (clip set by carrier)."""
        return f'<g clip-path="url(#clip{i})">{content}</g>'

    def led(shape, n, color):
        """The drive's light again, on top of a style's own face effects."""
        if shape != "drive":
            return ""
        lx, ly, side = DRIVE_GEOMETRY[n][4]
        return (f'<rect x="{lx}" y="{ly}" width="{side}" height="{side}" '
                f'rx="{num(side / 2 if n >= 32 else 0)}" fill="{color}"/>')

    # ── lowpoly ───────────────────────────────────────────────────────────

    def facets(l, r, top, bottom, cols, rows, seed):
        """Triangles covering the box: a grid whose inner points are moved a little (always the
        same way for a given seed), each cell cut along a diagonal."""
        def jitter(x, y, k):
            v = math.sin(x * 12.9898 + y * 78.233 + seed * 3.7 + k) * 43758.5453
            return v - math.floor(v) - 0.5
        pts = {}
        for a in range(cols + 1):
            for b in range(rows + 1):
                x = l + (r - l) * a / cols
                y = top + (bottom - top) * b / rows
                if 0 < a < cols:
                    x += jitter(a, b, 1) * (r - l) / cols * 0.5
                if 0 < b < rows:
                    y += jitter(a, b, 2) * (bottom - top) / rows * 0.5
                pts[a, b] = (x, y)
        tris = []
        for a in range(cols):
            for b in range(rows):
                p, q, s, t = pts[a, b], pts[a + 1, b], pts[a + 1, b + 1], pts[a, b + 1]
                if (a + b) % 2:
                    tris += [(p, q, s), (p, s, t)]
                else:
                    tris += [(p, q, t), (q, s, t)]
        return tris

    def style_lowpoly(n, c, d, i, shape="folder"):
        """Low-poly: the face cut into flat triangles of slightly different lightness, lighter
        towards the top left (3 to 5 large facets at 16 px), thin seams from 64 px; white emblem."""
        l, r, top, bottom, _ = face_of(shape, n)
        df, bf, d = carrier(shape, n, i, d, back=tone(c, L=0.44, chroma=1.1), front=tone(c, L=0.60, chroma=1.1),
                            light=("#FFFFFF", None))
        cols, rows = (2, 1) if n < 32 else (3, 2) if n < 64 else (4, 3) if n < 256 else (6, 4)
        polys = []
        for p, q, s in facets(l, r, top, bottom, cols, rows, seed=7):
            cx, cy = (p[0] + q[0] + s[0]) / 3, (p[1] + q[1] + s[1]) / 3
            lift = 0.10 * (1 - (cx - l) / (r - l)) + 0.10 * (1 - (cy - top) / (bottom - top))
            wobble = 0.035 * math.sin(cx * 0.9 + cy * 1.7)
            seam = f' stroke="{tone(c, L=0.54)}" stroke-width="{num(n / 256)}"' if n >= 64 else ""
            polys.append(f'<polygon points="{num(p[0])},{num(p[1])} {num(q[0])},{num(q[1])} {num(s[0])},{num(s[1])}" '
                         f'fill="{tone(c, L=0.54 + lift + wobble, chroma=1.1)}"{seam}/>')
        bf += clipped(i, "".join(polys)) + led(shape, n, "#FFFFFF")
        de, be = paint_mono(d, n, i, "#FFFFFF", shadow=(tone(c, L=0.25), 0.35))
        return df + de, bf + be

    return {
        "lowpoly": ("flat triangles of slightly different lightness, lit from the top left", style_lowpoly),
    }
