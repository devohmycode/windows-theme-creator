"""Build a standalone offline gallery of completed wallpaper proposals."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageOps

from session import local_file, read
from wallpaper import contrast, dimensions, luminance, preview, select, shade_mask, zones


def warnings(image, side):
    mask = Image.new("L", image.size)
    for box in zones(image, side):
        lum = luminance(image.crop(box))
        # Pillow thresholds floating-point data after conversion to a byte band.
        above = lum.point(lambda v: v*1000 - (1.05/4.5-.05)*1000 + 1).convert("L")
        mask.paste(above.point([0]+[158]*255), box)
    return mask


def layer(folder, name, color, mask):
    result = Image.new("RGBA", mask.size, color)
    result.putalpha(mask)
    result.save(folder / name)


def build(folder, icons, output, samples=None):
    state = read(folder / "session.json")
    brief = state["brief"]
    side = brief["side"]
    size = dimensions(brief["size"])
    jobs = [job for job in state["jobs"] if job["status"] == "done"]
    if not jobs:
        raise ValueError("No completed proposals.")
    overlays = preview(Image.new("RGBA", size), select(icons, samples), side)
    template = (Path(__file__).resolve().parents[1] / "assets/gallery.html").read_text("utf-8")
    output.mkdir(parents=True, exist_ok=False)
    overlays.save(output / "icons.png")
    cards = []
    for index, job in enumerate(jobs, 1):
        route = brief["routes"][job["route"]]
        with Image.open(local_file(folder, job["image"])) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
        if image.size != size:
            raise ValueError("All previews must have the requested display dimensions.")
        image.save(output / f"{index}.png")
        mask = shade_mask(image, side)
        layer(output, f"{index}-shade.png", "black", mask)
        dark = Image.composite(Image.new("RGB", size), image, mask)
        ratios = []
        for suffix, sample in (("", image), ("-dim", dark)):
            layer(output, f"{index}{suffix}-risk.png", "#ff375e", warnings(sample, side))
            ratios.append(contrast(sample, side))
        price = job.get("cost", route.get("price"))
        cost = "Cost unknown" if price is None else (
            f"{price} {route['unit']}" + (" actual" if "cost" in job else " estimated"))
        cards.append(dict(id=job["id"], provider=route["provider"], model=route["model"],
                          source=job.get("original_size", route["resolution"] + " requested"),
                          cost=cost, ratios=ratios))
    data = dict(session=state["session"], items=cards, total=brief["total"],
                subject=brief["subject"], size=size, side=side)
    encoded = json.dumps(data, ensure_ascii=True).replace("<", r"\u003c")
    path = output / "index.html"
    path.write_text(template.replace("/*DATA*/", encoded), encoding="utf-8")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("icons", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--samples", nargs="+", help="Icon stems")
    args = parser.parse_args()
    try:
        print(build(args.folder, args.icons, args.output, args.samples))
    except (OSError, KeyError, ValueError, argparse.ArgumentTypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
