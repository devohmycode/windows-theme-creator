"""Shared emblem placement, reproducible textures and pixel grid scaling."""
import math


def _hash(*v) -> float:
    """A repeatable pseudo-random number in [0, 1)."""
    x = math.sin(sum(a * b for a, b in zip(v, (12.9898, 78.233, 37.719, 4.581)))) * 43758.5453
    return x - math.floor(x)


def placer(ns: dict):
    """Build the size-aware placement function shared by tile and coin renderers."""
    pixel_box, num = ns["pixel_box"], ns["num"]

    def place(d, n, cx, cy, size):
        """The emblem centered on (cx, cy), its longer side `size`; a pixel pattern is enlarged by
        a whole factor only, and moves by whole pixels, to stay sharp."""
        x0, y0, x1, y1 = pixel_box(d)
        if d["pixel"]:
            k = max(1, int(size // max(x1 - x0, y1 - y0)))
            w, h = (x1 - x0) * k, (y1 - y0) * k
            tx, ty = round(cx - w / 2) - x0 * k, round(cy - h / 2) - y0 * k
            return {**d, "transform": f"translate({tx} {ty}) scale({k})", "scale": k, "tx": tx, "ty": ty}
        s = (d["scale"] if d["transform"] else 1.0) * size / max(x1 - x0, y1 - y0)
        bx0, by0, bx1, by1 = d["box"]
        tx, ty = cx - (bx0 + bx1) / 2 * s, cy - (by0 + by1) / 2 * s
        return {**d, "scale": s, "tx": tx, "ty": ty, "transform": f"translate({num(tx)} {num(ty)}) scale({num(s)})"}

    return place
