"""The common tile of an icon theme whose icons all sit on the same tile (Captiva), recovered from
its own pictures, so that drawn icons get exactly its shape, edges, reflections and shadow.

For one size, every picture of the theme with the usual tile outline is read; its face color is the
median of a band at the top of the tile. Each pixel then keeps the median of the pictures' alpha,
and the median of their lightness relative to their face color, counting only pictures where that
pixel is not part of the pictogram (lightness within LIMIT of the face). Pixels that every
pictogram covers take the median of their neighbours. The template is saved as a PNG: gray =
128 + lightness offset, alpha = alpha.

tinted(template, color) gives the tile in another color: each pixel is the color moved towards
white or black by the offset. Usage (in the icons folder, or with ICON_CREATOR_ROOT set):
    python theme_tile.py build captiva      write _source/third-party/<style>-tile/<size>.png
    python theme_tile.py sheet captiva      a control sheet: the templates in a few colors
"""
import json
import statistics
import sys
from pathlib import Path

from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

LIMIT = 46          # lightness offset beyond which a pixel belongs to a pictogram, not to the tile


def luma(r, g, b):
    return 0.299 * r + 0.587 * g + 0.114 * b


def pictures(theme: Path, size: int):
    """Pictures of one size (followed links, PNG only), with their alpha bounding box."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from theme_import import resolved
    out = []
    for sub in ("apps", "web"):
        folder = theme / f"{size}x{size}" / sub
        if not folder.is_dir():
            continue
        seen = set()
        for path in sorted(folder.glob("*.png")):
            try:
                real = resolved(path)
            except (ValueError, OSError):
                continue
            if real in seen:
                continue
            seen.add(real)
            im = Image.open(real).convert("RGBA")
            if im.size == (size, size):
                out.append(im)
    return out


def template(theme: Path, size: int) -> Image.Image:
    ims = pictures(theme, size)
    boxes = {}
    for im in ims:
        box = im.getchannel("A").point(lambda v: 255 if v > 200 else 0).getbbox()
        boxes.setdefault(box, []).append(im)
    box, ims = max(boxes.items(), key=lambda kv: len(kv[1]))      # the usual tile outline
    x0, y0, x1, y1 = box
    w = x1 - x0
    band = (x0 + w // 4, y0 + max(1, round(w * 0.03)), x1 - w // 4, y0 + max(2, round(w * 0.09)))
    data, bases = [], []
    for im in ims:
        px = im.load()
        face = [luma(*px[x, y][:3]) for x in range(band[0], band[2]) for y in range(band[1], band[3])]
        bases.append(statistics.median(face))
        data.append(im.tobytes())
    n = size * size
    alpha = bytearray(n)
    offset = [None] * n
    for p in range(n):
        k = 4 * p
        alpha[p] = int(statistics.median(d[k + 3] for d in data))
        values = []
        for d, base in zip(data, bases):
            if d[k + 3] < 8:
                continue
            v = luma(d[k], d[k + 1], d[k + 2]) - base
            if abs(v) <= LIMIT or alpha[p] < 200:      # the shadow and the edge: keep every picture
                values.append(v)
        if values:
            offset[p] = statistics.median(values)
    # holes (pixels every pictogram covers): median of the known neighbours, growing inwards
    for _ in range(size):
        holes = [p for p in range(n) if offset[p] is None and alpha[p] >= 8]
        if not holes:
            break
        filled = {}
        for p in holes:
            x, y = p % size, p // size
            near = [offset[q] for q in (p - 1, p + 1, p - size, p + size)
                    if 0 <= q < n and offset[q] is not None and abs(q % size - x) <= 1 and abs(q // size - y) <= 1]
            if near:
                filled[p] = statistics.median(near)
        for p, v in filled.items():
            offset[p] = v
    # pictograms cover the middle of the face in so many pictures that faint traces survive the
    # median there. The theme's faces are flat from left to right (they only darken from top to
    # bottom): inside the light edge, each row takes the median of a band just inside its left and
    # right edges, where no pictogram goes; the outline, the light edge and the shadow keep their
    # measured values
    mask = Image.new("L", (size, size))
    mask.putdata([255 if a > 200 else 0 for a in alpha])
    dist, cur = [0] * n, mask
    for k in range(1, size // 2):
        cur = cur.filter(ImageFilter.MinFilter(3))
        inside = cur.tobytes()
        if not any(inside):
            break
        for p in range(n):
            if inside[p]:
                dist[p] = k
    k = max(1, round(size * 0.015))           # the light edge: kept as measured
    reach = k + max(2, round(size * 0.06))      # the band that gives each row its level
    for y in range(size):
        row = range(y * size, (y + 1) * size)
        band = [offset[p] for p in row if k < dist[p] <= reach and offset[p] is not None]
        if band:
            level = statistics.median(band)
            for p in row:
                if dist[p] > k:
                    offset[p] = level
    out = Image.new("RGBA", (size, size))
    out.putdata([(g, g, g, a) for g, a in
                 ((max(0, min(255, round(128 + (offset[p] or 0)))), alpha[p]) for p in range(n))])
    return out, len(ims)


def tinted(tpl: Image.Image, color: str, depth: float = 1.0) -> Image.Image:
    """The template in a color: each pixel moved towards white (positive offset) or black.
    depth scales the offsets (the theme shades a white tile less than a colored one: 0.55)."""
    r0, g0, b0 = (int(color[k:k + 2], 16) for k in (1, 3, 5))
    base = luma(r0, g0, b0)
    out = []
    for g, _, _, a in tpl.getdata():
        off = (g - 128) * depth
        if off >= 0:
            t = min(1.0, off / max(1.0, 255 - base))
            px = tuple(round(c + (255 - c) * t) for c in (r0, g0, b0))
        else:
            t = min(1.0, -off / max(1.0, base))
            px = tuple(round(c * (1 - t)) for c in (r0, g0, b0))
        out.append(px + (a,))
    im = Image.new("RGBA", tpl.size)
    im.putdata(out)
    return im


def folder(root: Path, style: str) -> Path:
    return root / "_source" / "third-party" / f"{style}-tile"


def main() -> None:
    if len(sys.argv) != 3 or sys.argv[1] not in ("build", "sheet"):
        sys.exit(__doc__)
    root, style = paths.resolve_root(), sys.argv[2]
    series = json.loads((root / "_source" / "series.json").read_text(encoding="utf-8"))
    theme = root / series["imports"][style]["theme"]
    out = folder(root, style)
    if sys.argv[1] == "build":
        out.mkdir(parents=True, exist_ok=True)
        for size in sorted(int(p.name.split("x")[0]) for p in theme.iterdir() if p.is_dir() and "x" in p.name):
            tpl, count = template(theme, size)
            tpl.save(out / f"{size}.png")
            print(f"{size} px: tile from {count} pictures -> {out / f'{size}.png'}")
        return
    colors = ("#4F8FD9", "#B8B8B8", "#3A3A3A", "#E5484D", "#30A46C")
    sizes = sorted(int(p.stem) for p in out.glob("*.png") if p.stem.isdigit())
    big = Image.open(out / "256.png")
    sheet = Image.new("RGBA", (len(colors) * 270 + 10, 280 + 110), "#E2C4B0")
    for k, col in enumerate(colors):
        sheet.alpha_composite(tinted(big, col), (10 + k * 270, 10))
        x = 10 + k * 270
        for s in sizes:
            if s <= 96:
                sheet.alpha_composite(tinted(Image.open(out / f"{s}.png"), col), (x, 280))
                x += s + 4
    sheet.convert("RGB").save(out / "sheet.png")
    print(out / "sheet.png")


if __name__ == "__main__":
    main()
