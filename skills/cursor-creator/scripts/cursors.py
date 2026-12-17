"""Cursor sets for Windows, one per icon style, form and color variant: 17 roles, .cur and .ani
files from 32 to 128 px, and the install.inf of each set.

Use plan before build. Select --style obsidian --form modern --variant sky,
--theme PATH/Design/theme.json, --material FILE or --icons PATH. Repeat the selection for preview,
check and verify. Use --root DIR for set commands. Analyze reads an icon directory directly.
Output: <style>/cursors/<form>/ for the main accent, <style>/cursors/<form>-<variant>/ for the
others; <role>.cur|.ani (role = registry value name in lower case) and install.inf.
"""
import argparse
import json
import re
import struct
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cursor_files import cur_bytes, describe, read_cursor, write_ani, write_cur  # noqa: E402
from cursor_styles import ACCENTS, Look, looks, palette, svg  # noqa: E402
from profiles import collections, profile
from material_analysis import (DETAILS, METHODS, analyze, atlas_brief, load_material, save_material,
                               summary, texture_prompt, validate_material)
from material_renderer import material_look, surface_factory
from pattern_analysis import detect
from pattern_synthesis import adapt_palette
from periodic_geometry import adapt_surface
from pattern_geometry import EMPHASIS, validate_pattern
from cursor_engine import contrast_share, render, replace_file  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from roles import ANIMATED, FORMS, FRAMES, JIFFIES, ROLES, draw, file_name, hotspot_pixel  # noqa: E402

SIZES = (32, 48, 64, 96, 128)       # Windows' own cursors: the display-scale steps 100 to 400 %
PIXEL_NATIVE = (32, 48)             # pixel art: drawn at these, the others enlarged from 32
# .ani frames stop at 96 px: LoadImage refuses a frame of 32-128 px in BMP (136 KB), and decodes
# PNG entries with differences; above 96 px Windows enlarges the 96 px frame (its own stop at 64).
ANI_SIZES = (32, 48, 64, 96)
SOLID_HOTSPOT = ("Arrow", "Help", "AppStarting", "NWPen", "UpArrow", "Hand", "Pin", "Person")
CHUNK = 8               # sets rendered together (memory: about 100 MB of images)
VERIFY_CHUNK = 12       # sets decoded together (temporary files: about 160 MB)
BACKGROUNDS = {"white": (255, 255, 255), "beige": (226, 196, 176), "dark": (25, 25, 25)}


# ── series and sets ────────────────────────────────────────────────────────

def load_series(root: Path) -> dict:
    f = root / "_source" / "series.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def save_series(root: Path, series: dict) -> None:
    f = root / "_source" / "series.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    replace_file(f, (json.dumps(series, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def chosen(option: str | None, default: list, known, kind: str) -> list:
    names = (list(known) if option == "all" else [s.strip() for s in option.split(",")]) if option else default
    unknown = [s for s in names if s not in known]
    if unknown:
        sys.exit(f"Unknown {kind}(s): {', '.join(unknown)}. Choose among: {', '.join(known)}")
    return list(dict.fromkeys(names))


def series_styles(series: dict, option: str | None) -> list:
    presets = looks()
    names = series.get("styles") or [series.get("style", "fluent")]
    skipped = [n for n in names if n not in presets]
    if not option and skipped:
        print("No matching preset, use --icons for: " + ", ".join(skipped), file=sys.stderr)
    return chosen(option, [n for n in names if n in presets], presets, "style")


def series_forms(series: dict, option: str | None) -> list:
    return chosen(option, series.get("cursors", {}).get("forms", ["classic"]), FORMS, "form")


HEX = re.compile(r"#[0-9A-Fa-f]{6}")


def parse_variant(text: str) -> tuple:
    """(name, color) of a color variant: a name of ACCENTS, or name=#RRGGBB for a color of
    one's own (name in lower case, words joined by hyphens: corail=#FF7F50)."""
    text = text.strip()
    if text in ACCENTS:
        return text, ACCENTS[text]
    if "=" in text:
        name, color = (s.strip() for s in text.split("=", 1))
        if re.fullmatch(r"[a-z][a-z0-9-]*", name) and HEX.fullmatch(color):
            return name, color.upper()
    sys.exit(f"Unknown variant {text}: a name ({', '.join(ACCENTS)}) or name=#RRGGBB")


def main_accent(series: dict) -> tuple:
    """(name, color) of the series' main accent: a variant (default sky) or a bare #RRGGBB."""
    value = series.get("cursors", {}).get("accent", "sky")
    return ("custom", value.upper()) if HEX.fullmatch(value) else parse_variant(value)


def series_variants(series: dict, option: str | None) -> list:
    """[(name, color)] to make: the main accent and cursors.variants, or exactly the option's
    list (names, name=#RRGGBB, or all for every name of ACCENTS)."""
    main = main_accent(series)
    if option:
        texts = list(ACCENTS) if option == "all" else [t for t in option.split(",") if t.strip()]
        values = [main if t.strip() == main[0] else parse_variant(t) for t in texts]
    else:
        values = [main] + [parse_variant(t) for t in series.get("cursors", {}).get("variants", []) if t != main[0]]
    unique = {}
    for key, color in values:
        if unique.setdefault(key, color) != color or (key == main[0] and color != main[1]):
            raise ValueError(f"Conflicting colors for variant {key}")
    return list(unique.items())


def words(name: str) -> str:
    return " ".join(w.capitalize() for w in name.split("-"))


@dataclass
class CursorSet:
    style: str
    form: str
    variant: str        # accent name
    accent: str         # its color
    look: Look
    folder: Path
    scheme: str         # the name Windows shows in Mouse Properties


def scheme_name(style: str, form: str, variant: str, look: Look, main: str) -> str:
    """"Fluent Modern Light": style, form, then Light or Dark for a neutral body (plus the color
    of a variant other than the main accent), or the color for a body that takes the accent."""
    parts = [style.capitalize(), form.capitalize()]
    if look.tone == "accent":
        parts.append(words(variant))
    else:
        parts.append(look.tone.capitalize())
        if variant != main:
            parts.append(words(variant))
    return " ".join(parts)


def make_sets(root: Path, series: dict, styles: list, forms: list, variants: list) -> list:
    """variants: [(name, color)]; the main accent's sets go to <form>/, the others to <form>-<name>/."""
    main = main_accent(series)[0]
    out = []
    for variant, accent in variants:
        table = looks(accent)
        for style in styles:
            for form in forms:
                folder = root / style / "cursors" / (form if variant == main else f"{form}-{variant}")
                out.append(CursorSet(style, form, variant, accent, table[style], folder,
                                     scheme_name(style, form, variant, table[style], main)))
    return out


# ── install.inf ────────────────────────────────────────────────────────────

def inf_text(scheme: str) -> str:
    """The install.inf of a set, in the usual layout of cursor packs: right-click > Install copies
    the files to C:\\Windows\\Cursors\\<scheme> (administrator rights), registers the scheme
    (17 paths in the order of ROLES), writes it as the current one, and leaves in
    RunOnce\\Setup the command that opens Mouse Properties on the Pointers tab once the install is
    over: the scheme shows there selected, OK applies it."""
    files = [file_name(r) for r in ROLES]
    target = "%10%\\%CUR_DIR%\\"
    lines = [
        f'; Cursor scheme "{scheme}". Right-click > Install (administrator rights): Mouse Properties',
        "; then opens on the Pointers tab with the scheme selected; press OK to apply it.",
        "",
        "[Version]",
        'signature="$CHICAGO$"',
        "",
        "[DefaultInstall]",
        "CopyFiles = Scheme.Cur",
        "AddReg    = Scheme.Reg, Scheme.Current",
        "",
        "[DestinationDirs]",
        'Scheme.Cur = 10,"%CUR_DIR%"',
        "",
        "[Scheme.Reg]",
        'HKCU,"Control Panel\\Cursors\\Schemes","%SCHEME_NAME%",0x00020000,"'
        + ",".join(target + f for f in files) + '"',
        "",
        "[Scheme.Current]",
        'HKCU,"Control Panel\\Cursors",,0x00020000,"%SCHEME_NAME%"',
        'HKCU,"Control Panel\\Cursors","Scheme Source",0x00010001,1',
        *[f'HKCU,"Control Panel\\Cursors",{r},0x00020000,"{target}{file_name(r)}"' for r in ROLES],
        "; run once the install is over: Mouse Properties (main.cpl), tab 1 = Pointers",
        'HKLM,"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\RunOnce\\Setup","%SCHEME_NAME%",,'
        '"rundll32.exe shell32.dll,Control_RunDLL main.cpl @0,1"',
        "",
        "[Scheme.Cur]",
        *files,
        "",
        "[Strings]",
        f'CUR_DIR     = "Cursors\\{scheme}"',
        f'SCHEME_NAME = "{scheme}"',
    ]
    return "\r\n".join(lines) + "\r\n"


def write_inf(cs: CursorSet) -> None:
    replace_file(cs.folder / "install.inf", inf_text(cs.scheme).encode("ascii"))


# ── rendering ──────────────────────────────────────────────────────────────

def snap(im: Image.Image, colors: list) -> Image.Image:
    """Pixel art: alpha to 0 or 255, each opaque pixel to the nearest color of the look; a grey
    pixel (a blend of the fill and the outline) goes to the nearest grey of the look, never to a
    colored one (mid grey is nearer navy than black or white)."""
    rgb = [tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in colors]
    greys = [c for c in rgb if max(c) - min(c) < 24] or rgb
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    src, dst = im.load(), out.load()
    for y in range(im.height):
        for x in range(im.width):
            r, g, b, a = src[x, y]
            if a >= 128:
                pool = greys if max(r, g, b) - min(r, g, b) < 24 else rgb
                dst[x, y] = min(pool, key=lambda c: (c[0] - r) ** 2 + (c[1] - g) ** 2 + (c[2] - b) ** 2) + (255,)
    return out


def render_drawings(jobs: list, sizes=SIZES) -> dict:
    """jobs: [(key, look, drawing)] → {key: {size: RGBA image}}. A pixel-art look is drawn 4 times
    larger and sampled (whole pixels, no blend) at 32 and 48 px, then enlarged from 32 px."""
    surface = surface_factory(jobs)
    items = []
    for key, look, d in jobs:
        if look.pixel:
            items += [((key, n), 4 * n, svg(d, look, 4 * n)) for n in PIXEL_NATIVE]
        else:
            items += [((key, n), n, svg(d, look, n, surface(look, d, n), surface.ring(look, d, n))) for n in sizes]
    images = render(items)
    out = {}
    for key, look, d in jobs:
        imgs = {}
        for n in sizes:
            if look.pixel:
                m = n if n in PIXEL_NATIVE else 32
                base = snap(images[(key, m)].resize((m, m), Image.Resampling.NEAREST), palette(look))
                imgs[n] = base if n == m else base.resize((n, n), Image.Resampling.NEAREST)
            else:
                imgs[n] = images[(key, n)]
        out[key] = imgs
    return out


def build(sets: list) -> None:
    """Builds the sets CHUNK at a time: a set's images take about 12 MB in memory, and a whole
    series with its color variants would not fit."""
    for start in range(0, len(sets), CHUNK):
        print(f"Sets {start + 1}-{min(start + CHUNK, len(sets))} of {len(sets)}", flush=True)
        _build_chunk(sets[start:start + CHUNK])


def _build_chunk(sets: list) -> None:
    jobs, drawings = [], {}
    for i, cs in enumerate(sets):
        for role in ROLES:
            for frame in (range(FRAMES) if role in ANIMATED else [None]):
                d = draw(role, frame, cs.look.variant, cs.form)
                drawings[(i, role, frame)] = d
                jobs.append(((i, role, frame), cs.look, d))
    images = render_drawings(jobs)
    for i, cs in enumerate(sets):
        cs.folder.mkdir(parents=True, exist_ok=True)
        warnings = []
        for role in ROLES:
            frames = []
            for frame in (range(FRAMES) if role in ANIMATED else [None]):
                d, imgs = drawings[(i, role, frame)], images[(i, role, frame)]
                hots = {n: hotspot_pixel(d, n) for n in SIZES}
                if role in SOLID_HOTSPOT and frame in (None, 0) and imgs[32].getpixel(hots[32])[3] == 0:
                    warnings.append(f"{role}: transparent hotspot pixel {hots[32]} at 32 px")
                frames.append((imgs, hots))
            path = cs.folder / file_name(role)
            if role in ANIMATED:
                write_ani(path, [cur_bytes({n: im[n] for n in ANI_SIZES}, {n: h[n] for n in ANI_SIZES})
                                 for im, h in frames], JIFFIES, title=f"{cs.scheme} {role}")
            else:
                write_cur(path, *frames[0])
        if cs.look.material:
            save_material(cs.folder / "material.json", cs.look.material)
        write_inf(cs)
        print(f'"{cs.scheme}": {len(ROLES)} cursors and install.inf in {cs.folder}'
              + "".join(f"\n  warning: {w}" for w in warnings))


# ── sheets ─────────────────────────────────────────────────────────────────

def _font(size: int = 12):
    try:
        return ImageFont.truetype("segoeui.ttf", size)
    except OSError:
        return ImageFont.load_default()


def frames_of(path: Path) -> tuple:
    """[{size: image}] per frame (one frame for a .cur), and [{size: hotspot}] alongside."""
    c = read_cursor(path)
    groups = c["frames"] if c["kind"] == "ani" else [c["entries"]]
    return ([{e["size"]: e["image"] for e in g} for g in groups],
            [{e["size"]: e["hotspot"] for e in g} for g in groups])


def grid(rows: list, out: Path, zoom: int = 2) -> None:
    """rows: [(label, [32 px image per role])] on the beige wallpaper and on the dark theme."""
    cell, gap = 32 * zoom + 8, 16
    font = _font(13)
    label = max(150, 20 + max(font.getbbox(name)[2] for name, _ in rows))
    half = len(ROLES) * cell + gap
    sheet = Image.new("RGB", (label + 2 * half, 34 + len(rows) * cell), "#FFFFFF")
    dr = ImageDraw.Draw(sheet)
    for b, bg in enumerate(("#E2C4B0", "#191919")):
        x0 = label + b * half
        dr.rectangle([x0, 0, x0 + len(ROLES) * cell, sheet.height], fill=bg)
        for i, role in enumerate(ROLES):
            dr.text((x0 + i * cell + 4, 8), role[:9], fill="#5A4A40" if b == 0 else "#A0A0A0", font=_font(11))
    for r, (name, ims) in enumerate(rows):
        y = 34 + r * cell
        dr.text((8, y + cell // 2 - 8), name, fill="#333333", font=_font(13))
        for i, im in enumerate(ims):
            big = im.resize((32 * zoom, 32 * zoom), Image.Resampling.NEAREST)
            for b in range(2):
                sheet.paste(big, (label + b * half + i * cell + 4, y + 4), big)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print(out)


def board(root: Path, sets: list) -> None:
    """Every role of the given sets (one form and variant) at 32 px, read back from the files;
    prints the contrast of each set's arrow."""
    rows = []
    print("| Set | white | beige | dark |\n|---|---|---|---|")
    for cs in sets:
        ims = [frames_of(cs.folder / file_name(r))[0][0][32] for r in ROLES]
        print(f"| {cs.scheme} | " + " | ".join(f"{contrast_share(ims[0], bg):.0%}" for bg in BACKGROUNDS.values()) + " |")
        rows.append((cs.scheme, ims))
    grid(rows, root / "_source" / "cursors" / sets[0].folder.name / "board.png")


def forms_sheet(root: Path, styles: list, accent: str) -> None:
    """Every form of the given looks at 32 px, rendered directly into one preview image,
    _source/cursors/forms-<styles>.png (no cursor file written)."""
    all_looks = looks(accent)
    jobs = [((style, form, role), all_looks[style], draw(role, 0 if role in ANIMATED else None,
                                                          all_looks[style].variant, form))
            for style in styles for form in FORMS for role in ROLES]
    images = render_drawings(jobs, sizes=(32,))
    rows = [(f"{style} {form}" if len(styles) > 1 else form,
             [images[(style, form, role)][32] for role in ROLES]) for style in styles for form in FORMS]
    grid(rows, root / "_source" / "cursors" / f"forms-{'-'.join(styles) if len(styles) < 4 else 'all'}.png")


def style_sheet(root: Path, cs: CursorSet) -> None:
    """One set: each role at 32 px (three times larger, hotspot boxed in red) then 48 to 128 px,
    on beige and on dark; every other frame of the animated roles below."""
    zoom = 3
    row_h, label = max(32 * zoom, SIZES[-1]) + 12, 96
    half = 32 * zoom + sum(SIZES[1:]) + 12 * len(SIZES) + 8
    anim_h = 2 * 2 * (32 * 2 + 12)
    sheet = Image.new("RGB", (label + 2 * half, len(ROLES) * row_h + anim_h + 16), "#FFFFFF")
    dr = ImageDraw.Draw(sheet)
    for b, bg in enumerate(("#E2C4B0", "#191919")):
        dr.rectangle([label + b * half, 0, label + (b + 1) * half - 8, sheet.height], fill=bg)
    for r, role in enumerate(ROLES):
        y = r * row_h + 6
        dr.text((8, y + row_h // 2 - 10), role, fill="#333333", font=_font(13))
        frames, hots = frames_of(cs.folder / file_name(role))
        for b in range(2):
            x = label + b * half + 6
            big = frames[0][32].resize((32 * zoom, 32 * zoom), Image.Resampling.NEAREST)
            sheet.paste(big, (x, y), big)
            hx, hy = hots[0][32]
            dr.rectangle([x + hx * zoom, y + hy * zoom, x + hx * zoom + zoom - 1, y + hy * zoom + zoom - 1], outline="#FF2020")
            x += 32 * zoom + 12
            for n in SIZES[1:]:
                im = frames[0].get(n)       # .ani frames stop at 96 px
                if im:
                    sheet.paste(im, (x, y + (row_h - 12 - n) // 2 if n < row_h - 12 else y), im)
                x += n + 12
    y = len(ROLES) * row_h + 10
    for role in ANIMATED:
        frames, _ = frames_of(cs.folder / file_name(role))
        shown = frames[::2]
        for line in (shown[:len(shown) // 2], shown[len(shown) // 2:]):
            for b in range(2):
                x = label + b * half + 6
                for fr in line[:len(line) // 2] if b == 0 else line[len(line) // 2:]:
                    im = fr[32].resize((64, 64), Image.Resampling.NEAREST)
                    sheet.paste(im, (x, y), im)
                    x += 64 + 8
            dr.text((8, y + 24), role, fill="#333333", font=_font(13))
            y += 64 + 12
    out = root / "_source" / "cursors" / cs.folder.name / f"{cs.style}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print(out)


# ── verification ───────────────────────────────────────────────────────────

def verify(sets: list) -> bool:
    """Decodes every cursor with Windows (verify_cursors.ps1) and compares each size and frame,
    pixel for pixel, and each hotspot, with what the file holds; VERIFY_CHUNK sets at a time, the
    decoded frames of a set taking about 13 MB of temporary files."""
    files = [cs.folder / file_name(r) for cs in sets for r in ROLES]
    missing = [str(p) for p in files if not p.exists()]
    if missing:
        sys.exit("Missing (build first): " + ", ".join(missing[:5]))
    problems = []
    step = VERIFY_CHUNK * len(ROLES)
    for start in range(0, len(files), step):
        problems += _verify_files(files[start:start + step])
    for p in problems[:20]:
        print(p)
    if not problems:
        print(f"Windows reads every size, hotspot and frame exactly ({len(files)} cursors, {len(sets)} set(s)).")
    return not problems


def _verify_files(files: list) -> list:
    problems = []
    with tempfile.TemporaryDirectory() as tmp:
        lst = Path(tmp, "list.txt")
        lst.write_text("\n".join(str(p.resolve()) for p in files), encoding="utf-8")
        run = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                              str(HERE / "verify_cursors.ps1"), "-List", str(lst), "-OutDir", tmp,
                              "-Sizes", ",".join(map(str, SIZES))], capture_output=True, text=True)
        if run.returncode:
            sys.exit(run.stderr or run.stdout)
        decoded = {}
        for ln in run.stdout.strip().splitlines():
            i, n, w, h, hx, hy, steps, jif = map(int, ln.split())
            decoded[(i, n)] = (w, h, hx, hy, steps, jif)
        for i, path in enumerate(files):
            c = read_cursor(path)
            frames, hots = frames_of(path)
            for n in SIZES:
                w, h, hx, hy, steps, jif = decoded[(i, n)]
                where = f"{path.parent.parent.parent.name}/{path.parent.name}/{path.name} {n} px"
                if (w, h) != (n, n):
                    problems.append(f"{where}: Windows reads {w}x{h}")
                if n not in frames[0]:      # a size the file does not hold: Windows enlarges the largest
                    continue
                if (hx, hy) != hots[0][n]:
                    problems.append(f"{where}: Windows reads the hotspot {hx},{hy}, the file has {hots[0][n]}")
                want_steps = len(frames) if c["kind"] == "ani" else 1
                if steps != want_steps or (c["kind"] == "ani" and jif != c["jiffies"]):
                    problems.append(f"{where}: Windows reads {steps} steps at {jif} jiffies")
                for k in range(min(steps, len(frames))):
                    raw = Path(tmp, str(i), f"{n}-{k}.raw").read_bytes()
                    got = Image.frombytes("RGBA", (w, h), raw, "raw", "BGRA")
                    if got.tobytes() != frames[k][n].tobytes():
                        problems.append(f"{where} frame {k}: pixels differ")
                        break
    return problems


# ── command line ───────────────────────────────────────────────────────────

def validate(cs: CursorSet) -> None:
    """Check all encoded frames against the requested role geometry, without Win32."""
    if cs.look.material and load_material(cs.folder / "material.json") != cs.look.material:
        raise ValueError(f"Material differs from {cs.folder}. Use the saved --material or rebuild.")
    for role in ROLES:
        path = cs.folder / file_name(role)
        try:
            cursor = read_cursor(path)
            moving = role in ANIMATED
            if moving:
                if (cursor["kind"] != "ani" or cursor["steps"] != FRAMES or
                        cursor["frame_count"] != FRAMES or cursor["jiffies"] != JIFFIES or
                        cursor["flags"] != 1 or cursor["rates"] is not None or cursor["sequence"] is not None):
                    raise ValueError("unexpected animation or timing")
                groups = cursor["frames"]
            else:
                if cursor["kind"] != "cur":
                    raise ValueError("expected a static cursor")
                groups = [cursor["entries"]]
            sizes = ANI_SIZES if moving else SIZES
            for i, entries in enumerate(groups):
                if tuple(e["size"] for e in entries) != sizes:
                    raise ValueError(f"unexpected sizes at frame {i}")
                drawing = draw(role, i if moving else None, cs.look.variant, cs.form)
                for entry in entries:
                    n, im = entry["size"], entry["image"]
                    if entry["hotspot"] != hotspot_pixel(drawing, n):
                        raise ValueError(f"incorrect hotspot at frame {i}, {n}px")
                    if im is None or im.size != (n, n) or not im.getbbox():
                        raise ValueError(f"empty or invalid image at frame {i}, {n}px")
        except (ValueError, OSError, struct.error) as error:
            raise ValueError(f"{path}: {error}") from error
    if (cs.folder / "install.inf").read_bytes() != inf_text(cs.scheme).encode("ascii"):
        raise ValueError(f"Unexpected install.inf in {cs.folder}")


def incomplete(cs: CursorSet) -> bool:
    try:
        validate(cs)
        return False
    except (OSError, ValueError):
        return True


def material_args(parser):
    parser.add_argument("--motifs", help="auto, none, extract or a pattern JSON file")
    parser.add_argument("--ornament", choices=EMPHASIS, help="geometric motif density")
    parser.add_argument("--method", choices=METHODS, help="auto selects hybrid when clean samples exist")
    parser.add_argument("--detail", choices=DETAILS, help="surface complexity (default balanced)")
    parser.add_argument("--texture", type=Path, help="optional opaque texture or 2x2 material atlas")
    parser.add_argument("--atlas", action="store_true", help="split --texture into four equal panels")


def resolve_material(a):
    material = resolve_surface(a)
    if material is None:
        if a.motifs or a.ornament:
            raise ValueError("Motifs require an icon material or --material")
        return None
    source = a.motifs or ("auto" if a.icons else None)
    if source == "none":
        material.pop("motifs", None)
        material.pop("ornament", None)
    elif source in ("auto", "extract"):
        if not a.icons:
            raise ValueError("Use --icons for pattern detection or attach a saved motif file")
        layers, evidence = detect(a.icons, source == "extract")
        if layers:
            material["motifs"] = layers
            if evidence.get("selection") == "graph":
                adapt_palette(material, evidence["graph"])
            elif evidence.get("selection") == "pointLattice":
                adapt_surface(material, evidence["lattice"])
        elif source == "extract":
            raise ValueError("No recurring internal contours found")
    elif source:
        spec = json.loads(Path(source).read_text(encoding="utf-8-sig"))
        material.update(validate_pattern(spec))
    if "motifs" in material:
        material["ornament"] = a.ornament or material.get("ornament", "balanced")
    elif a.ornament:
        raise ValueError("No motifs to adjust. Supply a pattern JSON file.")
    return validate_material(material)


def resolve_surface(a):
    if a.atlas and not a.texture:
        raise ValueError("--atlas requires --texture")
    if a.material:
        if a.method or a.texture:
            raise ValueError("A saved material already contains its method and tiles")
        m = load_material(a.material)
        m["detail"] = a.detail or m["detail"]
        m["body"] = a.body or m["body"]
        return m
    if not a.icons:
        if a.method or a.texture or a.detail:
            raise ValueError("Material options require --icons or --material")
        return None
    if a.method == "palette":
        if a.texture or a.detail or a.cmd == "analyze":
            raise ValueError("Palette mode has no material or texture settings")
        return None
    return validate_material(analyze(a.icons, a.method or "auto", a.detail or "balanced",
                                     a.texture, 2 if a.atlas else 1, a.body or "dark"))


def select_sets(a, root, series):
    material = resolve_material(a)
    if a.icons or a.theme or material:
        if a.variant or getattr(a, "accent", None):
            raise ValueError("A profile supplies its own accent. Omit --variant and --accent.")
        if a.mode and not a.theme:
            raise ValueError("--mode requires --theme")
        if material:
            style, look = material["name"], material_look(material)
            key = material["method"] + "-" + material["body"]
            if material["detail"] != "balanced":
                key += "-" + material["detail"]
            if material["textureSource"] == "external" and material["method"] != "texture":
                key += "-external"
            if material.get("motifs"):
                key += "-pattern"
                if material["ornament"] != "balanced":
                    key += "-" + material["ornament"]
        else:
            style, key, look = profile(a.icons, a.theme, a.mode, a.body)
        return [CursorSet(style, form, key, look.accent, look,
                          root / style / "cursors" / f"{form}-{key}",
                          f"{words(style)} {form.capitalize()} {words(key)}")
                for form in chosen(a.form, ["modern"], FORMS, "form")]
    if a.body or a.mode:
        raise ValueError("--body requires --theme or --icons. --mode requires --theme.")
    styles = series_styles(series, a.style)
    forms = series_forms(series, a.form)
    variants = series_variants(series, a.variant)
    if a.cmd in ("sheet", "board"):
        if (a.form and len(forms) > 1) or (a.variant and len(variants) > 1):
            raise ValueError("Choose one form and one variant or use preview")
        forms, variants = forms[:1], variants[:1]
    return make_sets(root, series, styles, forms, variants)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def command(name, help_text):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--root", type=Path, default=Path.cwd(), help="collection or output root")
        return p

    patterns = sub.add_parser("patterns", help="find aligned or irregular motifs or extract a shared contour stencil")
    patterns.add_argument("--icons", required=True, type=Path)
    patterns.add_argument("--extract", action="store_true")
    patterns.add_argument("--output", type=Path, help="new pattern JSON file")
    analysis = sub.add_parser("analyze", help="inspect and optionally save a portable surface profile")
    analysis.add_argument("--icons", required=True, type=Path)
    analysis.add_argument("--body", choices=("dark", "light"))
    analysis.add_argument("--output", type=Path, help="write the reusable material JSON here")
    analysis.add_argument("--prompt", action="store_true", help="emit an optional texture atlas prompt")
    analysis.add_argument("--route", type=Path, help="single square API route JSON for an offline brief")
    analysis.add_argument("--brief", type=Path, help="new session brief JSON, no submission")
    analysis.set_defaults(material=None)
    material_args(analysis)
    catalog = command("styles", "list presets, collections, forms and accents")
    catalog.add_argument("--json", action="store_true")
    command("inspect", "describe individual .cur and .ani files").add_argument("files", nargs="+")
    command("forms", "compare preset forms in a PNG").add_argument("--style")
    for cmd, help_text in (
        ("plan", "show selected sets without writing files"),
        ("build", "create 17 cursors and install.inf per set"),
        ("preview", "compare built sets in a self-contained HTML gallery"),
        ("sheet", "make a detailed PNG for one set"),
        ("board", "compare built sets in a PNG"),
        ("check", "validate built sets offline"),
        ("verify", "check sets and compare with Windows decoding"),
        ("inf", "regenerate installers for existing sets"),
    ):
        p = command(cmd, help_text)
        source = p.add_mutually_exclusive_group()
        if cmd == "sheet":
            source.add_argument("style", nargs="?", help="preset")
        else:
            source.add_argument("--style", help="comma-separated presets or all")
        source.add_argument("--icons", type=Path, help="sample a local icon collection")
        source.add_argument("--theme", type=Path, help="read a theme-designer theme.json")
        source.add_argument("--material", type=Path, help="use a self-contained material.json")
        material_args(p)
        p.add_argument("--mode", choices=("dark", "light"), help="theme variant")
        p.add_argument("--body", choices=("dark", "light"), help="profile pointer fill")
        p.add_argument("--form", help="comma-separated forms or all")
        p.add_argument("--variant", help="preset accents, e.g. sky,coral=#FF7F50 or all")
        if cmd in ("plan", "build"):
            p.add_argument("--accent", help="change the series main accent on successful build")
            p.add_argument("--missing", action="store_true", help="only incomplete or damaged sets")
        if cmd == "plan":
            p.add_argument("--json", action="store_true")
        if cmd == "preview":
            p.add_argument("--output", type=Path)
            p.add_argument("--references", type=Path, help="embed source thumbnails and motif studies")
            source.add_argument("--folders", nargs="+", type=Path, help="compare explicit built set directories")
    a = ap.parse_args()
    if a.cmd == "patterns":
        layers, evidence = detect(a.icons, a.extract)
        print(json.dumps(dict(evidence=evidence, motifs=layers), indent=2))
        if a.output:
            if a.output.suffix.lower() != ".json" or a.output.exists():
                ap.error("Choose a new JSON path for the motif file")
            if not layers:
                ap.error("No recurring geometry found. Review the references or try --extract.")
            data = validate_pattern(dict(motifs=layers, ornament="balanced"))
            replace_file(a.output, (json.dumps(data, indent=2) + "\n").encode())
        return
    if a.cmd == "analyze":
        m = resolve_material(a)
        if bool(a.route) != bool(a.brief):
            ap.error("Use --route and --brief together")
        if a.brief:
            if a.output and a.output.resolve() == a.brief.resolve():
                ap.error("Choose different material and brief paths")
            atlas_brief(m, a.route, a.brief)
        if a.output:
            save_material(a.output, m)
        print(texture_prompt(m) if a.prompt else json.dumps(summary(m), indent=2))
        return
    if a.cmd == "inspect":
        for path in a.files:
            print(describe(Path(path)))
        return
    root = a.root.resolve()
    if a.cmd == "preview" and a.folders:
        if a.variant or a.form or a.body or a.mode or a.detail or a.method or a.texture or a.atlas or a.motifs or a.ornament:
            ap.error("--folders takes complete set paths, omit the selection options")
        from gallery import gallery
        gallery(a.folders, a.output or root / "_source" / "cursors" / "index.html", a.references)
        return
    series = load_series(root)
    if a.cmd == "styles":
        available = looks()
        active = {name: "preset" if name in available else "sample" for name in collections(root)}
        if a.json:
            print(json.dumps(dict(collections=active, presets=list(available), forms=list(FORMS),
                                  accents=ACCENTS, main=main_accent(series)[0]), indent=2))
            return
        for name, method in active.items():
            print(f"collection {name:20} {method}")
        for name, look in available.items():
            print(f"preset   {name:10} {look.tone:6} {look.note}")
        for name, note in FORMS.items():
            print(f"form     {name:10} {note}")
        print("variants " + ", ".join(f"{k} {v}" for k, v in ACCENTS.items()) + f" (main: {main_accent(series)[0]})")
        return
    if a.cmd == "forms":
        forms_sheet(root, chosen(a.style, [series.get("style", "fluent")], looks(), "style"), main_accent(series)[1])
        return
    if getattr(a, "accent", None):
        series.setdefault("cursors", {})["accent"] = a.accent.upper() if HEX.fullmatch(a.accent) else a.accent
        main_accent(series)
        if a.missing or a.variant:
            raise ValueError("--accent updates series defaults. Omit --missing and --variant.")
    sets = select_sets(a, root, series)
    if not sets:
        raise ValueError("Empty selection. Choose a preset, --icons or --theme.")
    if any(not cs.folder.resolve().is_relative_to(root) for cs in sets):
        raise ValueError("Output folder resolves outside the selected root")
    if getattr(a, "missing", False):
        sets = [cs for cs in sets if incomplete(cs)]
    if a.cmd == "plan":
        rows = [dict(scheme=cs.scheme, style=cs.style, form=cs.form, variant=cs.variant,
                     accent=cs.accent, body=cs.look.body, outline=cs.look.line, folder=str(cs.folder),
                     material=summary(cs.look.material) if cs.look.material else None)
                for cs in sets]
        if a.json:
            print(json.dumps(dict(count=len(rows), sets=rows), indent=2))
        else:
            for r in rows:
                print("{scheme} | {accent} | {folder}".format(**r))
                if r["material"]:
                    m = r["material"]
                    finish = f"{len(m['motifs'])} motifs" if m.get("motifs") else m["structure"]["pattern"]
                    print(f"  {m['method']} / {finish} / {m['tileCount']} texture(s)")
            print(f"{len(rows)} set(s), {len(rows) * len(ROLES)} cursors")
    elif a.cmd == "build":
        build(sets)
        for cs in sets:
            validate(cs)
        if a.accent:
            save_series(root, series)
        print(f"Checked {len(sets)} set(s).")
    elif a.cmd == "inf":
        for cs in sets:
            if all((cs.folder / file_name(r)).is_file() for r in ROLES):
                write_inf(cs)
            else:
                print(f"skipped {cs.folder}: not built")
    else:
        for cs in sets:
            validate(cs)
        if a.cmd == "sheet":
            if len(sets) != 1:
                raise ValueError("Choose one set for sheet")
            style_sheet(root, sets[0])
        elif a.cmd == "board":
            board(root, sets)
        elif a.cmd == "preview":
            from gallery import gallery
            gallery([cs.folder for cs in sets], a.output or root / "_source" / "cursors" / "index.html", a.references)
        elif a.cmd == "verify":
            sys.exit(0 if verify(sets) else 1)
        else:
            print(f"Checked {len(sets)} set(s), {len(sets) * len(ROLES)} cursors.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, struct.error) as error:
        sys.exit(f"Cursor error: {error}")
