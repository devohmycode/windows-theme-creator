"""3D emblems rendered by Blender for a style that sets them on its tile (captiva3d), and whole
objects carrying the emblem (Eclat and Material Lab).

Eclat and Material Lab scenes render automatically during builds and previews. To pre-render:
    python emblem_3d.py render calibre [--force] [--only Name,Name] [--root <icons folder>]
    python emblem_3d.py render tide --effect eclat --reflections 0.7 --only Music
See references/material-lab.md and references/eclat.md for the two model families.
The following instructions concern the earlier 3D styles.

For every drawn icon of the style (not one of its imported originals), the emblem's master is split
into its silhouette and its details, and Blender renders it once per color: the silhouette in white
plastic, the details as raised inlays of glossy plastic in a deep tone of the icon's color, unless
the emblem's emblem.json says otherwise:
    "materials": {"shape": "plastic" | "accent" | "metal" | "glass" | "#RRGGBB", "details": ...}
Renders go to _source/blender/<emblem>-<RRGGBB>.png (512 px, the emblem filling 2/2.3 of it).
Emblems drawn with strokes are skipped (Blender's SVG import gives a stroke no thickness): the
style keeps their flat emblem.

Usage:
    python emblem_3d.py render captiva3d [--force] [--only Name,Name] [--root <icons folder>]
                                                     only missing renders unless --force
    python emblem_3d.py render coin3d                white plastic, the details cut through it
                                                     instead of inlaid: _source/blender/coin/
Blender: the BLENDER environment variable, else the newest C:/Program Files/Blender Foundation/*.
"""
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import paths  # noqa: E402
from engine import tone  # noqa: E402

NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)
ROOT = paths.root()
OUT = ROOT / "_source" / "blender"


def accent_of(color: str) -> str:
    return tone(color, L=0.50, chroma=1.2)


# styles whose renders use another view of the emblem, in their own folder
VIEWS = {"coin3d": "coin"}


def render_path(emblem: str, color: str, view: str | None = None) -> Path:
    return (OUT / view if view else OUT) / f"{emblem}-{color.lstrip('#').upper()}.png"


def emblem_dir(name: str) -> Path:
    for base in (ROOT / "_source" / "emblems", HERE.parent / "assets" / "emblems"):
        if (base / name / "master.svg").exists():
            return base / name
    raise FileNotFoundError(name)


def uses_stroke(svg_text: str) -> bool:
    return bool(re.search(r'stroke(-width)?\s*[=:]\s*"?(?!none)', svg_text.replace("stroke-linejoin", "").replace("stroke-linecap", "")))


def split(name: str) -> tuple:
    """(shape.svg, details.svg or None) for Blender, from the emblem's master."""
    root = ET.parse(emblem_dir(name) / "master.svg").getroot()
    out = []
    for part in ("shape", "details"):
        svg = ET.Element(f"{{{NS}}}svg", {"viewBox": root.get("viewBox")})
        count = 0
        for g in root.iter(f"{{{NS}}}g"):
            if g.get("id") == part:
                g.set("fill", "#000000")
                svg.append(g)
                count += len(list(g))
        path = OUT / "svg" / name / f"{part}.svg"
        path.parent.mkdir(parents=True, exist_ok=True)
        ET.ElementTree(svg).write(path, xml_declaration=True, encoding="utf-8")
        out.append(path if count else None)
    return out[0], out[1]


def blender_exe() -> str:
    if os.environ.get("BLENDER"):
        return os.environ["BLENDER"]
    found = sorted(Path("C:/Program Files/Blender Foundation").glob("Blender*/blender.exe"),
                   key=lambda p: [int(x) for x in re.findall(r"\d+", p.parent.name)] or [0])
    if not found:
        sys.exit("Blender not found: install it (doctor.ps1 -Feature 3d) or set BLENDER to blender.exe")
    return str(found[-1])


def main() -> None:
    global ROOT, OUT
    if len(sys.argv) < 3 or sys.argv[1] != "render":
        sys.exit(__doc__)
    import argparse
    import eclat

    parser = argparse.ArgumentParser(prog="emblem_3d.py render", allow_abbrev=False)
    parser.add_argument("style")
    parser.add_argument("--root")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--only", help="comma-separated icon names")
    eclat.add_arguments(parser)
    args = parser.parse_args(sys.argv[2:])
    overrides = eclat.arguments(args, parser)
    style, force = args.style, args.force
    if args.root:
        ROOT = paths.set_root(paths.resolve_root(args.root))
        OUT = ROOT / "_source" / "blender"
    view = VIEWS.get(style)
    only = set(args.only.split(",")) if args.only else None
    series = json.loads((ROOT / "_source" / "series.json").read_text(encoding="utf-8"))
    import styles_material_lab as materials
    import styles_vitrail3d as glass
    if style in eclat.STYLES or style in materials.STYLES:
        selected = [(style, n, e) for n, e in series["icons"].items() if not only or n in only]
        if not selected:
            sys.exit("No matching icons in the series")
        renderer = glass if style in eclat.STYLES else materials
        with eclat.controls(**overrides):
            rendered = renderer.prepare(ROOT, selected, series.get("imports", {}), force)
        cache = OUT / style if style in eclat.STYLES else OUT / "materials" / style
        print(f"{style}: {len(rendered)} objects ready in {cache}")
        return
    if style not in VIEWS and style != "captiva3d":
        parser.error(f"Unsupported Blender style: {style}")
    originals = series.get("imports", {}).get(style, {}).get("icons", {})
    jobs, skipped, have = [], [], 0
    seen = set()
    for name, entry in series["icons"].items():
        if name in originals or (only and name not in only):
            continue
        emblem, color = entry["emblem"], entry["color"]
        out = render_path(emblem, color, view)
        if (emblem, color) in seen:
            continue
        seen.add((emblem, color))
        master = (emblem_dir(emblem) / "master.svg").read_text(encoding="utf-8")
        if uses_stroke(master):
            skipped.append(emblem)
            continue
        if out.exists() and not force:
            have += 1
            continue
        meta_file = emblem_dir(emblem) / "emblem.json"
        mats = json.loads(meta_file.read_text(encoding="utf-8")).get("materials", {}) if meta_file.exists() else {}
        shape, details = split(emblem)
        job = {"shape": str(shape), "details": str(details) if details else None, "out": str(out),
               "size": 512, "accent": accent_of(color),
               "shape_mat": mats.get("shape", "plastic"), "details_mat": mats.get("details", "accent")}
        if view == "coin":   # white plastic with its details cut through, the coin showing in them
            job.update(details_mode="cut")
        jobs.append(job)
    print(f"{len(jobs)} to render, {have} already rendered, {len(set(skipped))} emblems drawn with strokes "
          f"kept flat: {', '.join(sorted(set(skipped)))}")
    if not jobs:
        return
    (OUT / view if view else OUT).mkdir(parents=True, exist_ok=True)
    if not run_jobs(jobs, OUT / "jobs.json"):
        sys.exit(1)


def run_jobs(jobs: list, job_file: Path, script: str = "blender_emblems.py") -> bool:
    """Renders the jobs in one Blender run of `script` and reports each one; False if any failed or went
    unreported. Blender prints an operator's error without ending its line (an SVG it cannot
    read), so a job's DONE or FAILED marker is looked for anywhere in the output, not only at the
    start of a line, and a job with no marker at all counts as failed."""
    job_file.write_text(json.dumps(jobs, indent=1), encoding="utf-8")
    proc = subprocess.run([blender_exe(), "-b", "--factory-startup", "--python", str(HERE / script),
                           "--", str(job_file)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    text = proc.stdout.replace("DONE ", "\nDONE ").replace("FAILED ", "\nFAILED ")
    lines = text.splitlines()
    done, failed = [], {}
    for job in jobs:
        out = job["out"]
        if any(l.startswith(f"DONE {out}") for l in lines):
            done.append(out)
            continue
        why = next((l[len(f"FAILED {out}"):].strip() for l in lines if l.startswith(f"FAILED {out}")),
                   "no report from Blender")
        failed[out] = why
    print(f"rendered {len(done)}, failed {len(failed)}")
    for out, why in failed.items():
        print(f"  {Path(out).name}: {why[-400:]}")
    if failed and (proc.returncode or not done):
        print(proc.stderr[-2000:])
    return not failed


if __name__ == "__main__":
    main()
