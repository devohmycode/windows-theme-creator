# -*- coding: utf-8 -*-
"""Generic tools for .ico files (applications, files, hand-drawn folders).

    python ico_tool.py build <svg_dir> --name <Name> [--out <dir>] [--sizes folder|app|16,24,...]
        Sources: <anything>-<size>.svg or <size>.svg. Each requested size is rendered from the
        source of the same size, else from the smallest source above it (as Windows does).
    python ico_tool.py sheet <file.ico> [--out preview.png]
    python ico_tool.py compare <a.ico> <b.ico> ... --out comparison.png
    python ico_tool.py inspect <file.ico>
    python ico_tool.py verify <file.ico> [<file.ico>...]
        Decoding of every size by Windows (LoadImage) + contrast on light and dark backgrounds.
    python ico_tool.py review <a.ico> <b.ico>... --out review.png [--bg "#FFFFFF"]
        Many icons at once, their small sizes zoomed: to look at a batch before showing it.
    python ico_tool.py board <a.ico> <b.ico>... --out board.png [--bg "#FFFFFF,#191919"]
        Real sizes (16, 48, 96 px) on the user's backgrounds (wallpaper, File Explorer theme).
    python ico_tool.py lint <file.ico|file.svg|file.png>... [--json] [--sizes 48,16] [--bg "#FFFFFF,#191919"]
        Legibility verdict (pass, warn, fail) and its reasons, one line per file (legibility.py);
        exit code 1 when any file fails. SVGs are measured as one-color pictograms.
    python ico_tool.py overlay <original.svg|png|ico> <drawn.svg> --out overlay.png
        Both silhouettes at 256 px, bounding boxes aligned: the original's ink in orange, the
        drawing's in blue, the overlap grey, then both at 48 and 16 px; prints the IoU.
    python ico_tool.py png <a.ico> <b.ico>... [--out <dir>]
        The largest image of each .ico (256 px) as <dir>/<Name>.png (default: PNG/ next to the .ico).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ inside the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import (APP_SIZES, DARK_BG, FOLDER_SIZES, LIGHT_BG, RENDERER_ENV, RENDERERS, _LIN_TABLE, _font,  # noqa: E402
                    board_sheet, build, comparison_sheet, contrast_share, icon_sheet, inspect_ico, pixels,
                    read_ico, render, review_sheet, verify_with_windows)
from PIL import Image, ImageDraw  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def requested_sizes(value: str) -> tuple:
    if value == "folder":
        return FOLDER_SIZES
    if value == "app":
        return APP_SIZES
    return tuple(sorted(int(t) for t in value.split(",")))


def cmd_build(a) -> None:
    folder = Path(a.svg_dir)
    sources = {}
    for f in folder.glob("*.svg"):
        m = re.search(r"(?:^|-)(\d+)$", f.stem)
        if m:
            sources[int(m.group(1))] = f
    if not sources:
        sys.exit(f"No SVG named <size>.svg or <name>-<size>.svg in {folder}")
    sizes = requested_sizes(a.sizes)
    ico = Path(a.out or ".") / f"{a.name}.ico"
    build(sources, sizes, ico, folder / "preview.png")
    missing = [t for t in sizes if t not in sources]
    print(f"{ico}  ({ico.stat().st_size // 1024} KB) ; sources: {sorted(sources)}"
          + (f" ; rendered from the next source above: {missing}" if missing else ""))
    print(f"Preview: {folder / 'preview.png'}")


def cmd_sheet(a) -> None:
    out = Path(a.out or Path(a.ico).with_suffix(".png"))
    icon_sheet(read_ico(Path(a.ico)), out)
    print(out)


def cmd_compare(a) -> None:
    comparison_sheet({Path(f).stem: read_ico(Path(f)) for f in a.icos}, Path(a.out))
    print(a.out)


def cmd_inspect(a) -> None:
    for w, h, bits, fmt, size in inspect_ico(Path(a.ico)):
        print(f"{w:>3}x{h:<3}  {bits:>2} bits  {fmt}  {size:>7} bytes")


def cmd_verify(a) -> None:
    many = len(a.icos) > 1
    failed = []
    results = []
    for path in a.icos:
        ico = Path(path)
        diffs = verify_with_windows(ico)
        ok = all(diff <= 2 for _, diff in diffs)
        images = read_ico(ico)
        shares = {t: (contrast_share(im, LIGHT_BG), contrast_share(im, DARK_BG)) for t, im in images.items()}
        results.append({
            "file": str(ico),
            "name": ico.stem,
            "ok": ok,
            "diffs": {str(t): diff for t, diff in diffs},
            "contrast": {str(t): {"light": round(l, 4), "dark": round(d, 4)} for t, (l, d) in shares.items()},
        })
        if not a.json:
            if many:   # one line per icon: decoding, then contrast at 48 px
                light, dark = shares.get(48, next(iter(shares.values())))
                print(f"{ico.stem:24} {'exact' if ok else 'DIFFERS'}   48 px: light {light:.0%}, dark {dark:.0%}")
            else:
                print("Decoding by Windows (LoadImage), maximum difference out of 255:")
                for t, diff in diffs:
                    print(f"  {t:>3} px: {diff}" + ("" if diff <= 2 else "  <- differs"))
                print("Contrast >= 3:1 (Microsoft rule: at least half of the icon, on light and dark backgrounds):")
                for t, (light, dark) in shares.items():
                    warning = "" if min(light, dark) >= 0.5 else "  <- less than half"
                    print(f"  {t:>3} px: light {light:.1%}, dark {dark:.1%}{warning}")
        if not ok:
            failed.append(ico.stem)
    if a.json:
        print(json.dumps(results, indent=2))
    elif failed:
        print(f"WARNING: Windows does not read every size exactly: {', '.join(failed)}")
    else:
        print("Windows reads every size exactly" + (f" ({len(a.icos)} icons)." if many else "."))
    if failed:
        sys.exit(1)


def env_backgrounds(fallback):
    """The backgrounds environment.py measured (wallpaper, Explorer theme), else the fallback."""
    try:
        import environment
        return environment.backgrounds() or fallback
    except Exception:
        return fallback


def cmd_review(a) -> None:
    review_sheet({Path(f).stem: read_ico(Path(f)) for f in a.icos}, Path(a.out),
                 a.bg or env_backgrounds(["#FFFFFF"])[0])
    print(a.out)


def cmd_board(a) -> None:
    board_sheet({Path(f).stem: read_ico(Path(f)) for f in a.icos}, Path(a.out),
                tuple((a.bg or ",".join(env_backgrounds(["#FFFFFF", "#191919"]))).split(",")))
    print(a.out)


def cmd_png(a) -> None:
    for path in a.icos:
        ico = Path(path)
        images = read_ico(ico)
        folder = Path(a.out) if a.out else ico.parent / "PNG"
        folder.mkdir(parents=True, exist_ok=True)
        images[max(images)].save(folder / f"{ico.stem}.png", optimize=True)
    print(f"{len(a.icos)} PNG written" + (f" to {a.out}" if a.out else " (PNG/ next to each .ico)"))


def cmd_lint(a) -> None:
    from legibility import check_files
    sizes = requested_sizes(a.sizes) if a.sizes else None
    backgrounds = [tuple(int(c.strip().lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) for c in a.bg.split(",")] \
        if a.bg else ()
    reports = check_files(a.files, sizes, backgrounds)
    if a.json:
        print(json.dumps([dict(r.as_dict(), file=str(f)) for f, r in zip(a.files, reports)],
                         indent=1, default=str))
    else:
        for r in reports:
            print(r)
        counts = {v: sum(r.verdict == v for r in reports) for v in ("pass", "warn", "fail")}
        if len(reports) > 1:
            print(f"{counts['pass']} pass, {counts['warn']} warn, {counts['fail']} fail")
    if any(r.verdict == "fail" for r in reports):
        sys.exit(1)


LIGHT_CUT = 0.80      # luminance above which a shape of a colored logo reads as a cut (mono_logo.py)
OVERLAY = 256
ORIGINAL_ONLY, DRAWN_ONLY, BOTH = (232, 116, 59), (45, 127, 249), (90, 90, 90)


def _picture(path: Path) -> Image.Image:
    """Largest image of an .ico or a picture, square on a transparent canvas."""
    if path.suffix.lower() == ".ico":
        frames = read_ico(path)
        return frames[max(frames)]
    im = Image.open(path).convert("RGBA")
    side = max(im.size)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    return canvas


def _ink(im: Image.Image) -> Image.Image:
    """Ink of a colored logo as mono_logo.py reads it: opaque and not light (a white letter is a cut)."""
    out = Image.new("L", im.size)
    out.putdata([255 if a >= 128 and 0.2126 * _LIN_TABLE[r] + 0.7152 * _LIN_TABLE[g] + 0.0722 * _LIN_TABLE[b] < LIGHT_CUT
                 else 0 for r, g, b, a in pixels(im.convert("RGBA"))])
    return out


def _filled(mask: Image.Image) -> Image.Image:
    """The mask with its enclosed holes filled: the outline only."""
    from legibility import components
    out = Image.new("L", mask.size, 255)
    px, w = out.load(), mask.width
    for pixels, border in components(mask.point(lambda v: 0 if v else 255), eight=False):
        if border:
            for p in pixels:
                px[p % w, p // w] = 0
    return out


def _aligned(mask: Image.Image, box: tuple) -> Image.Image:
    """mask's drawn part stretched onto box (x0, y0, x1, y1) of a blank OVERLAY canvas."""
    out = Image.new("L", (OVERLAY, OVERLAY), 0)
    src = mask.getbbox()
    if src and box:
        part = mask.crop(src).resize((box[2] - box[0], box[3] - box[1]), Image.Resampling.LANCZOS)
        out.paste(part.point(lambda v: 255 if v >= 128 else 0), box[:2])
    return out


def _iou(a: Image.Image, b: Image.Image) -> float:
    pa, pb = a.tobytes(), b.tobytes()
    inter = sum(1 for x, y in zip(pa, pb) if x and y)
    union = sum(1 for x, y in zip(pa, pb) if x or y)
    return inter / union if union else 0.0


def cmd_overlay(a) -> None:
    original, drawn = Path(a.original), Path(a.drawn)
    jobs = [(("drawn", t), t, str(drawn)) for t in (OVERLAY, 48, 16)]
    if original.suffix.lower() == ".svg":
        jobs += [(("original", t), t, str(original)) for t in (OVERLAY, 48, 16)]
    shots = render(jobs)
    if original.suffix.lower() == ".svg":
        views = {t: shots[("original", t)] for t in (OVERLAY, 48, 16)}
    else:
        big = _picture(original)
        frames = read_ico(original) if original.suffix.lower() == ".ico" else {}
        views = {t: frames.get(t) or big.resize((t, t), Image.Resampling.LANCZOS) for t in (OVERLAY, 48, 16)}
    drawn_mask = shots[("drawn", OVERLAY)].getchannel("A").point(lambda v: 255 if v >= 128 else 0)
    box = drawn_mask.getbbox()
    if not box:
        sys.exit(f"{drawn} draws nothing")
    orig_ink = _ink(views[OVERLAY].resize((OVERLAY, OVERLAY), Image.Resampling.LANCZOS))
    if not orig_ink.getbbox():
        sys.exit(f"{original}: no ink found (only light or transparent pixels)")
    ob = orig_ink.getbbox()
    orig_aligned = _aligned(orig_ink, box)
    drawn_aligned = _aligned(drawn_mask, box)
    iou = _iou(orig_aligned, drawn_aligned)
    outline_iou = _iou(_filled(orig_aligned), _filled(drawn_aligned))
    aspect = ((ob[2] - ob[0]) / (ob[3] - ob[1])) / ((box[2] - box[0]) / (box[3] - box[1]))

    pad, font = 16, _font(13)
    width = OVERLAY + 3 * pad + 2 * (48 * 2 + pad) + 2 * (16 * 6 + pad)
    sheet = Image.new("RGB", (width, OVERLAY + 2 * pad + 40), (255, 255, 255))
    over = Image.new("RGB", (OVERLAY, OVERLAY), (255, 255, 255))
    po, pd, pv = orig_aligned.tobytes(), drawn_aligned.tobytes(), []
    for x, y in zip(po, pd):
        pv.append(BOTH if x and y else ORIGINAL_ONLY if x else DRAWN_ONLY if y else (255, 255, 255))
    over.putdata(pv)
    sheet.paste(over, (pad, pad))
    d = ImageDraw.Draw(sheet)
    d.rectangle([pad - 1, pad - 1, pad + OVERLAY, pad + OVERLAY], outline=(210, 210, 210))
    x = OVERLAY + 2 * pad
    for label, im in (("original", views), ("drawn", {t: shots[("drawn", t)] for t in (48, 16)})):
        for t, z in ((48, 2), (16, 6)):
            big = im[t].resize((t * z, t * z), Image.Resampling.NEAREST)
            sheet.paste(im[t], (x, pad), im[t])
            sheet.paste(big, (x, pad + t + 8), big)
            d.text((x, pad + t + 8 + t * z + 4), f"{label} {t}", fill=(110, 110, 110), font=font)
            x += t * z + pad
    d.text((pad, OVERLAY + pad + 8), f"IoU {iou:.3f} (ink), {outline_iou:.3f} (outline)   "
           "orange: original only, blue: drawing only, grey: both", fill=(60, 60, 60), font=font)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print(f"IoU {iou:.3f} (ink: cuts count), outline IoU {outline_iou:.3f} (holes filled), "
          f"aspect ratio original/drawing {aspect:.2f}")
    print(out)


def main() -> None:
    ap = argparse.ArgumentParser(description="Tools for .ico files")
    ap.add_argument("--renderer", choices=RENDERERS,
                    help="SVG renderer: auto or browser (Edge/Chrome, the default), or resvg (resvg-py, on request)")
    sp = ap.add_subparsers(dest="command", required=True)
    p = sp.add_parser("build", help="SVG per size -> .ico + preview")
    p.add_argument("svg_dir")
    p.add_argument("--name", required=True)
    p.add_argument("--out", help="folder of the .ico (default: current folder)")
    p.add_argument("--sizes", default="folder", help="folder, app, or a list 16,24,32,...")
    p.set_defaults(f=cmd_build)
    p = sp.add_parser("sheet", help="control sheet of an .ico")
    p.add_argument("ico")
    p.add_argument("--out")
    p.set_defaults(f=cmd_sheet)
    p = sp.add_parser("compare", help="several .ico side by side")
    p.add_argument("icos", nargs="+")
    p.add_argument("--out", required=True)
    p.set_defaults(f=cmd_compare)
    p = sp.add_parser("inspect", help="sizes and formats inside")
    p.add_argument("ico")
    p.set_defaults(f=cmd_inspect)
    p = sp.add_parser("verify", help="decoding by Windows + contrast (one line per icon when several)")
    p.add_argument("icos", nargs="+")
    p.add_argument("--json", action="store_true", help="machine-readable JSON output")
    p.set_defaults(f=cmd_verify)
    p = sp.add_parser("review", help="many icons, small sizes zoomed")
    p.add_argument("icos", nargs="+")
    p.add_argument("--out", required=True)
    p.add_argument("--bg", help="background color (default: the wallpaper environment.py measured)")
    p.set_defaults(f=cmd_review)
    p = sp.add_parser("board", help="many icons at their real sizes on the user's backgrounds")
    p.add_argument("icos", nargs="+")
    p.add_argument("--out", required=True)
    p.add_argument("--bg", help="background colors, comma-separated (default: those environment.py measured)")
    p.set_defaults(f=cmd_board)
    p = sp.add_parser("lint", help="legibility verdict per file (exit code 1 when any fails)")
    p.add_argument("files", nargs="+")
    p.add_argument("--json", action="store_true", help="the reports with their metrics, as JSON")
    p.add_argument("--sizes", help="sizes to judge (default: 48,16 for SVGs; 48,32,24,20,16 for .ico)")
    p.add_argument("--bg", help="also check the 3:1 contrast rule at 48 px on these backgrounds "
                               "(.ico and pictures), comma-separated, e.g. \"#FFFFFF,#191919\"")
    p.set_defaults(f=cmd_lint)
    p = sp.add_parser("overlay", help="a redrawn logo over its original: IoU and comparison image")
    p.add_argument("original")
    p.add_argument("drawn")
    p.add_argument("--out", required=True)
    p.set_defaults(f=cmd_overlay)
    p = sp.add_parser("png", help="largest image of each .ico as a PNG, for a gallery")
    p.add_argument("icos", nargs="+")
    p.add_argument("--out", help="folder of the PNG (default: PNG/ next to each .ico)")
    p.set_defaults(f=cmd_png)
    a = ap.parse_args()
    if a.renderer:
        os.environ[RENDERER_ENV] = a.renderer
    a.f(a)


if __name__ == "__main__":
    main()
