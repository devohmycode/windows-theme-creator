"""Icons taken from a third-party icon theme instead of being drawn.

series.json may give a style an import:

    "imports": {"captiva": {"theme": "_source/third-party/captiva-icon-theme/Captiva",
                            "license": "GPL-3.0", "source": "https://github.com/...",
                            "icons": {"Terminal": "apps/utilities-terminal", ...}}}

The theme holds one folder per size (16x16 … 256x256) with the same relative paths inside. For each
size of the series, import_icon takes the picture of that size, else reduces the nearest larger one
(Lanczos), and writes <style>/<Name>.ico. folder_icons.py calls it for the mapped icons of the style.

Usage (in the icons folder, or with ICON_CREATOR_ROOT set):
    python theme_import.py check captiva      every mapped picture exists, and which sizes are made
"""
import json
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402
from engine import write_ico  # noqa: E402
from styles_captiva import filled  # noqa: E402


def theme_sizes(theme: Path) -> list:
    out = []
    for p in theme.iterdir():
        w, _, h = p.name.partition("x")
        if p.is_dir() and w.isdigit() and w == h:
            out.append(int(w))
    return sorted(out)


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def resolved(path: Path) -> Path:
    """Themes alias icons with symbolic links; Git on Windows may check them out as small text
    files holding the target's relative path. Follow those (a few hops at most)."""
    for _ in range(6):
        data = path.read_bytes()[:256]
        if data.startswith(PNG_SIGNATURE):
            return path
        target = data.decode("utf-8", "replace").strip()
        if not target or len(target) > 200 or "\n" in target:
            break
        path = (path.parent / target).resolve()
        if not path.exists():
            break
    raise ValueError(f"{path}: not a PNG picture")


def picture(theme: Path, rel: str, size: int, available: list):
    """(image, size it came from) for one size of the icon."""
    for s in [size] + [a for a in available if a > size]:
        path = theme / f"{s}x{s}" / f"{rel}.png"
        if path.exists():
            try:
                path = resolved(path)
            except ValueError:      # not a picture (some themes ship an SVG named .png): next size up
                continue
            im = Image.open(path).convert("RGBA")
            if im.size != (size, size):
                im = im.resize((size, size), Image.LANCZOS)
            return im, s
    raise FileNotFoundError(f"{rel}: no picture of {size} px or larger in {theme}")


def import_icon(root: Path, name: str, style: str, spec: dict, sizes: list, out: Path,
                png: int | None = None) -> Path:
    theme = root / spec["theme"]
    rel = spec["icons"][name]
    available = theme_sizes(theme)
    images, made = {}, []
    largest = max(available)
    for size in sizes:
        if size >= 32:   # the theme's largest picture fitted so that its tile spans 95 % of the cell
            images[size] = filled(picture(theme, rel, largest, available)[0], size)
            made.append(f"{size} fitted from {largest}")
            continue
        images[size], source = picture(theme, rel, size, available)
        if source != size:
            made.append(f"{size} from {source}")
    out.mkdir(parents=True, exist_ok=True)
    ico = out / f"{name}.ico"
    write_ico(ico, images)
    if png:   # the theme's largest picture, fitted as the icon's sizes from 32 px
        im = filled(picture(theme, rel, largest, available)[0], png)
        (out / "PNG").mkdir(exist_ok=True)
        im.save(out / "PNG" / f"{name}.png", optimize=True)
    note = f"; reduced: {', '.join(made)}" if made else ""
    print(f"{ico}  ({ico.stat().st_size // 1024} KB, from {style} theme picture {rel}{note})")
    return ico


def main() -> None:
    if len(sys.argv) != 3 or sys.argv[1] != "check":
        sys.exit(__doc__)
    root = paths.resolve_root()
    series = json.loads((root / "_source" / "series.json").read_text(encoding="utf-8"))
    spec = series.get("imports", {}).get(sys.argv[2])
    if not spec:
        sys.exit(f"No import for style {sys.argv[2]} in series.json")
    theme = root / spec["theme"]
    available = theme_sizes(theme)
    sizes = series.get("sizes", [16, 20, 24, 32, 40, 48, 64, 96, 256])
    missing = [n for n in spec["icons"] if n not in series["icons"]]
    if missing:
        print("Not in the series:", ", ".join(missing))
    for name, rel in spec["icons"].items():
        made = []
        for size in sizes:
            _, source = picture(theme, rel, size, available)
            if source != size:
                made.append(f"{size}<-{source}")
        print(f"{name}: {rel}" + (f" (reduced {', '.join(made)})" if made else ""))
    print(f"{len(spec['icons'])} icons from {theme} (sizes {available}), license {spec.get('license', '?')}")


if __name__ == "__main__":
    main()
