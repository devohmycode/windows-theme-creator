"""Show the actual encoded 32 px cursors, without installing them."""
import base64
import html
import io
import math
import re
from pathlib import Path

from cursor_engine import replace_file
from cursor_files import read_cursor
from material_analysis import load_material
from pattern_analysis import detect, references
from pattern_engine import decorate
from roles import ANIMATED, FRAMES, JIFFIES, ROLES, SETTINGS_NAMES, file_name


def strip(path: Path, role: str) -> str:
    from PIL import Image

    cur = read_cursor(path)
    if role in ANIMATED:
        if (cur["kind"] != "ani" or cur["frame_count"] != FRAMES or cur["steps"] != FRAMES
                or cur["jiffies"] != JIFFIES or cur["rates"] is not None or cur["sequence"] is not None):
            raise ValueError(f"Unexpected animation in {path}")
        groups = cur["frames"]
    else:
        if cur["kind"] != "cur":
            raise ValueError(f"Expected a static pointer in {path}")
        groups = [cur["entries"]]
    atlas = Image.new("RGBA", (32 * len(groups), 32))
    for i, entries in enumerate(groups):
        entry = next((e for e in entries if e["size"] == 32), None)
        if not entry or entry["image"] is None:
            raise ValueError(f"Missing 32px image in {path}")
        if i == 0:
            x, y = entry["hotspot"]
        elif (x, y) != entry["hotspot"]:
            raise ValueError(f"Moving hotspot in {path}")
        atlas.paste(entry["image"], (32 * i, 0))
    buffer = io.BytesIO()
    atlas.save(buffer, "PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    motion = "moving" if len(groups) > 1 else "still"
    return (f'<div class="tile" title="{role} · {x}, {y}"><span style="--x:{x};--y:{y}">'
            f'<img alt="" class="{motion}" src="data:image/png;base64,{encoded}"></span>'
            f'<small>{SETTINGS_NAMES[role]}</small><code>{x}, {y}</code></div>')


def detail_panel(folder: Path) -> str:
    """Include actual large entries so viewers can inspect the high-DPI surface."""
    images = []
    for role in ("Arrow", "Hand", "NWPen"):
        entries = read_cursor(folder / file_name(role))["entries"]
        large = next((e["image"] for e in entries if e["size"] == 128), None)
        if large is None:
            return ""
        stream = io.BytesIO()
        large.save(stream, "PNG")
        src = base64.b64encode(stream.getvalue()).decode("ascii")
        images.append(f'<img alt="{role}" src="data:image/png;base64,{src}">')
    return '<div class="detail">' + "".join(images) + '</div>'


def caption(folder: Path) -> str:
    path = folder / "material.json"
    if not path.exists():
        return "Standard finish"
    m = load_material(path)
    colors = "".join(f'<i style="background:{color}" title="{key} {color}"></i>'
                     for key, color in m["palette"].items())
    label = m["structure"]["pattern"].capitalize()
    if m.get("motifs"):
        label = f'{len(m["motifs"])} motifs'
        if m.get("ornament", "balanced") != "balanced":
            label += " / " + m["ornament"]
    return (f'{label} · {m["detail"]} · '
            f'{len(m["tiles"])} textures <aside>{colors}</aside>')


def lattice_panel(g):
    """Illustrate both measured translation axes without embedding an icon emblem."""
    colors = g["colors"]
    angle, skew = math.radians(g["angle"]), math.radians(g["skew"])
    dx, dy = 9*math.cos(angle), 9*math.sin(angle)
    sx, sy = 9*g["ratio"]*math.cos(angle+skew), 9*g["ratio"]*math.sin(angle+skew)
    radius = 4.5*g["diameter"]*min(g["ratio"], 1)
    points = []
    for i in range(-2, 3):
        for j in range(-2, 3):
            x, y = 26+dx*i+sx*j, 26+dy*i+sy*j
            color = colors.get("inactive", colors["active"]) if max(abs(i), abs(j)) == 2 else colors["active"]
            points.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius:.2f}" fill="{color}"/>')
    states = "Active and inactive cells" if "inactive" in colors else "Single cell tone"
    return (f'<div class="analysis"><strong>REFERENCE GEOMETRY</strong><div class="findings">'
            f'<div class="finding"><svg width="48" height="48" viewBox="0 0 52 52" aria-hidden="true">'
            f'<rect width="52" height="52" fill="{colors["background"]}"/>{"".join(points)}</svg>'
            f'<div>Point lattice · {g["columns"]} × {g["rows"]} · {g["support"]}/{g["samples"]} images'
            f'<br><small>{g["confidence"].capitalize()} confidence · score {g["score"]:.2f}</small></div></div>'
            f'<div>{states}<br><small>Axis angle {g["skew"]:g}° · pitch {g["pitch"]:.2%} of the short side'
            f'</small></div></div><small>Source dimensions are estimates. The preview adapts the spacing '
            f'to each pointer size. Saved sets may use different geometry.</small></div>')


def geometry_panel(icons):
    """Recompute evidence from references, independent of any manual overrides."""
    _, evidence = detect(icons)
    if evidence.get("selection") == "pointLattice":
        return lattice_panel(evidence["lattice"])
    graph = evidence.get("graph")
    if not graph or not graph["candidates"]:
        return ""
    cards = []
    for candidate in graph["candidates"]:
        if candidate["confidence"] == "low":
            continue
        pts = candidate["example"]["points"]
        left, top = map(min, zip(*pts))
        right, bottom = map(max, zip(*pts))
        scale = 36/max(.01, right-left, bottom-top)
        points = [(26+scale*(x-(left+right)/2), 26+scale*(y-(top+bottom)/2)) for x, y in pts]
        kind = candidate["kind"]
        if kind.endswith("path"):
            coords = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
            shape = f'<polyline points="{coords}" fill="none" stroke="#92cecd" stroke-width="3"/>'
            points = points[:1] if "color" in candidate else []
        else:
            shape = ""
        for x, y in points:
            color = candidate["color"]
            fill = candidate.get("core", color)
            if kind.startswith("rectangle"):
                shape += f'<rect x="{x-3:.1f}" y="{y-4:.1f}" width="6" height="8" fill="{fill}"/>'
            else:
                shape += (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" stroke-width="2.6" '
                          f'stroke="{color}" fill="{fill}"/>')
        label = kind.replace("-", " ").capitalize()
        cards.append(f'<div class="finding"><svg width="48" height="48" viewBox="0 0 52 52" '
                     f'aria-hidden="true">{shape}</svg><div>{label} · {candidate["support"]}/{graph["samples"]}'
                     f'<br><small>{candidate["confidence"].capitalize()} confidence · '
                     f'score {candidate["score"]:.2f}</small></div></div>')
    if not cards:
        return ""
    return ('<div class="analysis"><strong>REFERENCE GEOMETRY</strong>'
            '<div class="findings">' + "".join(cards) + '</div>'
            '<small>Support counts distinct images. Only high confidence candidates qualify for '
            'automatic reconstruction. Scores are heuristic. Saved sets may use different motifs.</small></div>')


def review_panel(folders, icons):
    """Source thumbnails and isolated motifs, kept separate from the decoded cursors."""
    from PIL import Image, ImageDraw
    def thumb(image, label):
        image.thumbnail((112, 112), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        image.save(buf, "PNG")
        data = base64.b64encode(buf.getvalue()).decode("ascii")
        return f'<img alt="{label}" title="{label}" src="data:image/png;base64,{data}">'
    originals = references(icons)
    if not originals:
        raise ValueError(f"No references in {icons}")
    samples = "".join(thumb(im, f"Reference {i+1}") for i, im in enumerate(originals))
    examples = []
    for i, folder in enumerate(folders, 1):
        path = folder / "material.json"
        m = load_material(path) if path.exists() else {}
        if not m.get("motifs"):
            continue
        seen = set()
        for layer in m["motifs"]:
            target = layer.get("clip", "body")
            role = layer.get("roles", ["Arrow" if target == "body" else "Wait"])[0]
            if target in seen:
                continue
            seen.add(target)
            mask = Image.new("L", (160, 160))
            draw = ImageDraw.Draw(mask)
            if target == "body":
                draw.rounded_rectangle((7, 7, 152, 152), 23, fill=255)
            else:
                draw.ellipse((6, 6, 153, 153), fill=255, width=35)
            field = Image.new("RGB", mask.size, m["palette"]["primary"])
            panel = decorate(field, mask, m, 128, role, (16, 16), target)
            panel.putalpha(mask)
            examples.append(thumb(panel, f"Set {i} / {target}"))
    motifs = '<div><strong>ISOLATED MOTIFS</strong><figure>' + "".join(examples) + '</figure></div>' if examples else ""
    return (f'<article><div><strong>ICON REFERENCES</strong><figure>{samples}</figure></div>'
            f'{motifs}{geometry_panel(icons)}</article>')


def gallery(folders: list[Path], output: Path, icons=None) -> None:
    if output.suffix.lower() != ".html":
        raise ValueError("Choose an .html gallery destination")
    panels = []
    for i, folder in enumerate(folders, 1):
        inf = (folder / "install.inf").read_text(encoding="ascii")
        title = re.search(r'^SCHEME_NAME\s*=\s*"([^"]+)"', inf, re.M)
        name = html.escape(title[1] if title else folder.name)
        tiles = "".join(strip(folder / file_name(role), role) for role in ROLES)
        panels.append(f'<section><h2><b>{i:02}</b>{name}</h2><div class="caption">{caption(folder)}</div>'
                      f'{detail_panel(folder)}<div class="grid">{tiles}</div></section>')
    page = (Path(__file__).parent.parent / "assets" / "preview.html").read_text(encoding="utf-8")
    page = page.replace("@frames@", str(FRAMES)).replace("@seconds@", str(FRAMES * JIFFIES / 60))
    page = page.replace("@review@", review_panel(folders, icons) if icons else "")
    replace_file(output, page.replace("@panels@", "".join(panels)).encode("utf-8"))
    print(output.resolve())
