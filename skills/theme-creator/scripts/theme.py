"""Build a portable Windows theme without opening it or changing user settings."""
import argparse
from hashlib import sha256
import html
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

from PIL import Image


ROLES = ("Arrow Help AppStarting Wait Crosshair IBeam NWPen No SizeNS SizeWE "
         "SizeNWSE SizeNESW SizeAll UpArrow Hand Pin Person").split()
POINTERS = {r: r.lower()+(".ani" if r in ("AppStarting", "Wait") else ".cur") for r in ROLES}
BACKGROUNDS = {"PNG": "png", "JPEG": "jpg", "BMP": "bmp"}
STYLES = {"fill": 10, "fit": 6, "stretch": 2, "center": 0, "span": 22}


def digest(file):
    h = sha256()
    with file.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_cursor(path):
    data = path.read_bytes()
    if path.suffix == ".ani":
        if (len(data) < 56 or data[:4] != b"RIFF" or data[8:12] != b"ACON"
                or int.from_bytes(data[4:8], "little")+8 != len(data)
                or b"anih" not in data or b"fram" not in data or b"icon" not in data):
            raise ValueError(f"Invalid animated cursor header: {path.name}")
        return
    if len(data) < 22 or data[:4] != b"\0\0\2\0":
        raise ValueError(f"Invalid cursor: {path.name}")
    count = int.from_bytes(data[4:6], "little")
    if not count or len(data) < 6+16*count:
        raise ValueError(f"Invalid directory: {path.name}")
    for i in range(count):
        w, h, x, y, length, offset = struct.unpack_from("<BB2xHHII", data, 6+16*i)
        if (x >= (w or 256) or y >= (h or 256) or not length
                or offset < 6+16*count or offset+length > len(data)):
            raise ValueError(f"Invalid cursor entry: {path.name}")


def image_format(path):
    with Image.open(path) as im:
        if im.format not in BACKGROUNDS or getattr(im, "is_animated", False):
            raise ValueError("Choose a still PNG, JPEG or BMP")
        fmt = BACKGROUNDS[im.format]
        im.load()
    return fmt


def validate(spec):
    name = spec["name"]
    if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or name != name.strip()
            or any(c in name for c in "[]%=") or name.startswith("@") or not name.isprintable()):
        raise ValueError("Choose a plain display name of 1 to 80 characters")
    if spec["mode"] not in ("light", "dark") or spec["style"] not in STYLES:
        raise ValueError("Invalid appearance or wallpaper style")
    if not isinstance(spec["accent"], str) or not re.fullmatch("#[0-9A-Fa-f]{6}", spec["accent"]):
        raise ValueError("Accent must be #RRGGBB")
    if spec["image"] not in BACKGROUNDS.values() or type(spec["pointers"]) is not bool:
        raise ValueError("Invalid asset selection")


def settings(profile, name, mode, accent, style, wallpaper, cursors):
    p = json.loads(profile.read_text(encoding="utf-8-sig")) if profile else {}
    if not isinstance(p, dict):
        raise ValueError("Expected a design profile object")
    mode = mode or p.get("preferred", "dark")
    if profile and not accent:
        variants = p.get("variants")
        if not isinstance(variants, dict) or not isinstance(variants.get(mode), dict):
            raise ValueError("Design profile lacks the selected variant")
        accent = variants[mode]["accent"]
    spec = dict(name=name or p.get("name", wallpaper.stem), mode=mode,
                accent=accent or "#0078D4", style=style, image=image_format(wallpaper),
                pointers=bool(cursors))
    validate(spec)
    if cursors:
        for filename in POINTERS.values():
            validate_cursor(cursors/filename)
    return spec


def background(spec):
    return "DesktopBackground/Wallpaper."+spec["image"]


def theme_bytes(spec):
    validate(spec)
    mode = spec["mode"].capitalize()
    lines = ["[Theme]", "DisplayName="+spec["name"], ""]
    if spec["pointers"]:
        lines += [r"[Control Panel\Cursors]", "DefaultValue="+spec["name"]]
        lines += [f"{k}={v}" for k, v in POINTERS.items()] + [""]
    lines += [r"[Control Panel\Desktop]", "Wallpaper="+background(spec).replace("/", "\\"),
              "TileWallpaper=0", f"WallpaperStyle={STYLES[spec['style']]}", "Pattern=", "",
              "[VisualStyles]", r"Path=%SystemRoot%\Resources\Themes\Aero\Aero.msstyles",
              "ColorStyle=NormalColor", "Size=NormalSize", "AutoColorization=0",
              "ColorizationColor=0xFF"+spec["accent"][1:].upper(), "SystemMode="+mode, "AppMode="+mode,
              "", "[MasterThemeSelector]", "MTSM=DABJDKT", ""]
    return b"\xff\xfe" + "\r\n".join(lines).encode("utf-16le")


def members(spec):
    return ["Desktop.theme", *(POINTERS.values() if spec["pointers"] else []), background(spec)]


def native(root, spec):
    """Use only internally assigned filenames in cabinet directives and commands."""
    if os.name != "nt":
        raise ValueError("Use Windows for cabinet creation or pass --folder-only")
    system = Path(os.environ["SystemRoot"])/"System32"
    with tempfile.TemporaryDirectory() as temp:
        job = Path(temp)
        for rel in members(spec):
            shutil.copyfile(root/rel, job/Path(rel).name)
        directives = [".OPTION EXPLICIT", ".Set Cabinet=on", ".Set Compress=on",
                      ".Set CompressionType=MSZIP", ".Set MaxDiskSize=0",
                      ".Set CabinetNameTemplate=Desktop.themepack", ".Set DiskDirectoryTemplate=output",
                      *members(spec)[:-1], ".Set DestinationDir=DesktopBackground",
                      Path(background(spec)).name]
        (job/"pack.ddf").write_text("\n".join(directives)+"\n", encoding="ascii")
        check = job/"unpacked"
        check.mkdir()
        for cmd in ([system/"makecab.exe", "/F", "pack.ddf"],
                    [system/"expand.exe", "-F:*", r"output\Desktop.themepack", "unpacked"]):
            result = subprocess.run(cmd, cwd=job, capture_output=True, timeout=120,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode:
                raise ValueError((result.stdout+result.stderr).decode("mbcs", "replace")[-600:])
        actual = {f.relative_to(check).as_posix(): digest(f) for f in check.rglob("*") if f.is_file()}
        if actual != {rel: digest(root/rel) for rel in members(spec)}:
            raise ValueError(f"Cabinet round trip did not preserve the asset tree: {list(actual)}")
        shutil.copyfile(job/"output/Desktop.themepack", root/"Desktop.themepack")


def preview(spec):
    name = html.escape(spec["name"])
    fg, bg = ("#16191d", "#fafafa") if spec["mode"] == "light" else ("#f1f3f5", "#17191e")
    label = "17 custom pointers" if spec["pointers"] else "Pointer scheme omitted"
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{name}</title>
<style>body{{margin:4vw auto;max-width:1120px;padding:0 4vw;background:{bg};color:{fg};font:17px Segoe UI,sans-serif}}
img{{width:100%;border-radius:14px}}i{{display:inline-block;background:{spec['accent']};width:1em;height:1em;
border:1px solid currentColor;border-radius:50%;vertical-align:middle}}h1{{font-weight:500}}</style>
<h1>{name}</h1><p><i></i> {spec['accent']} · {spec['mode']} · {spec['style']} · {label}</p>
<img alt="Theme wallpaper" src="{background(spec)}"><p>Local preview only. Opening a theme changes Windows settings.</p></html>"""


def check(root):
    manifest = json.loads((root/"manifest.json").read_text(encoding="utf-8"))
    spec = manifest["settings"]
    validate(spec)
    if (root/"Desktop.theme").read_bytes() != theme_bytes(spec):
        raise ValueError("Unexpected theme sections or asset references")
    if image_format(root/background(spec)) != spec["image"]:
        raise ValueError("Unexpected image type")
    if spec["pointers"]:
        for filename in POINTERS.values():
            validate_cursor(root/filename)
    paths = members(spec)+["index.html"]
    if manifest["cabinet"]:
        paths.append("Desktop.themepack")
    if manifest["sha256"] != {rel: digest(root/rel) for rel in paths}:
        raise ValueError("Asset or package digest mismatch")
    return spec


def build(dest, spec, wallpaper, cursors, folder_only):
    if dest.exists():
        raise ValueError("Choose a fresh output directory")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        root = Path(temp)/"bundle"
        (root/"DesktopBackground").mkdir(parents=True)
        shutil.copyfile(wallpaper, root/background(spec))
        if cursors:
            for filename in POINTERS.values():
                shutil.copyfile(cursors/filename, root/filename)
        (root/"Desktop.theme").write_bytes(theme_bytes(spec))
        (root/"index.html").write_text(preview(spec), encoding="utf-8")
        paths = members(spec)+["index.html"]
        if not folder_only:
            native(root, spec)
            paths.append("Desktop.themepack")
        manifest = dict(settings=spec, cabinet=not folder_only,
                        sha256={rel: digest(root/rel) for rel in paths})
        (root/"manifest.json").write_text(json.dumps(manifest, indent=2)+"\n", encoding="utf-8")
        check(root)
        root.rename(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("plan", "build"):
        p = sub.add_parser(command)
        p.add_argument("--theme", type=Path, help="Local theme.json design profile")
        p.add_argument("--wallpaper", required=True, type=Path)
        p.add_argument("--cursors", type=Path, help="Folder containing a complete 17-role cursor set")
        p.add_argument("--name")
        p.add_argument("--mode", choices=["light", "dark"])
        p.add_argument("--accent")
        p.add_argument("--style", choices=STYLES, default="fill")
        p.add_argument("--output", required=True, type=Path)
        p.add_argument("--folder-only", action="store_true", help="Skip the Windows cabinet")
    sub.add_parser("check").add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "check":
            print(json.dumps(check(args.folder), indent=2))
            return
        spec = settings(args.theme, args.name, args.mode, args.accent, args.style, args.wallpaper, args.cursors)
        if args.output.exists():
            raise ValueError("Choose a new output directory")
        print(json.dumps(dict(settings=spec, output=str(args.output), files=members(spec),
                              cabinet=not args.folder_only,
                              omitted=[] if args.cursors else ["Custom cursor scheme"]), indent=2))
        if args.command == "build":
            build(args.output, spec, args.wallpaper, args.cursors, args.folder_only)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
