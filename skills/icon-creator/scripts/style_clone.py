# -*- coding: utf-8 -*-
"""A style reproduced from one model icon, in one command (references/themes.md, "Cloning a
style"): theme_from_source.py clone <lnk|exe|ico|png|folder> --name <style>.

The steps, without anyone in the loop:
  1. extract every size the model holds (extract_icon.ps1 -AllSizes for a program or a shortcut;
     every image of an .ico; one picture alone) into themes/<name>/reference/<size>.png;
  2. segment each size: tile, emblem, decor (clone_measure.segment), masks in reference/masks/;
  3. measure each size: margins and corner of the tile, fill stops, rim, emblem box and paint;
     at the largest size also the halos, the shadows and the decor (fitted to layers);
  4. trace the model's emblem (vtracer) into themes/<name>/emblem/;
  5. write theme.json (a plate, layers, and the measurements of every size under "sizes");
  6. loop: render the model's own icon in the theme at every size, compare it with the model
     region by region, correct the parameters at fault, until every threshold is met (or the
     rounds run out, saying what stays outside);
  7. write the proof, themes/<name>/clone.png (model and reconstruction side by side on the
     user's backgrounds, a map of the differences, the indicators, six icons of the series),
     before any icon of the series is built.
"""
from __future__ import annotations

import json
import math
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import clone_measure as cm  # noqa: E402
import theme_plate  # noqa: E402
import paths  # noqa: E402
import themes  # noqa: E402
from engine import read_ico, render  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

HERE = Path(__file__).resolve().parent
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 256)
CHECKED = (256, 48, 32, 16)            # the sizes whose indicators decide
PROGRAMS = {".lnk", ".exe", ".dll", ".cpl", ".ocx", ".url"}
PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
GAIN = 0.6                             # share of a color error corrected per round, after the first
EMBLEM_IOU = {256: 0.95, 96: 0.93, 64: 0.92, 48: 0.90, 40: 0.88, 32: 0.85, 24: 0.80, 20: 0.75, 16: 0.70}
THRESHOLDS = {"tile_de_mean": 2.0, "tile_de_max": 6.0, "edge_de": 3.0, "outline_px": 1.0, "emblem_de": 4.0,
              "decor_iou": 0.85}
EMBLEM_DE = {16: 6.0, 20: 5.0, 24: 5.0}  # a few pixels' paint: anti-aliasing moves their median
SERIES = (("tile", "gear"), ("file", "text"), ("drive", "archive"), ("tile", "lock"), ("tile", "cloud"), ("folder", "music"))


# ── 1. The model ────────────────────────────────────────────────────────────

def kind_of(src: str) -> str:
    p = Path(src)
    if p.is_dir():
        return "folder"
    if p.suffix.lower() in PROGRAMS or "," in p.name or "!" in src or src.lower().startswith("shell:"):
        return "program"
    return "image"


def extract(src: str, out: Path) -> dict:
    """{size: RGBA image} of every size the model holds, saved as out/<size>.png."""
    out.mkdir(parents=True, exist_ok=True)
    p = Path(src)
    kind = kind_of(src)
    frames = {}
    if kind == "program":
        shell = shutil.which("pwsh") or shutil.which("powershell")
        if not shell:
            sys.exit("PowerShell is needed to extract the icon of a program or a shortcut")
        r = subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "extract_icon.ps1"),
                            "-Target", src, "-AllSizes", "-OutDir", str(out)], capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f"extract_icon.ps1 failed: {(r.stderr or r.stdout).strip()}")
        print(r.stdout.strip())
        for f in out.glob("*.png"):
            if f.stem.isdigit():
                frames[int(f.stem)] = Image.open(f).convert("RGBA")
    elif kind == "folder":
        for f in p.glob("*.png"):
            if f.stem.isdigit():
                frames[int(f.stem)] = Image.open(f).convert("RGBA")
    elif p.suffix.lower() == ".ico":
        frames = {k: v.convert("RGBA") for k, v in read_ico(p).items() if k >= 16}
    elif p.suffix.lower() in PICTURES:
        from theme_from_source import squared
        im = squared(Image.open(p), 256)
        frames = {256: im}
    else:
        sys.exit(f"{src}: expected a program, a shortcut, an .ico, a picture or a folder of <size>.png")
    if not frames:
        sys.exit(f"{src}: no image could be extracted")
    for n, im in frames.items():
        if im.width != n or im.height != n:
            frames[n] = im.resize((n, n), Image.LANCZOS)
        frames[n].save(out / f"{n}.png")
    return dict(sorted(frames.items()))


# ── 2–3. Segment and measure ───────────────────────────────────────────────

def measure(model: dict, folder: Path) -> dict:
    """Segmentation and measurements of every size: {"segs", "sizes": {n: parts}, "big": {...}}."""
    largest = max(model)
    big_seg = cm.segment(model[largest])
    prior = big_seg["coef"]
    segs = {largest: big_seg}
    for n, im in model.items():
        if n != largest:
            segs[n] = cm.segment(im, prior=prior)
    masks = folder / "reference" / "masks"
    masks.mkdir(parents=True, exist_ok=True)
    sheets = []
    for n, seg in segs.items():
        for key in ("tile", "emblem", "decor"):
            cm.mask_image(seg[key], n).save(masks / f"{n}-{key}.png")
        sh = cm.control_sheet(model[n], seg)
        sheets.append(sh.resize((sh.width * max(1, 128 // n), sh.height * max(1, 128 // n)), Image.NEAREST))
    sheet = Image.new("RGB", (max(s.width for s in sheets), sum(s.height for s in sheets)), (40, 40, 40))
    y = 0
    for s in sheets:
        sheet.paste(s, (0, y))
        y += s.height
    sheet.save(folder / "segment.png")

    sizes = {}
    for n, seg in segs.items():
        outline = cm.fit_outline(model[n], seg)
        fill = cm.fit_fill(seg, outline["margin"])
        sizes[n] = {"outline": outline, "fill": fill, "rim": cm.fit_rim(seg, outline["margin"], fill),
                    "emblem": cm.emblem_box(seg, outline["margin"]), "paint": cm.emblem_paint(seg) if cm.count(seg["emblem"]) else None,
                    "decor_share": cm.count(seg["decor"]) / max(1, cm.count(seg["solid"]))}
    m = sizes[largest]
    big = {"halos": cm.fit_halos(big_seg, m["outline"]["margin"], m["fill"]),
           "shadow": cm.fit_shadow(model[largest], big_seg),
           "emblem_shadow": cm.emblem_shadow(big_seg, m["outline"]["margin"], m["fill"]),
           "decor": cm.fit_decor(big_seg, m["outline"]["margin"])}
    return {"segs": segs, "sizes": sizes, "big": big, "largest": largest}


def plate_of(part: dict) -> dict:
    o = part["outline"]
    p = {"margin": o["margin"], "corner": o["corner"], "fill": part["fill"], "rim": part["rim"]}
    if o["corner"] == "superellipse":
        p["exponent"] = o["exponent"]
    else:
        p["ratio"] = o["ratio"]
    return p


def paint_of(paint: dict | None) -> dict:
    if not paint:
        return {"gradient": None, "color": "#FFFFFF"}
    if "gradient" in paint:
        return {"gradient": paint["gradient"], "color": paint["gradient"]["stops"][-1][1]}
    return {"gradient": None, "color": paint["color"]}


def build_spec(name: str, src: str, kind: str, m: dict, a, decor_image: bool = False) -> dict:
    """theme.json from the measurements. decor_image: a decor no primitive fits well enough is
    drawn as the model's own decor cut out (an "image" layer) instead of its best primitive."""
    largest = m["largest"]
    top = m["sizes"][largest]
    fill = top["fill"]
    base = cm.lab_hex(cm.fill_lab_at(fill, 0.5))
    emb = top["emblem"] or {"area": 0.3, "box": 0.6, "center": [0, 0]}
    paint = paint_of(top["paint"])
    light = paint["gradient"]["stops"][0][1] if paint["gradient"] else paint["color"]
    L = cm.hex_lab(base)[0]
    plate = plate_of(top)
    plate["flap"] = cm.lab_hex((min(0.95, L + 0.28), 0, 0)) if L < 0.6 else cm.lab_hex((max(0.2, L - 0.3), 0, 0))
    plate["led"] = light
    layers = [dict(h) for h in m["big"]["halos"]]
    small_decor = [n for n, part in m["sizes"].items() if part["decor_share"] > 0.01]
    decor_from = min(small_decor) if small_decor else largest
    for d in m["big"]["decor"]:
        if decor_image and d["iou"] < THRESHOLDS["decor_iou"]:
            continue
        layer = dict(d["layer"])
        layer["from"] = decor_from
        if layer["type"] == "ribbon":
            layer["edge"] = None
        layers.append(layer)
    if decor_image and any(d["iou"] < THRESHOLDS["decor_iou"] for d in m["big"]["decor"]):
        layers.append({"type": "image", "picture": "decor", "over": True})
    spec = {
        "name": name, "version": 1,
        "description": a.description or f"cloned from {Path(src).name}: one look for the series, as the model",
        "source": {"kind": kind, "origin": src, "license": a.license or "unknown"},
        "color": {"fixed": base}, "base": base,
        "plate": plate,
        "emblem": {"paint": "mono", "area": emb["area"], "box": round(min(0.95, emb["box"] * 1.15), 3),
                   "center": emb["center"], **paint, "shadow": m["big"]["emblem_shadow"]},
        "drop_shadow": m["big"]["shadow"],
        "layers": layers or None,
        "sizes": {},
    }
    for n, part in sorted(m["sizes"].items()):
        over = {"plate": plate_of(part)}
        if part["emblem"]:
            over["emblem"] = {"area": part["emblem"]["area"], "center": part["emblem"]["center"], **paint_of(part["paint"])}
        spec["sizes"][str(n)] = over
    return spec


# ── 6. Render, compare, correct ─────────────────────────────────────────────

def register(spec: dict, folder: Path):
    import folder_icons as fi
    themes.validate(dict(spec), set(k for k in fi.STYLES if k != spec["name"]))
    live = {**spec, "_dir": folder}       # the work folder (.<name>.new) until the theme is done
    fi.STYLES[spec["name"]] = (spec.get("description", ""), themes.style_for(live, vars(fi)))
    return fi


def render_model(spec: dict, folder: Path, sizes) -> dict:
    fi = register(spec, folder)
    emb = fi.Emblem(folder / "emblem")
    items = [(n, n, fi.icon_svg(n, spec["name"], spec["base"], emb, "tile")) for n in sizes]
    return render(items)


def edge_profile(seg: dict, solid=None) -> dict:
    """{side: [median OKLab of ring k]} of the solid tile's border (or of `solid`), k = 0..2."""
    n, lab = seg["n"], seg["lab"]
    if solid is not None:
        seg = {**seg, "solid": solid}
    x0, y0, x1, y1 = seg["box"]
    box = (x0, y0, x1 - x0, y1 - y0)
    out = {s: [[] for _ in range(3)] for s in ("top", "bottom", "left", "right")}
    away = cm.dilate(cm.union(seg["emblem"], seg["decor"]), n, 1)
    for k, ring in enumerate(cm.rings(seg, 3)):
        for p in range(n * n):
            if ring[p] and not away[p]:
                s = cm.side_of(p % n, p // n, box)
                if s:
                    out[s][k].append(lab[p])
    return {s: [cm.median_lab(v) if len(v) >= 3 else None for v in ks] for s, ks in out.items()}


def compare(ref_im, ref_seg, rec_im, prior) -> dict:
    """Indicators of one size (ΔE = 100 x OKLab distance): tile ΔE mean and max on the plain
    background, edge profile over 3 px, outline profile (margins and corners) in px, emblem IoU
    and ΔE, decor IoU; with the details the corrections need."""
    n = ref_seg["n"]
    rs, cs = ref_seg, cm.segment(rec_im, prior=prior)
    region = bytearray(1 if a and b else 0 for a, b in zip(cm.background_region(rs), cm.background_region(cs)))
    mr, mc = cm.membership(rs), cm.membership(cs)
    if n < 48:
        # a small image has little plain background: every pixel neither part of an emblem
        # (anti-aliased edges included) nor of the border ring
        inner = cm.erode(bytearray(a and b for a, b in zip(rs["solid"], cs["solid"])), n, 1)
        # (the holes inside a hollow emblem are left out: small images often darken them)
        away = cm.union(cm.dilate(cm.union(rs["decor"], cs["decor"], rs["emblem"], cs["emblem"]), n, 1),
                        cm.hull_mask([p for p in range(n * n) if rs["emblem"][p]], n))
        region = bytearray(1 if inner[p] and not away[p] and mr[p] < 0.1 and mc[p] < 0.1 else 0 for p in range(n * n))
    des = [100 * cm.dist(rs["lab"][p], cs["lab"][p]) for p in range(n * n) if region[p]]
    out = {"n": n}
    if len(des) >= 4:       # a 16 px emblem may leave no plain background at all: the edge judges it
        out.update({"tile_de_mean": round(statistics.mean(des), 2), "tile_de_max": round(max(des), 2)})
    common = bytearray(a and b for a, b in zip(rs["solid"], cs["solid"]))
    er, ec = edge_profile(rs, common), edge_profile(cs, common)
    edge = [100 * cm.dist(a, b) for s in er for a, b in zip(er[s], ec[s]) if a and b]
    out["edge_de"] = round(max(edge), 2) if edge else 0.0
    pr = cm.edges(rs["alpha"], cm.dilate(rs["tile"], n, 1), n)
    pc = cm.edges(cs["alpha"], cm.dilate(cs["tile"], n, 1), n)
    diffs = {k: [(i, b - a) for i, (a, b) in enumerate(zip(pr[k], pc[k])) if a is not None and b is not None] for k in pr}

    def steep(prof, i):
        # a row whose edge runs nearly along it (the top of a corner) says little about the
        # outline across it: the columns measure that part
        a, b = prof[i - 1] if i else None, prof[i + 1] if i + 1 < len(prof) else None
        return a is None or b is None or abs(b - a) > 2
    flat = [abs(d) for k, v in diffs.items() for i, d in v if not steep(pr[k], i) and not steep(pc[k], i)]
    out["outline_px"] = round(max(flat, default=0.0), 2)
    if n >= 96:
        out["emblem_iou"] = round(cm.iou(rs["emblem"], cs["emblem"]), 3)
    else:
        out["emblem_iou"] = round(cm.soft_iou(mr, mc), 3)
    both = bytearray(1 if mr[p] >= 0.8 and mc[p] >= 0.8 and rs["emblem"][p] and cs["emblem"][p] else 0 for p in range(n * n))
    out["emblem_de"] = paint_delta(rs, cs, mr, mc, bins=1 if n <= 24 else 5)
    if n >= 48 and cm.count(rs["decor"]) > 0.004 * cm.count(rs["tile"]):
        out["decor_iou"] = round(cm.iou(rs["decor"], cs["decor"]), 3)
    out["_rec"] = cs
    out["_both"] = both
    out["_diffs"] = diffs
    out["_region"] = region
    return out


def paint_delta(rs, cs, mr, mc, bins: int = 5) -> float:
    """The emblem's paint compared apart from its shape: the median color of each one's plain
    pixels, in bins along the direction the model's emblem changes most, the largest ΔE."""
    n = rs["n"]
    pr = [p for p in range(n * n) if rs["emblem"][p] and mr[p] >= 0.8]
    pc = [p for p in range(n * n) if cs["emblem"][p] and mc[p] >= 0.8]
    if not pr or not pc:
        return 0.0
    paint = cm.emblem_paint(rs)
    angle = paint["gradient"]["angle"] if "gradient" in paint else 90
    a = math.radians(angle)
    ux, uy = math.cos(a), math.sin(a)
    b = cm.bbox(rs["emblem"], n)
    ecx, ecy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    half = abs((b[2] - b[0]) / 2 * ux) + abs((b[3] - b[1]) / 2 * uy) or 1

    def binned(seg, pts):
        out = {}
        for p in pts:
            t = min(0.999, max(0.0, 0.5 + ((p % n + 0.5 - ecx) * ux + (p // n + 0.5 - ecy) * uy) / (2 * half)))
            out.setdefault(int(t * bins), []).append(seg["lab"][p])
        return {k: cm.median_lab(v) for k, v in out.items() if len(v) >= 2}
    br, bc = binned(rs, pr), binned(cs, pc)
    common = [k for k in br if k in bc]
    if not common:
        return round(100 * cm.dist(cm.median_lab(rs["lab"][p] for p in pr), cm.median_lab(cs["lab"][p] for p in pc)), 2)
    return round(max(100 * cm.dist(br[k], bc[k]) for k in common), 2)


def ratios(n: int, m: dict) -> dict:
    """{indicator: value / threshold} of one size, 1 or more failing (an IoU: its shortfall)."""
    out = {}
    for key, value in m.items():
        if key.startswith("_") or key == "n":
            continue
        if key == "emblem_iou":
            out[key] = (1 - value) / (1 - EMBLEM_IOU.get(n, 0.85))
        elif key == "decor_iou":
            out[key] = (1 - value) / (1 - THRESHOLDS[key])
        elif key == "emblem_de":
            out[key] = value / EMBLEM_DE.get(n, THRESHOLDS[key])
        else:
            out[key] = value / THRESHOLDS[key]
    return out


def badness(n: int, m: dict) -> tuple:
    """(indicators failing, worst ratio) of one size: lower is better."""
    r = ratios(n, m)
    return (sum(1 for v in r.values() if v > 1), round(max(r.values(), default=0.0), 3))


def verdict(metrics: dict) -> dict:
    """{"passed", "worst": (size, indicator, value, threshold), "score", "failing": [...]}: decided
    on the worst indicator of the checked sizes, every indicator normalized by its threshold."""
    worst, ratios, failing = None, [], []
    for n, m in metrics.items():
        for key, value in m.items():
            if key.startswith("_") or key == "n":
                continue
            if key == "emblem_iou":
                th = EMBLEM_IOU.get(n, 0.85)
                bad = (1 - value) / (1 - th)
            elif key == "emblem_de":
                th = EMBLEM_DE.get(n, THRESHOLDS[key])
                bad = value / th
            elif key == "decor_iou":
                th = THRESHOLDS[key]
                bad = (1 - value) / (1 - th)
            else:
                th = THRESHOLDS[key]
                bad = value / th
            if n in CHECKED:
                ratios.append(bad)
                if bad > 1:
                    failing.append((n, key, value, th))
                if worst is None or bad > worst[0]:
                    worst = (bad, n, key, value, th)
    score = round(100 * statistics.mean(min(1.0, 1 / b) if b > 0 else 1.0 for b in ratios)) if ratios else 0
    return {"passed": not failing, "score": score, "failing": failing,
            "worst": {"size": worst[1], "indicator": worst[2], "value": worst[3], "threshold": worst[4]} if worst else None}


def correct(spec: dict, model: dict, segs: dict, metrics: dict, exact=(), gain: float = 0.6) -> None:
    """One round of corrections, size by size, on what the comparison found. exact: sizes whose
    emblem is the model's own drawing at that size, kept where it is."""
    for n, m in metrics.items():
        over = spec["sizes"].get(str(n))
        if not over:
            continue
        rs, cs = segs[n], m["_rec"]
        p = over["plate"]
        side = rs["side"]
        # margins: the outline's middle rows and columns
        d = m["_diffs"]
        x0, y0, x1, y1 = rs["box"]

        def mid(key, lo, hi):
            v = [dd for i, dd in d[key] if lo + (hi - lo) // 3 <= i < hi - (hi - lo) // 3]
            return statistics.median(v) if v else 0.0
        ml, mt, mr, mb = (v * n for v in p["margin"])
        ml -= mid("left", y0, y1)
        mr += mid("right", y0, y1)
        mt -= mid("top", x0, x1)
        mb += mid("bottom", x0, x1)
        p["margin"] = [round(max(0.0, v) / n, 5) for v in (ml, mt, mr, mb)]
        # corners: how far the rendered edge is inside the model's near the corners
        zone = int(0.35 * side)
        inset = []
        for key, lo, hi, sign in (("left", y0, y1, 1), ("right", y0, y1, -1), ("top", x0, x1, 1), ("bottom", x0, x1, -1)):
            inset += [sign * dd for i, dd in d[key] if i < lo + zone or i >= hi - zone]
        if inset and p.get("corner", "quadratic") == "quadratic":
            r = max(1.0, p["ratio"] * side)
            dr = -statistics.mean(inset) * zone / (0.43 * r)
            p["ratio"] = round(min(0.5, max(0.0, p["ratio"] + dr / side * 0.7)), 4)
        elif inset:
            p["exponent"] = round(min(20, max(2, p["exponent"] + statistics.mean(inset) * 0.5)), 2)
        # fill stops: the rows' color error, spread onto the stops around them
        region = m["_region"]
        if isinstance(p["fill"], dict):
            stops = p["fill"]["stops"]
            offs = [s[0] for s in stops]
            px0, py0, pw, ph = cm.plate_box(p["margin"], n)
            ax1, ay1, ax2, ay2 = theme_plate.axis(px0, py0, px0 + pw, py0 + ph, p["fill"].get("angle", 90))
            adx, ady = ax2 - ax1, ay2 - ay1
            al2 = adx * adx + ady * ady or 1.0
            acc = [[0.0, 0.0, 0.0, 0.0] for _ in stops]
            for q in range(n * n):
                if not region[q]:
                    continue
                t = min(1.0, max(0.0, ((q % n + 0.5 - ax1) * adx + (q // n + 0.5 - ay1) * ady) / al2))
                err = [rs["lab"][q][k] - cs["lab"][q][k] for k in range(3)]
                for k, o in enumerate(offs):
                    left = offs[k - 1] if k else o - 1
                    right = offs[k + 1] if k + 1 < len(offs) else o + 1
                    w = (t - left) / (o - left) if left < t <= o else (right - t) / (right - o) if o < t < right else (1.0 if t == o else 0.0)
                    if w > 0:
                        for c in range(3):
                            acc[k][c] += w * err[c]
                        acc[k][3] += w
            for k, s in enumerate(stops):
                if acc[k][3] > 0:
                    lab = cm.hex_lab(s[1])
                    s[1] = cm.lab_hex(tuple(lab[c] + 0.8 * acc[k][c] / acc[k][3] for c in range(3)))
        elif isinstance(p["fill"], str):
            errs = [[rs["lab"][q][k] - cs["lab"][q][k] for k in range(3)] for q in range(n * n) if region[q]]
            if errs:
                lab = cm.hex_lab(p["fill"])
                p["fill"] = cm.lab_hex(tuple(lab[c] + statistics.mean(e[c] for e in errs) for c in range(3)))
        # the rim: opacity scaled by the ratio of the deviations, side by side
        dref = cm.rim_deviation(rs, p["margin"], p["fill"])
        drec = cm.rim_deviation(cs, p["margin"], p["fill"])
        if p.get("rim"):
            # its width: how far in it reaches (ring 1 against ring 0), side by side
            strong = [sd for sd in dref if abs(dref[sd][0]) >= 0.012 and abs(drec[sd][0]) >= 0.004]
            if strong:
                rr = statistics.mean(max(0.0, dref[sd][1] / dref[sd][0]) for sd in strong)
                rc = statistics.mean(max(0.0, drec[sd][1] / drec[sd][0]) for sd in strong)
                px = p["rim"]["width"] * n / 256 + 0.5 * (rr - rc)
                p["rim"]["width"] = round(min(3.0, max(0.5, px)) * 256 / n, 3)
            keys = [("top", ("top",)), ("bottom", ("bottom",)), ("sides", ("left", "right"))]
            if "left" in p["rim"] or "right" in p["rim"]:
                keys += [("left", ("left",)), ("right", ("right",))]
            for key, sides in keys:
                a = statistics.mean(dref[s][0] for s in sides)
                b = statistics.mean(drec[s][0] for s in sides)
                cur = p["rim"].get(key, 0.0)
                if abs(b) > 0.004 and a * b > 0:
                    p["rim"][key] = round(min(1.0, max(0.0, cur * a / b)), 3)
                else:
                    p["rim"][key] = round(min(1.0, max(0.0, cur + (a - b) * 2 * (1 if p["rim"]["color"] == "#FFFFFF" else -1))), 3)
        else:
            rim = cm.fit_rim(rs, p["margin"], p["fill"])
            if rim:
                p["rim"] = rim
        # the emblem: its box and center
        e = over.get("emblem")
        br, bc = cm.bbox(rs["emblem"], n), cm.bbox(cs["emblem"], n)
        if e and br and bc and n not in exact:
            ar = (br[2] - br[0]) * (br[3] - br[1])
            ac = (bc[2] - bc[0]) * (bc[3] - bc[1])
            if ac > 0:
                e["area"] = round(min(1.0, max(0.005, e["area"] * ar / ac)), 4)
            e["center"] = [round(e["center"][0] + ((br[0] + br[2]) - (bc[0] + bc[2])) / 2 / side, 4),
                           round(e["center"][1] + ((br[1] + br[3]) - (bc[1] + bc[3])) / 2 / side, 4)]
        if e and br and bc:
            # its paint: the indicator's bins along the gradient's axis, the error onto the stops
            mr, mc = cm.membership(rs), cm.membership(cs)
            for target in paint_errors(rs, cs, mr, mc, e, bins=1 if n <= 24 else 5):
                key, k, err = target
                if key == "stop":
                    lab = cm.hex_lab(e["gradient"]["stops"][k][1])
                    e["gradient"]["stops"][k][1] = cm.lab_hex(tuple(lab[c] + gain * err[c] for c in range(3)))
                else:
                    lab = cm.hex_lab(e["color"])
                    e["color"] = cm.lab_hex(tuple(lab[c] + gain * err[c] for c in range(3)))


def paint_errors(rs, cs, mr, mc, e, bins: int = 5) -> list:
    """[("stop", k, OKLab error) or ("color", 0, error)]: the model's emblem paint minus the
    render's, in bins along the gradient's axis, each bin's error given to the nearest stop."""
    n = rs["n"]
    pr = [p for p in range(n * n) if rs["emblem"][p] and mr[p] >= 0.8]
    pc = [p for p in range(n * n) if cs["emblem"][p] and mc[p] >= 0.8]
    if not pr or not pc:
        return []
    if not e.get("gradient"):
        a, b = cm.median_lab(rs["lab"][p] for p in pr), cm.median_lab(cs["lab"][p] for p in pc)
        return [("color", 0, tuple(a[c] - b[c] for c in range(3)))]
    g = e["gradient"]
    ang = math.radians(g.get("angle", 90))
    ux, uy = math.cos(ang), math.sin(ang)

    def binned(seg, pts):
        b = cm.bbox(seg["emblem"], n)
        ecx, ecy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        half = abs((b[2] - b[0]) / 2 * ux) + abs((b[3] - b[1]) / 2 * uy) or 1
        out = {}
        for p in pts:
            t = min(0.999, max(0.0, 0.5 + ((p % n + 0.5 - ecx) * ux + (p // n + 0.5 - ecy) * uy) / (2 * half)))
            out.setdefault(int(t * bins), []).append(seg["lab"][p])
        return {k: cm.median_lab(v) for k, v in out.items() if len(v) >= 2}
    br, bc = binned(rs, pr), binned(cs, pc)
    offs = [st[0] for st in g["stops"]]
    if bins == 1 and 0 in br and 0 in bc:
        # a few pixels: one error for the whole paint
        err = tuple(br[0][c] - bc[0][c] for c in range(3))
        return [("stop", j, err) for j in range(len(offs))]
    acc = {}
    for k in br:
        if k in bc:
            t = (k + 0.5) / bins
            j = min(range(len(offs)), key=lambda i: abs(offs[i] - t))
            acc.setdefault(j, []).append(tuple(br[k][c] - bc[k][c] for c in range(3)))
    return [("stop", j, tuple(statistics.mean(v[c] for v in errs) for c in range(3))) for j, errs in acc.items()]


# ── 7. The proof ────────────────────────────────────────────────────────────

def _font(size=13):
    for f in ("segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def on(bg: str, im: Image.Image, k: int) -> Image.Image:
    c = tuple(int(bg[i:i + 2], 16) for i in (1, 3, 5)) + (255,)
    out = Image.new("RGBA", im.size, c)
    out.alpha_composite(im.convert("RGBA"))
    return out.resize((im.width * k, im.height * k), Image.NEAREST) if k > 1 else out


def heat(a: Image.Image, b: Image.Image, k: int) -> Image.Image:
    """ΔE per pixel: black 0, red 5, yellow 10 and more."""
    n = a.width
    la, lb = cm.labs(a), cm.labs(b)
    aa, ab = cm.alphas(a), cm.alphas(b)
    out = Image.new("RGB", (n, n))
    px = out.load()
    for p in range(n * n):
        if aa[p] < 8 and ab[p] < 8:
            continue
        d = 100 * cm.dist(la[p], lb[p]) + abs(aa[p] - ab[p]) / 25.5
        v = min(1.0, d / 10)
        px[p % n, p // n] = (min(255, int(510 * v)), max(0, int(510 * v) - 255), 0)
    return out.resize((n * k, n * k), Image.NEAREST) if k > 1 else out


def proof_sheet(spec, folder: Path, model: dict, rendered: dict, metrics: dict, verdict_: dict, root: Path) -> Path:
    import environment
    try:
        bgs = environment.backgrounds(root)
    except Exception:          # the proof must not fail on a missing probe
        bgs = ["#E2C4B0", "#191919"]
    desk, dark = bgs[0], bgs[-1]
    font, big = _font(13), _font(18)
    rows = [n for n in CHECKED if n in model and n in rendered]
    cell = 256
    W = 40 + 5 * (cell + 16) + 360
    H = 70 + len(rows) * (cell + 34) + 60 + (cell // 2 + 40) * 2 + 40
    sheet = Image.new("RGB", (W, H), (244, 244, 244))
    d = ImageDraw.Draw(sheet)
    status = "PASSED" if verdict_["passed"] else "OUTSIDE THRESHOLDS"
    d.text((20, 14), f"Clone {spec['name']} — {status} — score {verdict_['score']}/100", fill=(20, 20, 20), font=big)
    d.text((20, 40), "model | reconstruction (on the desktop) | model | reconstruction (dark Explorer) | ΔE map "
                     "(black 0, red 5, yellow ≥ 10)", fill=(90, 90, 90), font=font)
    y = 70
    for n in rows:
        k = max(1, min(4, cell // n))
        tiles = [on(desk, model[n], k), on(desk, rendered[n], k), on(dark, model[n], k), on(dark, rendered[n], k),
                 heat(model[n], rendered[n], k)]
        x = 20
        for t in tiles:
            sheet.paste(t.convert("RGB"), (x, y))
            x += cell + 16
        m = metrics[n]
        lines = [f"{n} px" + (f" (x{k})" if k > 1 else "")]
        for key in ("tile_de_mean", "tile_de_max", "edge_de", "outline_px", "emblem_iou", "emblem_de", "decor_iou"):
            if key not in m:
                continue
            th = (EMBLEM_IOU.get(n, 0.85) if key == "emblem_iou" else EMBLEM_DE.get(n, THRESHOLDS[key])
                  if key == "emblem_de" else THRESHOLDS[key])
            ok = m[key] >= th if key.endswith("iou") else m[key] <= th
            lines.append(f"{'pass' if ok else 'FAIL'}  {key} {m[key]} ({'≥' if key.endswith('iou') else '≤'} {th})")
        if "tile_de_mean" not in m:
            lines.append("n/a   tile: no plain background at this size")
        for j, line in enumerate(lines):
            d.text((x + 4, y + 4 + 17 * j), line, fill=(20, 110, 40) if line.startswith("pass") else
                   (180, 30, 30) if line.startswith("FAIL") else (20, 20, 20), font=font)
        y += cell + 34
    d.text((20, y), "Six icons of the series in this style", fill=(20, 20, 20), font=big)
    y += 30
    import folder_icons as fi
    register(spec, folder)
    items = []
    for shape, name in SERIES:
        try:
            emb = fi.find_emblem(root, name)
        except SystemExit:
            continue
        for n in (256, 48, 32, 16):
            items.append(((shape, name, n), n, fi.icon_svg(n, spec["name"], spec["base"], emb, shape, name.title())))
    out = render(items)
    for r, bg in enumerate((desk, dark)):
        x = 20
        for shape, name in SERIES:
            if (shape, name, 256) not in out:
                continue
            strip = Image.new("RGBA", (128 + 48 + 32 + 16 + 30, 128), bg)
            strip.alpha_composite(out[(shape, name, 256)].resize((128, 128), Image.LANCZOS), (0, 0))
            xx = 136
            for n in (48, 32, 16):
                strip.alpha_composite(out[(shape, name, n)], (xx, 128 - n))
                xx += n + 8
            sheet.paste(strip.convert("RGB"), (x, y))
            x += strip.width + 12
        y += 128 + 12
    target = folder / "clone.png"
    sheet.save(target)
    return target


# ── The command ─────────────────────────────────────────────────────────────

def clone(a) -> int:
    t0 = time.time()
    root = paths.set_root(paths.resolve_root(a.root))
    name = a.name
    import folder_icons as fi
    reserved = set(fi.STYLES)
    if not themes.NAME.match(name):
        sys.exit(f"--name {name}: lowercase letters, digits, - or _ (48 at most)")
    if name in reserved:
        sys.exit(f"--name {name}: a built-in style has that name; choose another")
    base_dir = (paths.user_dir() if a.global_ else root) / themes.THEMES_DIR
    dest = base_dir / name
    if dest.exists() and not a.force:
        sys.exit(f"{dest} already exists (--force replaces it)")
    work = base_dir / f".{name}.new"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    try:
        kind = kind_of(a.source)
        print(f"[1/7] extracting {a.source}")
        model = extract(a.source, work / "reference")
        print(f"      sizes: {', '.join(map(str, model))}")
        print("[2/7] segmenting, [3/7] measuring")
        m = measure(model, work)
        seg = m["segs"][m["largest"]]
        for d in m["big"]["decor"]:
            # what the orbit covers belongs to it, not to the emblem the clone traces
            if d["layer"]["type"] == "ribbon":
                x, y, w, h = cm.plate_box(m["sizes"][m["largest"]]["outline"]["margin"], seg["n"])
                band = cm.dilate(cm.polygon_mask(cm.ribbon_points(d["layer"], "front", seg["n"], min(w, h), (x, y)),
                                                 seg["n"]), seg["n"], 1)
                seg["emblem"] = cm.minus(seg["emblem"], band)
        print("[4/7] tracing the emblem")
        if not cm.count(seg["emblem"]):
            sys.exit("No emblem found on the model: nothing to trace (look at segment.png)")
        traced = cm.trace_emblem(model[m["largest"]], seg, work / "emblem", f"emblem of {Path(a.source).stem}")
        print(f"      {traced['paths']} path(s)")
        decor_fit = [{"type": d["layer"]["type"], "iou": d["iou"]} for d in m["big"]["decor"]]
        weak = [d for d in m["big"]["decor"] if d["iou"] < THRESHOLDS["decor_iou"]]
        spec = build_spec(name, a.source, kind, m, a, decor_image=bool(weak and a.decor_image))
        if weak and a.decor_image:
            # the decor cut from the model, laid over the emblem (this PC only: the NOTICE says so)
            pics = work / "decor"
            pics.mkdir()
            for n, im in model.items():
                cut = Image.new("RGBA", im.size)
                cut.paste(im, (0, 0), cm.mask_image(cm.dilate(m["segs"][n]["decor"], n, 1), n))
                cut.save(pics / f"{n}.png")
        (work / "theme.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[5/7] theme written; [6/7] comparing, up to {a.rounds} rounds")
        sizes = sorted(model)
        prior = seg["coef"]
        exact = set()
        bias = 0.0
        best_size = {}          # each size's own overrides are independent: the best of each is kept
        best_master = None      # (badness at the largest size, master.svg text)
        for r in range(1, a.rounds + 1):
            rendered = render_model(spec, work, sizes)
            metrics = {n: compare(model[n], m["segs"][n], rendered[n], prior) for n in sizes}
            v = verdict(metrics)
            w = v["worst"]
            print(f"      round {r}: score {v['score']}, worst {w['indicator']} {w['value']} at {w['size']} px "
                  f"(threshold {w['threshold']}){' — passed' if v['passed'] else ''}")
            for n in sizes:
                b = badness(n, metrics[n])
                if n not in best_size or b < best_size[n][0]:
                    best_size[n] = (b, json.loads(json.dumps(spec["sizes"][str(n)])))
            master = (work / "emblem" / "master.svg").read_text(encoding="utf-8")
            if best_master is None or badness(m["largest"], metrics[m["largest"]]) < best_master[0]:
                best_master = (badness(m["largest"], metrics[m["largest"]]), master)
            if v["passed"]:
                break
            if r == 1:
                # a size whose emblem the master cannot match was drawn apart by the publisher:
                # its own drawing becomes an override of the emblem at that size
                apart = [n for n, mm in metrics.items() if n != m["largest"] and cm.count(m["segs"][n]["emblem"])
                         and mm["emblem_iou"] < EMBLEM_IOU.get(n, 0.85)]
                for n in apart:
                    t = cm.trace_emblem(model[n], m["segs"][n], work / "emblem", f"emblem of {Path(a.source).stem}", override=True)
                    # placed exactly where the model has it: its box, as the theme reads it
                    x, y, w, h = cm.plate_box(spec["sizes"][str(n)]["plate"]["margin"], n)
                    side = min(w, h)
                    bx0, by0, bx1, by1 = t["box"]
                    spec["sizes"][str(n)]["emblem"].update({
                        "area": round((bx1 - bx0) * (by1 - by0) / side ** 2, 5),
                        "center": [round(((bx0 + bx1) / 2 - (x + w / 2)) / side, 5), round(((by0 + by1) / 2 - (y + h / 2)) / side, 5)]})
                    exact.add(n)
                    best_size.pop(n, None)      # its earlier best was with the master's drawing
                if apart:
                    print(f"      drawn apart by the model, traced on their own: {', '.join(map(str, apart))} px")
                    continue
            top = metrics[m["largest"]]
            if top["emblem_iou"] < EMBLEM_IOU.get(m["largest"], 0.95):
                # the traced outline too thin or too thick: traced again at a shifted level
                ref_px = cm.count(m["segs"][m["largest"]]["emblem"])
                rec_px = cm.count(top["_rec"]["emblem"])
                bias += 0.06 if rec_px < ref_px else -0.06
                cm.trace_emblem(model[m["largest"]], seg, work / "emblem", f"emblem of {Path(a.source).stem}", bias=bias)
            # damped round after round: a color measured on a few anti-aliased pixels swings
            # the whole error at first, then damped: a color measured on a few anti-aliased
            # pixels swings from one round to the next
            correct(spec, model, m["segs"], metrics, exact, 1.0 if r <= 2 else GAIN * 0.8 ** (r - 3))
            # a size the last corrections made worse starts again from its best
            for n in sizes:
                if n in best_size and badness(n, metrics[n]) > best_size[n][0]:
                    spec["sizes"][str(n)] = json.loads(json.dumps(best_size[n][1]))
        if not v["passed"]:
            # the best of every size, put together, checked once more
            for n, (_, over) in best_size.items():
                spec["sizes"][str(n)] = over
            (work / "emblem" / "master.svg").write_text(best_master[1], encoding="utf-8")
            rendered = render_model(spec, work, sizes)
            metrics = {n: compare(model[n], m["segs"][n], rendered[n], prior) for n in sizes}
            v = verdict(metrics)
            print(f"      best of each size: score {v['score']}{' — passed' if v['passed'] else ''}")
        spec["fit"] = {"method": "clone", "score": v["score"], "passed": v["passed"], "worst": v["worst"],
                       "failing": [{"size": n, "indicator": k, "value": val, "threshold": th} for n, k, val, th in v["failing"]],
                       "sizes": {str(n): {k: val for k, val in mm.items() if not k.startswith("_") and k != "n"}
                                 for n, mm in metrics.items()},
                       "decor": decor_fit, "seconds": round(time.time() - t0, 1)}
        (work / "theme.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (work / "NOTICE.txt").write_text(
            f"Theme {name} was cloned by icon-creator (theme_from_source.py clone) from:\n  {a.source} ({kind})\n"
            f"License of the source: {a.license or 'unknown'}\n\nreference/ holds the model's own images and emblem/ its "
            "emblem traced from them" + (", decor/ its decor cut from them" if (work / "decor").is_dir() else "") +
            ": they belong to the model's publisher. Use the theme and its icons on this computer only unless that "
            "license allows more, and credit the source as it asks.\n", encoding="utf-8")
        print("[7/7] writing the proof")
        proof_sheet(spec, work, model, rendered, metrics, v, root)
        (work / "clone.json").write_text(json.dumps(spec["fit"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if dest.exists():
            shutil.rmtree(dest)
        work.rename(dest)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    fit = spec["fit"]
    print(f"Theme {name}: {dest}  ({fit['seconds']} s)")
    print(f"  {'PASSED' if fit['passed'] else 'OUTSIDE THRESHOLDS'}: score {fit['score']}; worst {fit['worst']['indicator']} "
          f"{fit['worst']['value']} at {fit['worst']['size']} px (threshold {fit['worst']['threshold']})")
    for f in fit["failing"]:
        print(f"  outside: {f['indicator']} {f['value']} at {f['size']} px (threshold {f['threshold']})")
    print(f"  proof: {dest / 'clone.png'}  — show it to the user before building the series")
    print(f"  emblem: {dest / 'emblem'}  (copy it into _source/emblems/<name> to use it in the series)")
    return 0 if fit["passed"] else 4


def segment_command(a) -> int:
    """theme_from_source.py segment: the masks and the control sheet of every size, nothing else."""
    out = Path(a.out).resolve()
    model = extract(a.source, out / "reference")
    m = measure(model, out)
    for n, part in m["sizes"].items():
        print(f"{n:4} px: emblem {cm.count(m['segs'][n]['emblem'])} px, decor {cm.count(m['segs'][n]['decor'])} px, "
              f"corner {part['outline']['corner']} {part['outline'].get('ratio', part['outline'].get('exponent'))}")
    print(f"Masks: {out / 'reference' / 'masks'}\nSheet: {out / 'segment.png'}")
    return 0
