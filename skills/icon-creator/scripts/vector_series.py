"""Stage native icons and publish exactly the preview selected by its ID."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tempfile

from PIL import Image, ImageDraw
import engine
import folder_icons as fi
import paths
import styles_drawn as styles
import vector_art


def digest(data):
    return hashlib.sha256(data).hexdigest()


def preview(root, style, series, base):
    base.mkdir(parents=True, exist_ok=True)
    target = Path(tempfile.mkdtemp(prefix="preview-", dir=base))
    icons = series["icons"]
    sizes = series.get("sizes", engine.FOLDER_SIZES)
    out = target / "icons"
    out.mkdir()
    jobs = [(name, style, entry, out, False) for name, entry in icons.items()]
    fi.build_icons(root, jobs, sizes, force=True)
    sheet = Image.new("RGB", (1400, 130*((len(icons)+13)//14)), "#24262c")
    draw = ImageDraw.Draw(sheet)
    hashes = {}
    credits = ["Native drawings with project artwork, scaled and composited for " + style,
               "Brand names and marks belong to their owners."]
    font = engine._font(11)
    for i, (name, entry) in enumerate(icons.items()):
        ico = out / (name+".ico")
        frames = engine.read_ico(ico)
        if set(frames) != set(sizes) or any(not im.getbbox() for im in frames.values()):
            raise ValueError(f"Missing size or empty frame in {ico}")
        hashes[name] = digest(ico.read_bytes())
        x,y = i%14*100+50, i//14*130
        for size,top in [(64,6),(16,78)]:
            if size in frames:
                sheet.paste(frames[size], (x-size//2,y+top), frames[size])
        draw.text((x,y+110), name, fill="white", font=font, anchor="mm")
        shape = entry.get("shape","folder")
        art = vector_art.select(style,name,shape)
        if name in styles.BINS or (style=="sequoia" and name=="DriveStorage"):
            source = "native"
        elif (name in styles.FOLDERS or shape=="file" or
                                      (shape=="folder" and name not in styles.CATALOG)):
            source = "emblem"
        elif art:
            ref, _, meta = art
            source = f"{ref} {meta.get('license','')} {meta.get('source','')}"
        else:
            source = "native" if name in vector_art.OBJECTS else "emblem"
        if source=="emblem":
            meta = fi.find_emblem(root,entry["emblem"]).meta
            source += f" {entry['emblem']} {meta.get('license','')} {meta.get('source','')}"
        credits.append(f"{name}: {source}")
    sheet.save(target / "gallery.png")
    (target/"NOTICE.txt").write_text("\n".join(credits)+"\n", encoding="utf-8")
    manifest = dict(style=style, icons=icons, sizes=sizes, hashes=hashes,
                    notice=digest((target/"NOTICE.txt").read_bytes()))
    (target/"manifest.json").write_text(json.dumps(manifest, indent=2),encoding="utf-8")
    print(target / "gallery.png",flush=True)


def publish(root, style, series, target, replace):
    manifest = json.loads((target/"manifest.json").read_text(encoding="utf-8"))
    icons = series["icons"]
    if (manifest["style"]!=style or manifest["icons"]!=icons or
            manifest["sizes"]!=list(series.get("sizes",engine.FOLDER_SIZES))):
        raise ValueError("Series changed. Preview again.")
    files = {name+".ico": (target/"icons"/(name+".ico")).read_bytes() for name in icons}
    files["NOTICE.txt"] = (target/"NOTICE.txt").read_bytes()
    if digest(files["NOTICE.txt"])!=manifest["notice"] or any(
            digest(files[n+".ico"])!=manifest["hashes"][n] for n in icons):
        raise ValueError("Preview changed. Preview again.")
    dest = root/style
    if not replace and any((dest/name).exists() for name in files):
        raise FileExistsError("Use --replace after confirming replacement.")
    dest.mkdir(exist_ok=True)
    for name, data in files.items():
        engine.replace_file(dest/name,data)
    folders = series.setdefault("styles",[series.get("style","obsidian")])
    if style not in folders:
        folders.append(style)
    series.get("imports",{}).get(style,{}).pop("icons",None)
    fi.save_series(root,series)
    print(dest)


def main(style):
    parser = argparse.ArgumentParser(description=styles.STYLES[style])
    parser.add_argument("command",choices=["preview","build"])
    parser.add_argument("preview_id",nargs="?")
    parser.add_argument("--root",type=Path,required=True)
    parser.add_argument("--replace",action="store_true")
    args = parser.parse_args()
    root = paths.set_root(args.root)
    series = fi.load_series(root)
    if not series["icons"] or any(not n or Path(n).name!=n or ":" in n for n in series["icons"]):
        parser.error("Expected a series with valid icon names")
    base = root/"_source"/"prototypes"/style
    if args.command=="preview":
        preview(root,style,series,base)
    elif re.fullmatch("preview-[a-zA-Z0-9_-]+",args.preview_id or ""):
        publish(root,style,series,base/args.preview_id,args.replace)
    else:
        parser.error("Specify the approved preview ID")
