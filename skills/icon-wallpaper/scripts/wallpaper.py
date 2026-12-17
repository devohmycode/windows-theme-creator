"""Inspect icon artwork or proof a finished wallpaper. Requires Pillow."""
import argparse
import ctypes
import os
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

SIDE_WIDTH = 112
SIDES = ("left", "right", "both", "top", "none", "balanced")


def primary():
    if os.name == "nt":
        user = ctypes.windll.user32
        if user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return user.GetSystemMetrics(0), user.GetSystemMetrics(1)
    return None


def dimensions(value):
    try:
        w, h = map(int, value.lower().split("x"))
        if min(w, h) > 0:
            return w, h
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Use WIDTHxHEIGHT in pixels.")


def select(folder, requested):
    files = {}
    for parent in (folder / "PNG", folder):
        if not parent.is_dir():
            continue
        for path in sorted(parent.iterdir()):
            ext = path.suffix.lower()
            if ext in (".png", ".ico") and path.is_file():
                files.setdefault(path.stem.casefold(), {}).setdefault(ext, path)
    if not files:
        raise ValueError(f"No PNG or ICO artwork in {folder}.")
    if requested:
        missing = [n for n in requested if n.casefold() not in files]
        if missing:
            raise ValueError("Missing icons: " + ", ".join(missing))
        return [files[key] for key in dict.fromkeys(n.casefold() for n in requested)]
    keys = sorted(files)
    count = min(12, len(keys))
    return [files[keys[round(i*(len(keys)-1)/max(1,count-1))]] for i in range(count)]


def icon(paths, size):
    order = (".ico", ".png") if size == 48 else (".png", ".ico")
    path = next(paths[ext] for ext in order if ext in paths)
    with Image.open(path) as source:
        if source.format == "ICO" and (size, size) in source.ico.sizes():
            art = source.ico.getimage((size, size))
        else:
            art = source
        tile = ImageOps.pad(art.convert("RGBA"), (size,size), Image.Resampling.LANCZOS)
    return path.stem, tile


def font():
    try:
        return ImageFont.truetype("segoeui.ttf", 14)
    except OSError:
        return ImageFont.load_default(size=14)


def caption(draw, x, y, name, face, width):
    text = name
    if draw.textlength(text, font=face) > width:
        while text and draw.textlength(text+"…", font=face) > width:
            text = text[:-1]
        text += "…"
    draw.text((x,y), text, font=face, anchor="mt", fill="white",
              stroke_width=1, stroke_fill="#090a0d")


def study(samples):
    cols = min(4,len(samples))
    rows = (len(samples)+cols-1)//cols
    sheet = Image.new("RGB", (cols*208,rows*186+56), "#191b20")
    draw = ImageDraw.Draw(sheet)
    face = font()
    visible = []
    for i, paths in enumerate(samples):
        name, tile = icon(paths,128)
        x, y = 104+208*(i%cols), 12+186*(i//cols)
        sheet.paste(tile, (x-64,y), tile)
        caption(draw, x, y+137, name, face, 194)
        data = tile.get_flattened_data() if hasattr(tile,"get_flattened_data") else tile.getdata()
        visible.extend((r,g,b) for r,g,b,a in data if a>=160)
        print(name)
    if not visible:
        raise ValueError("No visible artwork in these samples.")
    strip = Image.new("RGB",(len(visible),1))
    strip.putdata(visible)
    reduced = strip.quantize(colors=8).convert("RGB")
    palette = sorted(reduced.getcolors(), reverse=True)
    for i, (_, color) in enumerate(palette):
        left = i*sheet.width//len(palette)
        right = (i+1)*sheet.width//len(palette)
        draw.rectangle((left,rows*186,right-1,sheet.height-1),fill=color)
    print("Frequent colors", *["#%02X%02X%02X" % color for _,color in palette])
    return sheet


def side_width(image):
    return min(image.width,max(SIDE_WIDTH,image.width//5))


def zones(image, side):
    width = side_width(image)
    if side == "balanced":
        yield (0, 0, *image.size)
    if side == "top":
        yield (0, 0, image.width, min(image.height, max(100, image.height//5)))
    if side in ("left", "both"):
        yield (0, 0, width, image.height)
    if side in ("right", "both"):
        yield (image.width-width, 0, image.width, image.height)


def luminance(area):
    linear = [v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4
              for v in (i/255 for i in range(256))]
    bands = [channel.point([weight*v for v in linear], "F")
             for channel,weight in zip(area.split(),(.2126,.7152,.0722))]
    from PIL import ImageMath
    lum = ImageMath.lambda_eval(lambda p: p["r"]+p["g"]+p["b"],
                                r=bands[0],g=bands[1],b=bands[2])
    return lum


def contrast(image, side):
    values = [luminance(image.crop(box)).getextrema()[1] for box in zones(image, side)]
    return 1.05/(.05+max(values)) if values else None


def shade_mask(image, side):
    mask = Image.new("L", image.size)
    for box in zones(image, side):
        if luminance(image.crop(box)).getextrema()[1] <= 1.05/4.5-.05:
            continue
        if side == "balanced":
            return Image.new("L", image.size, 146)
        length = image.height if side == "top" else image.width
        width = box[3] if side == "top" else box[2]-box[0]
        ramp = Image.new("L", (length,1))
        for x in range(min(length,width*2)):
            t = max(0, x/width-1)
            alpha = round(146*(1-t*t*(3-2*t)))
            ramp.putpixel((length-1-x if box[0] else x,0), alpha)
        if side == "top":
            ramp = ramp.transpose(Image.Transpose.TRANSPOSE)
        mask = ImageChops.lighter(mask, ramp.resize(image.size))
    return mask


def shade(image, side):
    return Image.composite(Image.new("RGB",image.size), image, shade_mask(image, side))


def preview(image, samples, side):
    if image.width < SIDE_WIDTH or image.height < 132:
        raise ValueError("A desktop preview needs at least 112x132 pixels.")
    proof = image.copy()
    draw = ImageDraw.Draw(proof)
    face = font()
    columns = proof.width//SIDE_WIDTH
    rows = (proof.height-36)//96
    for i,paths in enumerate(samples):
        if side == "none":
            break
        if side == "top":
            if i >= columns:
                break
            x,y = 56+i*SIDE_WIDTH,16
        elif side == "balanced":
            if i >= rows*columns:
                break
            across = min(columns, max((len(samples)+rows-1)//rows, round(len(samples)**.5)))
            down = min(rows, (len(samples)+across-1)//across)
            x = round((i%across+.5)*proof.width/across)
            y = round((i//across+.5)*(proof.height-36)/down)-32
        else:
            split = side == "both" and columns >= 2
            x = proof.width-56 if side=="right" or (split and i%2) else 56
            y = 16+(i//2 if split else i)*96
        if y+80 > proof.height-36:
            break
        name, tile = icon(paths,48)
        if proof.mode == "RGBA":
            proof.alpha_composite(tile,(x-24,y))
        else:
            proof.paste(tile,(x-24,y),tile)
        caption(draw,x,y+53,name,face,96)
    return proof


def save(outputs, folder):
    paths = [path.resolve() for path,_ in outputs]
    if len(set(paths)) != len(paths):
        raise ValueError("Use distinct paths for the preview and clean image.")
    for path in paths:
        if path.suffix.lower()!=".png" or path.exists():
            raise ValueError(f"Choose a new PNG path. Cannot write {path}")
        if path.parent in (folder.resolve(), (folder/"PNG").resolve()):
            raise ValueError("Save outputs outside the icon gallery.")
    created = []
    try:
        for path, (_,image) in zip(paths, outputs):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                created.append(path)
                image.save(stream, format="PNG")
            print(path)
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("folder", type=Path)
    common.add_argument("--samples", nargs="+", help="Icon stems")
    common.add_argument("--output", required=True, type=Path, help="New PNG path")
    actions = parser.add_subparsers(dest="action",required=True)
    actions.add_parser("inspect", parents=[common], help="Show samples and frequent colors")
    proof = actions.add_parser("preview", parents=[common], help="Overlay the icons on a separate copy")
    proof.add_argument("background", type=Path)
    proof.add_argument("--size", type=dimensions, help="Require an exact WIDTHxHEIGHT")
    proof.add_argument("--side", choices=SIDES, default="left")
    proof.add_argument("--shade", type=Path, help="New clean PNG with contrast adjustment if needed")
    args = parser.parse_args()
    try:
        samples = select(args.folder,args.samples)
        if args.action=="inspect":
            if screen := primary():
                print("Primary display: %dx%d" % screen)
            outputs = [(args.output,study(samples))]
        else:
            with Image.open(args.background) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
            if args.size and image.size != args.size:
                raise ValueError("Expected %dx%d, got %dx%d." % (*args.size,*image.size))
            outputs = []
            if args.shade:
                image = shade(image,args.side)
                outputs.append((args.shade,image))
            ratio = contrast(image,args.side)
            if ratio is not None:
                print(f"Minimum white contrast ({args.side}): {ratio:.2f}:1")
            if ratio is not None and ratio < 4.5:
                print("Review the icon area or save a separate copy with --shade.")
            outputs.append((args.output,preview(image,samples,args.side)))
        save(outputs,args.folder)
    except (ValueError,OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
