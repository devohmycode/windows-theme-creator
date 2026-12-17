"""Compose lock screen crops and an offline overlay simulation."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tempfile

from PIL import Image, ImageOps

from PIL import ImageDraw, ImageFilter, ImageStat


def positive_sizes(value, pair=False):
    sizes = []
    for part in value.lower().split(","):
        dims = tuple(int(v) for v in part.split("x"))
        if len(dims) != (2 if pair else 1) or not all((320 if pair else 16) <= n <= (8192 if pair else 2048) for n in dims):
            raise ValueError("Invalid image dimensions")
        if pair and dims[0]*dims[1] > 34_000_000:
            raise ValueError("Maximum size is 34 megapixels")
        sizes.append(dims if pair else dims[0])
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


def zones(layout):
    clock = (.38, .045, .62, .265) if layout == "top" else (.035, .56, .34, .78)
    return dict(clock=clock, notifications=(.315, .805, .685, .95), status=(.89, .91, .99, .99))


def safe(subject, areas):
    l, t, r, b = subject
    pad = .012
    return (0 <= l < r <= 1 and 0 <= t < b <= 1 and
            all(r+pad <= x or l-pad >= u or b+pad <= y or t-pad >= v for x,y,u,v in areas.values()))


def project(box, crop):
    x, y, w, h = crop
    l, t, r, b = box
    return [(l-x)/w, (t-y)/h, (r-x)/w, (b-y)/h]


def fit(source, size, subject, areas):
    ratio = (size[0]/size[1])/(source[0]/source[1])
    for step in range(41):
        zoom = 1+step*.02
        w, h = min(ratio, 1)/zoom, min(1/ratio, 1)/zoom
        def positions(span, lo, hi):
            start, end = max(0, hi-span), min(lo, 1-span)
            if start > end:
                return []
            return [start+(end-start)*i/16 for i in range(17)]
        options = []
        for x in positions(w, subject[0], subject[2]):
            for y in positions(h, subject[1], subject[3]):
                crop = [x, y, w, h]
                box = project(subject, crop)
                if safe(box, areas):
                    margin = min(box[0], box[1], 1-box[2], 1-box[3])
                    cost = abs(x+w/2-.5)+abs(y+h/2-.5)+4*max(0, .03-margin)
                    options.append((cost, crop, box))
        if options:
            _, crop, box = min(options)
            return dict(size=size, crop=crop, subject=box, file=f"LockScreen-{size[0]}x{size[1]}.png")
    raise ValueError(f"No safe crop for {size}. Try another layout, source or subject.")


def render(image, row, areas):
    x, y, w, h = row["crop"]
    bounds = (x*image.width, y*image.height, min(image.width, (x+w)*image.width),
              min(image.height, (y+h)*image.height))
    result = image.resize(row["size"], Image.Resampling.LANCZOS, box=bounds)
    # Feather a scrim only where the projected clock needs a darker background.
    l, t, r, b = areas["clock"]
    box = tuple(round(v*s) for v,s in zip((l,t,r,b), result.size*2))
    brightness = ImageStat.Stat(result.crop(box).convert("L")).mean[0]
    if brightness > 76:
        mask = Image.new("L", result.size)
        ImageDraw.Draw(mask).rectangle(box, fill=min(185, round(255*(1-66/brightness))))
        mask = mask.filter(ImageFilter.GaussianBlur(min(result.size)*.049))
        result.paste((0,0,0), mask=mask)
    return result


def style(box):
    l,t,r,b = box
    return f"left:{100*l}%;top:{100*t}%;width:{100*(r-l)}%;height:{100*(b-t)}%"


def preview(data):
    areas = data["zones"]
    cards = []
    for item in data["images"]:
        w,h = item["size"]
        cards.append(f"""<section><header>{w} × {h}<a href="{item['file']}" download>Save clean PNG ↓</a></header>
<div class="screen"><img src="{item['file']}" alt="Lock screen">
<div class="clock" style="{style(areas['clock'])}"><strong>10:08</strong><span>Wednesday, December 16</span></div>
<div class="notice" style="{style(areas['notifications'])}"><b>Calendar</b><span>Design review · 11:00</span></div>
<div class="status" style="{style(areas['status'])}">◓ ▰</div>
<div class="subject" style="{style(item['subject'])}"></div></div></section>""")
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Lock screen study</title>
<style>*{box-sizing:border-box}body{max-width:1180px;background:#121419;color:#f6f7fa;margin:auto;
padding:3vw;font:16px 'Segoe UI',sans-serif}h1{font-size:clamp(28px,4vw,48px);font-weight:550;letter-spacing:-.04em}
header{display:flex;justify-content:space-between;margin:32px 0 12px}a{color:VAR}img{width:100%;display:block}
label{margin-right:20px}input{accent-color:VAR}.screen{position:relative;container-type:inline-size;
overflow:hidden;border-radius:12px}.screen div{position:absolute;display:flex;align-items:center;justify-content:center;
flex-direction:column;text-shadow:0 2px 6px #0006;font-size:1.55cqw;color:white}.clock strong{font-weight:500;
font-size:6.6cqw;line-height:1}.clock span{font-size:1.3cqw}.notice{background:#121621c9;
border:1px solid #fff3;border-radius:1.4cqw;font-size:1.45cqw!important}.screen .status{font-size:1.9cqw}
.screen .subject{display:none;border:2px dashed #66ffd6}.zones .subject{display:block}.zones .clock,.zones .notice,
.zones .status{outline:2px dashed #fcc473}body.clean .screen div{display:none}p{color:#bfc5ce;line-height:1.5}</style>
<h1>Lock screen study</h1><p>Simulated overlays. Dashed outlines mark the protected subject in mint and reserved areas in amber.</p>
<label><input type="checkbox" onchange="document.body.classList.toggle('zones',this.checked)"> Show zones</label>
<label><input type="checkbox" onchange="document.body.classList.toggle('clean',this.checked)"> Clean image</label>
""".replace("VAR", data["palette"]["accent"])+"".join(cards)+"</html>"


def check(folder):
    data = verified(folder)
    if not data["images"] or data["layout"] not in ("top", "left"):
        raise ValueError("Invalid layout")
    for item in data["images"]:
        expected = project(data["sourceSubject"], item["crop"])
        if (expected != item["subject"] or not safe(expected, zones(data["layout"]))
                or item["file"] not in data["sha256"]):
            raise ValueError("Invalid subject placement")
        with Image.open(folder/item["file"]) as im:
            if im.format != "PNG" or list(im.size) != item["size"]:
                raise ValueError("Invalid lock screen export")
            im.verify()
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("plan", "build"):
        p = sub.add_parser(name)
        p.add_argument("--source", type=Path, required=True)
        p.add_argument("--subject", required=True, help="Normalized left,top,right,bottom")
        p.add_argument("--sizes", default="2560x1600,1920x1080")
        p.add_argument("--layout", choices=["top","left"], default="top")
        p.add_argument("--theme", type=Path)
        p.add_argument("--mode", choices=["light","dark"])
        p.add_argument("--output", required=True, type=Path)
    sub.add_parser("check").add_argument("folder", type=Path)
    a = parser.parse_args()
    try:
        if a.command == "check":
            print("Verified", len(check(a.folder)["images"]), "clean lock screens")
            return
        colors = palette(a.theme, a.mode)
        with Image.open(a.source) as source:
            image = ImageOps.exif_transpose(source).convert("RGBA")
        base = Image.new("RGB", image.size, colors["canvas"])
        base.paste(image, mask=image.getchannel("A"))
        subject = rect(a.subject)
        areas = zones(a.layout)
        images = [fit(base.size, size, subject, areas) for size in positive_sizes(a.sizes, True)]
        print(json.dumps(images, indent=2))
        if a.command == "build":
            def prepare(folder):
                for item in images:
                    render(base, item, areas).save(folder/item["file"])
                data = dict(layout=a.layout, zones=areas, sourceSubject=subject, images=images, palette=colors)
                (folder/"index.html").write_text(preview(data), encoding="utf-8")
                return data
            export(a.output, prepare)
    except (ValueError, KeyError, TypeError, OSError, ZeroDivisionError) as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()
