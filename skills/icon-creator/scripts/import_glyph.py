# -*- coding: utf-8 -*-
"""Imports a free pictogram as the master drawing of an emblem.

    python import_glyph.py fluent "Music Note 2" --emblem note [--size 24] [--style filled|regular]
    python import_glyph.py material description --emblem text2 [--size 48] [--style rounded] [--filled]
    python import_glyph.py lucide file-text --emblem text3
    python import_glyph.py phosphor folder --emblem folder [--style regular|bold|fill|duotone…]
    python import_glyph.py tabler file-text --emblem text4 [--style outline|filled]
    python import_glyph.py bootstrap file-earmark-text --emblem text5
    python import_glyph.py pixelart folder --emblem pixel-folder
    python import_glyph.py simpleicons googlechrome --emblem chrome      (brand logos)
    python import_glyph.py file <path.svg> --emblem my-emblem --license "…"
    [--root <icons folder>]   (default: the icons folder paths.py finds)

Writes _source/emblems/<emblem>/: source.svg (the original file), master.svg (tight box, "shape"
group), emblem.json (source, license). The 16/20/24 px patterns are still to do:
folder_icons.py --sketch <emblem>, then retouch by hand. Downloads from GitHub (raw):
do it only with the user's consent. Licenses: references/styles.md. Logos from any connector
(Simple Icons, Iconify, a website...): logo_fetch.py get <ref> --emblem <emblem>, which calls
emblem_from_svg() below.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ inside the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402
from engine import num, tight_box  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)
RAW = "https://raw.githubusercontent.com"
LICENSES = {
    "fluent": "MIT — Fluent UI System Icons (Microsoft)",
    "material": "Apache-2.0 — Material Symbols (Google)",
    "lucide": "ISC — Lucide",
    "phosphor": "MIT — Phosphor Icons",
    "tabler": "MIT — Tabler Icons",
    "bootstrap": "MIT — Bootstrap Icons",
    "pixelart": "MIT — pixelarticons",
    "simpleicons": "CC0 — Simple Icons (the logo stays a trademark of its owner)",
}
PRESENTATION = ("fill", "fill-rule", "clip-rule", "stroke", "stroke-width", "stroke-linecap",
                "stroke-linejoin", "stroke-miterlimit")


def url_for(source: str, name: str, size: int | None, style: str | None, filled: bool) -> str:
    if source == "fluent":
        file = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
        return (f"{RAW}/microsoft/fluentui-system-icons/main/assets/{urllib.parse.quote(name)}/SVG/"
                f"ic_fluent_{file}_{size or 24}_{style or 'filled'}.svg")
    if source == "material":
        return (f"{RAW}/google/material-design-icons/master/symbols/web/{name}/materialsymbols{style or 'rounded'}/"
                f"{name}{'_fill1' if filled else ''}_{size or 48}px.svg")
    if source == "lucide":
        return f"{RAW}/lucide-icons/lucide/main/icons/{name}.svg"
    if source == "phosphor":
        weight = style or "regular"
        return f"{RAW}/phosphor-icons/core/main/assets/{weight}/{name}{'' if weight == 'regular' else '-' + weight}.svg"
    if source == "tabler":
        return f"{RAW}/tabler/tabler-icons/main/icons/{style or 'filled'}/{name}.svg"
    if source == "bootstrap":
        return f"{RAW}/twbs/icons/main/icons/{name}.svg"
    if source == "pixelart":
        return f"{RAW}/halfmage/pixelarticons/master/svg/{name}.svg"
    if source == "simpleicons":
        return f"{RAW}/simple-icons/simple-icons/develop/icons/{name}.svg"
    raise ValueError(source)


def emblem_folder(emblem: str, root: str | Path | None = None) -> Path:
    return paths.resolve_root(root) / "_source" / "emblems" / emblem


def emblem_from_svg(text: str, emblem: str, root: str | Path | None = None, description: str = "",
                    license_: str = "to be stated", origin: str = "", extra: dict | None = None) -> Path:
    """Turns an SVG drawing into the master of a new emblem in <root>/_source/emblems/<emblem>/.
    extra: more keys for emblem.json (license_url, sha256...). Raises FileExistsError if the
    emblem already exists."""
    folder = emblem_folder(emblem, root)
    if (folder / "emblem.json").exists():
        raise FileExistsError(f"{folder} already exists: choose another emblem name.")
    import_svg(text.lstrip("\ufeff"), folder, emblem, description or f"Imported from {origin}", license_, origin,
               extra)
    return folder


def _safe_xml_comment(text: str) -> str:
    """XML comments must not contain '--' or end with '-'."""
    while "--" in text:
        text = text.replace("--", "- -")
    return text.rstrip("-")


def import_svg(text: str, folder: Path, name: str, description: str, license_: str, origin: str,
               extra: dict | None = None) -> None:
    root = ET.fromstring(text)
    vb = [float(v) for v in root.get("viewBox", "0 0 24 24").replace(",", " ").split()]
    attrs = "".join(f' {k}="{root.get(k)}"' for k in PRESENTATION if root.get(k) is not None)
    children = "".join(ET.tostring(e, encoding="unicode") for e in root
                       if e.tag.split("}")[-1] not in ("title", "desc", "metadata", "defs"))
    x, y, w, h = tight_box(text, vb)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "source.svg").write_text(text, encoding="utf-8")
    comment = _safe_xml_comment(f"{description} ; license {license_} ; {origin}")
    (folder / "master.svg").write_text(
        f'<svg xmlns="{SVG_NS}" viewBox="{num(x)} {num(y)} {num(w)} {num(h)}">\n'
        f'  <!-- {comment} -->\n'
        f'  <g id="shape"{attrs}>{children}</g>\n'
        f'  <g id="details"/>\n</svg>\n', encoding="utf-8")
    meta = {"name": name, "description": description, "license": license_, "source": origin, **(extra or {}),
            "pixels": {}}
    (folder / "emblem.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Emblem written: {folder}\nNext step: folder_icons.py --sketch {name}, then retouch the patterns.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Imports a free pictogram as an emblem.")
    ap.add_argument("source", choices=list(LICENSES) + ["file"])
    ap.add_argument("name", help="name of the pictogram in its set (or path of the SVG for 'file')")
    ap.add_argument("--emblem", required=True, help="name of the emblem to create")
    ap.add_argument("--size", type=int, help="variant size (Fluent: 16…48; Material: 20/24/40/48)")
    ap.add_argument("--style", help="variant: filled/regular (Fluent), outlined/rounded/sharp (Material)…")
    ap.add_argument("--filled", action="store_true", help="Material: filled version")
    ap.add_argument("--license", default="to be stated", help="license, for 'file'")
    ap.add_argument("--root", help="icons folder (default: the one paths.py finds)")
    ap.add_argument("--yes", action="store_true", help="download without asking first (otherwise prints the plan and exits 3)")
    a = ap.parse_args()
    folder = emblem_folder(a.emblem, a.root)
    if (folder / "emblem.json").exists():
        sys.exit(f"{folder} already exists: choose another emblem name.")
    if a.source == "file":
        path = Path(a.name)
        emblem_from_svg(path.read_text(encoding="utf-8"), a.emblem, a.root, f"Imported from {path.name}",
                        a.license, str(path))
        return
    url = url_for(a.source, a.name, a.size, a.style, a.filled)
    allowed = a.yes or paths.settings().get("downloads") == "allow"
    if not allowed:
        print(f"Plan: 1 file to download\n  from    {url}\n  to      {folder}\n  license {LICENSES[a.source]}")
        print("\nNothing downloaded. Ask the user for consent, then rerun the same command with --yes.")
        sys.exit(3)
    request = urllib.request.Request(url, headers={"User-Agent": "icon-creator"})
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            text = r.read().decode("utf-8")
    except Exception as e:  # noqa: BLE001
        sys.exit(f"Download failed ({e}): {url}\n"
                 "Check the name and the size (available sizes vary from one pictogram to another).")
    emblem_from_svg(text, a.emblem, a.root, f"{a.source}: {a.name}", LICENSES[a.source], url)


if __name__ == "__main__":
    main()
