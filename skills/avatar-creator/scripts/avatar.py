"""Create account picture sizes protected against a circular crop."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tempfile

from PIL import Image, ImageOps

import math
from PIL import ImageDraw


def positive_sizes(value):
    sizes = []
    for part in value.lower().split(","):
        n = int(part)
        if not 16 <= n <= 2048:
            raise ValueError("Choose sizes from 16 to 2048")
        sizes.append(n)
    if len(set(sizes)) != len(sizes) or len(sizes) > 12:
        raise ValueError("Choose up to 12 distinct sizes")
    return sizes


def rect(text):
    values = tuple(float(v) for v in text.split(","))
    if len(values) != 4 or not (0 <= values[0] < values[2] <= 1 and 0 <= values[1] < values[3] <= 1):
        raise ValueError("Use left,top,right,bottom as fractions between 0 and 1")
    return values


def palette(file, mode):
    if not file:
        return {"canvas": "#161821", "accent": "#99CFFF"}
    data = json.loads(file.read_text(encoding="utf-8-sig"))
    scheme = data["variants"][mode or data["preferred"]]
    result = {k: scheme[k] for k in ("canvas", "accent")}
    if any(not re.fullmatch("#[0-9a-fA-F]{6}", color) for color in result.values()):
        raise ValueError("Invalid profile color")
    return result


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export(out, prepare):
    if out.exists():
        raise ValueError("Use a new output directory")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)/"bundle"
        folder.mkdir()
        data = prepare(folder)
        data["sha256"] = {p.name: digest(p) for p in sorted(folder.iterdir())}
        (folder/"manifest.json").write_text(json.dumps(data, indent=2)+"\n", encoding="utf-8")
        check(folder)
        folder.rename(out)


def verified(folder):
    data = json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    actual = {p.name: digest(p) for p in folder.iterdir() if p.is_file() and p.name != "manifest.json"}
    if actual != data["sha256"] or "index.html" not in actual:
        raise ValueError("Missing or modified output")
    return data


def framing(source, subject, margin):
    if not 0 <= margin <= .30:
        raise ValueError("Choose a margin between 0 and 0.30")
    w, h = source
    l, t, r, b = [v*s for v,s in zip(subject, (w,h,w,h))]
    side = math.ceil(math.hypot(r-l, b-t)/(1-2*margin))
    x, y = (l+r-side)/2, (t+b-side)/2
    return dict(crop=[x, y, side], protected=[(l-x)/side, (t-y)/side, (r-x)/side, (b-y)/side],
                padding=x < 0 or y < 0 or x+side > w or y+side > h, margin=margin)


def picture(image, frame, background, n):
    x, y, side = frame["crop"]
    base = Image.new("RGB", (n, n), background)
    # Render only the visible intersection, including for very wide panoramas.
    bounds = (max(0, x), max(0, y), min(image.width, x+side), min(image.height, y+side))
    a, b, u, v = [round((p-offset)*n/side) for p,offset in zip(bounds, (x,y,x,y))]
    if u <= a or v <= b:
        raise ValueError("Subject becomes smaller than one pixel at this size")
    crop = image.resize((u-a, v-b), Image.Resampling.LANCZOS, box=bounds)
    base.paste(crop, (a,b), crop.getchannel("A"))
    return base


def masked(square):
    n = square.width
    size = 3*n
    mask = Image.new("L", (size, size))
    ImageDraw.Draw(mask).ellipse((0,0,size-1,size-1), fill=255)
    result = square.copy()
    result.putalpha(mask.resize(square.size, Image.Resampling.LANCZOS))
    return result


def page(sizes):
    rows = []
    for n in sorted(sizes, reverse=True):
        rows.append(f"""<section><label>{n} px</label><a href="Avatar-{n}.png" download>
<img alt="Square {n}" src="Avatar-{n}.png"></a>
<a href="Circle-{n}.png" download><img alt="Circle {n}" src="Circle-{n}.png"></a></section>""")
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Avatar study</title>
<style>body{margin:40px auto;max-width:760px;padding:0 4vw;background:#131519;color:#f0f3f6;
font:16px 'Segoe UI',sans-serif}body.light{background:#f9f8f6;color:#242830}h1{font-size:38px;
letter-spacing:-.04em;font-weight:550;margin-bottom:8px}button{float:right;padding:8px 13px;
border-radius:8px;background:inherit;color:inherit;border:1px solid #838894;cursor:pointer}
section{display:grid;grid-template-columns:18% 41% 41%;place-items:center;padding:16px 0;
border-bottom:1px solid #8886}section>*{max-width:100%}img{display:block;max-width:min(32vw,200px)}
section label{justify-self:start}p{line-height:1.55}header{font-weight:600}</style>
<button onclick="document.body.classList.toggle('light')">Switch background</button>
<h1>Account picture</h1><p>Select an image to save it. Large previews are capped at 200 px.</p>
<header><section><label>Size</label>Square<span>Circle</span></section></header>
"""+"".join(rows)+"</html>"


def check(folder):
    data = verified(folder)
    frame = framing(data["sourceSize"], data["subject"], data["frame"]["margin"])
    if frame != data["frame"]:
        raise ValueError("Framing mismatch")
    l,t,r,b = frame["protected"]
    if any(math.hypot(x-.5,y-.5) > .5-frame["margin"]+1e-8 for x in (l,r) for y in (t,b)):
        raise ValueError("Subject touches circular crop")
    for n in data["sizes"]:
        if type(n) is not int or not 16 <= n <= 2048:
            raise ValueError("Unexpected avatar size")
        with Image.open(folder/f"Avatar-{n}.png") as square, Image.open(folder/f"Circle-{n}.png") as circle:
            if square.size != (n,n) or square.mode != "RGB" or circle.mode != "RGBA" or circle.size != square.size:
                raise ValueError("Invalid image format")
            if circle.tobytes() != masked(square).tobytes():
                raise ValueError("Circular preview differs from square")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("plan", "build"):
        p = sub.add_parser(name)
        p.add_argument("--source", type=Path, required=True)
        p.add_argument("--subject", help="Normalized left,top,right,bottom. Defaults to visible content.")
        p.add_argument("--margin", type=float, default=.07)
        p.add_argument("--sizes", default="32,48,64,96,128,256,448")
        p.add_argument("--theme", type=Path)
        p.add_argument("--mode", choices=["light","dark"])
        p.add_argument("--background")
        p.add_argument("--output", type=Path, required=True)
    sub.add_parser("check").add_argument("folder", type=Path)
    a = parser.parse_args()
    try:
        if a.command == "check":
            print("Verified", len(check(a.folder)["sizes"]), "avatar pairs")
            return
        with Image.open(a.source) as im:
            image = ImageOps.exif_transpose(im).convert("RGBA")
        bbox = image.getchannel("A").getbbox()
        if not bbox:
            raise ValueError("Source is transparent")
        subject = rect(a.subject) if a.subject else [v/s for v,s in zip(bbox, image.size*2)]
        sizes = positive_sizes(a.sizes)
        background = a.background or palette(a.theme, a.mode)["canvas"]
        if not re.fullmatch("#[0-9a-fA-F]{6}", background):
            raise ValueError("Use #RRGGBB for the background")
        frame = framing(image.size, subject, a.margin)
        data = dict(sourceSize=image.size, subject=subject, frame=frame, background=background,
                    sizes=sizes, upscaled=[n for n in sizes if n > frame["crop"][2]])
        print(json.dumps(data, indent=2))
        if a.command == "build":
            def prepare(folder):
                for n in sizes:
                    square = picture(image, frame, background, n)
                    square.save(folder/f"Avatar-{n}.png")
                    masked(square).save(folder/f"Circle-{n}.png")
                (folder/"index.html").write_text(page(sizes), encoding="utf-8")
                return data
            export(a.output, prepare)
    except (ValueError, KeyError, TypeError, OSError, ZeroDivisionError) as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()
