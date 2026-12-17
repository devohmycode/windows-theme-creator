# /// script
# requires-python = ">=3.10"
# dependencies = ["fonttools>=4.60,<5", "Pillow>=11", "brotli>=1.1"]
# ///
"""Compare local and online fonts and make reversible per-app selections."""
import argparse
import base64
import json
from pathlib import Path
import re
import sys
import tempfile
from PIL import Image
import font_catalog as catalog
import font_settings
import font_install

ROLES = ("display", "text", "terminal")
TEMPLATE = Path(__file__).resolve().parents[1]/"assets"/"gallery.html"


def search(a):
    skipped = 0
    if a.source in ("installed", "folder"):
        if (a.source == "folder") != bool(a.directory):
            raise ValueError("Use --directory with --source folder")
        items, skipped = catalog.local(a.directory)
    else:
        items = list(catalog.google() if a.source == "google" else catalog.nerd())
        if a.prompt or a.french:
            raise ValueError("Glyph checks require local font files")
    matches = [f for f in items if a.query.casefold() in f["family"].casefold()
               and (not a.category or f["category"] == a.category)
               and (not a.prompt or f["prompt"]) and (not a.french or f["french"])]
    return json.dumps(dict(total=len(items), skipped=skipped, matches=len(matches),
                           families=matches[:a.limit]), ensure_ascii=True, indent=2)


def safe(root, rel):
    path = (root/rel).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError("Missing or external bundle asset")
    return path


def specimens(root, doc):
    sources = {}
    for family, info in doc["fonts"].items():
        if info["source"] == "google":
            data_file = safe(root, info["file"])
            raw = data_file.read_bytes()
            license_file = safe(root, Path(info["file"]).parent/"OFL.txt")
            if (catalog.digest(raw) != info["sha256"] or
                    catalog.digest(license_file.read_bytes()) != info["licenseHash"] or
                    catalog.inspect_file(data_file, "google")[0]["family"] != family):
                raise ValueError("Mismatched font or license")
            sources[family] = base64.b64encode(raw).decode("ascii")
    return sources


def gallery(root, doc):
    data = json.dumps(doc, ensure_ascii=True).replace("<", "\\u003c")
    payload = json.dumps(specimens(root, doc)).replace("<", "\\u003c")
    return TEMPLATE.read_text(encoding="utf-8").replace("/*DATA*/", data+", files="+payload, 1)


def check(folder, *, removal=False):
    doc = json.loads((folder/"typography.json").read_text(encoding="utf-8"))
    if doc["version"] != 1 or not doc["sets"]:
        raise ValueError("Invalid typography profile")
    for item in doc["sets"]:
        for role in ROLES:
            name = item[role]
            info = doc["fonts"][name]
            if info["family"] != name or info["source"] not in ("installed", "google"):
                raise ValueError("Invalid family record")
            if role == "terminal" and info["category"] != "monospace":
                raise ValueError("Terminal text needs a fixed-width font")
    if removal:
        # A later gallery template revision must not block removal.
        specimens(folder, doc)
        return doc
    for icon in doc["icons"]:
        if catalog.digest(safe(folder, icon["file"]).read_bytes()) != icon["sha256"]:
            raise ValueError("Changed thumbnail")
    if (folder/"index.html").read_text(encoding="utf-8") != gallery(folder, doc):
        raise ValueError("Preview does not match profile")
    return doc


def thumbnails(source, root, names):
    if not source:
        return []
    folder = source/"PNG" if (source/"PNG").is_dir() else source
    files = sorted(folder.glob("*.png")) or sorted(folder.glob("*.ico"))
    if not files:
        raise ValueError("No PNG or ICO artwork")
    if names:
        by_name = {p.stem.casefold():p for p in files}
        files = [by_name[name.casefold()] for name in names]
    else:
        files = files[::max(1, len(files)//6)]
    result = []
    for i, file in enumerate(files[:6]):
        with Image.open(file) as im:
            thumb = im.convert("RGBA")
            thumb.thumbnail((192,192), Image.Resampling.LANCZOS)
            path = root/f"icon-{i}.png"
            thumb.save(path)
            result.append(dict(name=file.stem, file=path.name, sha256=catalog.digest(path.read_bytes())))
    return result


def build(a, root):
    theme = json.loads(a.theme.read_text(encoding="utf-8-sig")) if a.theme else {}
    name = a.name or theme.get("name") or (a.icons.name if a.icons else "Typography")
    accent = theme.get("variants", {}).get("dark", {}).get("accent")
    if a.accent:
        accent = a.accent
    if accent and not re.fullmatch(r"#[0-9A-Fa-f]{6}", accent):
        raise ValueError("Use a hex accent")
    icons = thumbnails(a.icons, root, a.samples)
    installed, skipped = catalog.local()
    pool = {entry["family"].casefold():entry for entry in installed}
    for family in dict.fromkeys(a.web):
        if family.casefold() not in pool:
            pool[family.casefold()] = catalog.specimen(family, root)
    fonts, sets = {}, []
    for row in a.sets:
        if len(row) != 4 or any(not part.strip() for part in row):
            raise ValueError("Specify a label, display, text and terminal font")
        item = {"label":row[0]}
        for role, requested in zip(ROLES, row[1:]):
            info = pool.get(requested.casefold())
            if not info:
                raise ValueError(f"{requested} is not installed. Check the family or explicitly use --web.")
            item[role] = info["family"]
            fonts[info["family"]] = info
        sets.append(item)
    doc = dict(version=1, name=name, sets=sets, fonts=fonts, icons=icons, accent=accent,
               inventory=dict(families=len(installed), skipped=skipped))
    (root/"typography.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    (root/"index.html").write_text(gallery(root, doc), encoding="utf-8")
    check(root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    s = sub.add_parser("search")
    s.add_argument("--source", choices=("installed", "folder", "google", "nerd"), default="installed")
    s.add_argument("--directory", type=Path)
    s.add_argument("--query", default="")
    s.add_argument("--category")
    s.add_argument("--prompt", action="store_true")
    s.add_argument("--french", action="store_true")
    s.add_argument("--limit", type=int, default=30)
    b = sub.add_parser("build")
    b.add_argument("--icons", type=Path)
    b.add_argument("--samples", nargs="+")
    b.add_argument("--theme", type=Path)
    b.add_argument("--accent")
    b.add_argument("--name")
    b.add_argument("--set", dest="sets", nargs=4, action="append", required=True,
                   metavar=("LABEL", "DISPLAY", "TEXT", "TERMINAL"))
    b.add_argument("--web", action="append", default=[], metavar="OFL_FAMILY")
    b.add_argument("--output", type=Path, required=True)
    sub.add_parser("check").add_argument("bundle", type=Path)
    for action in ("install", "uninstall", "apply", "restore"):
        p = sub.add_parser(action)
        p.add_argument("--write", action="store_true")
        if action != "restore":
            p.add_argument("bundle", type=Path)
            p.add_argument("--family", required=True)
        if action in ("apply", "restore"):
            p.add_argument("--settings", type=Path, required=True)
            p.add_argument("--backup", type=Path, required=True)
        if action == "apply":
            p.add_argument("--app", choices=["terminal","vscode-editor","vscode-terminal"], required=True)
            p.add_argument("--profile")
    a = parser.parse_args()
    try:
        if a.action == "search":
            print(search(a))
        elif a.action == "build":
            if a.output.exists():
                raise ValueError("Choose a new output directory")
            a.output.parent.mkdir(exist_ok=True, parents=True)
            with tempfile.TemporaryDirectory(dir=a.output.parent) as tmp:
                folder = Path(tmp)/"bundle"
                folder.mkdir()
                build(a, folder)
                folder.rename(a.output)
            print(a.output/"index.html")
        elif a.action == "restore":
            print(font_settings.change(a.settings, a.backup, a.write))
        else:
            doc = check(a.bundle, removal=a.action == "uninstall")
            if a.action == "check":
                print(f"Verified {len(doc['sets'])} sets and {len(doc['fonts'])} fonts")
                return
            info = doc["fonts"][a.family]
            if a.action == "apply":
                chosen = next((f for f in catalog.local()[0] if f["family"] == a.family), None)
                if not chosen or chosen["category"] != "monospace":
                    raise ValueError("Choose an installed, fixed-width font for this target")
                print(font_settings.change(a.settings, a.backup, a.write, a.app, a.family, a.profile))
            else:
                print(font_install.manage(a.bundle, info, a.action == "uninstall", a.write))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, catalog.TTLibError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
