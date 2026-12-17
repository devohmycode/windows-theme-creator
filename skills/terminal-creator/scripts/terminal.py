"""Design paired Windows Terminal schemes and manage PowerShell and Oh My Posh prompts."""
import argparse
import colorsys
import copy
import html
import json
from pathlib import Path
import re
import tempfile
import posh


NAMES = ("black", "red", "green", "yellow", "blue", "purple", "cyan", "white")
MODES = ("dark", "light")


def key(base, bright):
    return "bright"+base.capitalize() if bright else base


def rgb(color):
    if not isinstance(color, str) or not re.fullmatch("#[0-9a-fA-F]{6}", color):
        raise ValueError("Colors must use #RRGGBB")
    return tuple(int(color[i:i+2],16)/255 for i in (1,3,5))


def color(values):
    return "#" + "".join(f"{round(255*v):02X}" for v in values)


def blend(a, b, strength):
    return color(x+(y-x)*strength for x,y in zip(rgb(a),rgb(b)))


def luminance(value):
    def linear(channel):
        return channel/12.92 if channel <= .04045 else ((channel+.055)/1.055)**2.4
    return sum(k*linear(c) for k,c in zip((.2126,.7152,.0722),rgb(value)))


def ratio(a,b):
    x,y = sorted([luminance(a),luminance(b)])
    return (y+.05)/(x+.05)


def readable(ink, paper, minimum=4.5):
    end = max(("#FFFFFF","#000000"), key=lambda c: ratio(c,paper))
    for k in range(101):
        test = blend(ink,end,k/100)
        if ratio(test,paper) >= minimum:
            return test
    raise ValueError("Unreachable contrast")


def scheme(name, mode, variant):
    dark = mode == "dark"
    bg = variant["canvas"]
    if max(ratio(bg, c) for c in ("#FFFFFF", "#000000")) < 7:
        bg = readable(bg, "#FFFFFF" if dark else "#000000", 7)
    fg = readable(variant["text"], bg, 7)
    cursor = readable(variant["accent"], bg)
    selection = next(blend(bg, cursor, i/100) for i in range(38,0,-1)
                     if ratio(fg, blend(bg,cursor,i/100)) >= 4.5)
    result = dict(name=f"{name} {mode.title()}", background=bg, foreground=fg,
                  cursorColor=cursor, selectionBackground=selection)
    # Keep ANSI hues recognizable even when the design itself is monochrome.
    for bright in (False, True):
        for base,hue in zip(NAMES,(0,355,142,43,216,289,185,0)):
            if base in ("black","white"):
                light = (.48 if base == "black" else .84) + (.12 if bright else 0)
                if not dark:
                    light = (.04 if base == "black" else .32) + (.10 if bright else 0)
                value = color([light]*3)
            else:
                light = (.77 if bright else .62) if dark else (.40 if bright else .29)
                value = color(colorsys.hls_to_rgb(hue/360, light, .76 if bright else .61))
            value = readable(blend(value,cursor,.11), bg, 3.2)
            if bright and value == result[base]:
                value = readable(blend(value,fg,.24),bg,3.2)
            result[key(base,bright)] = value
    return result


def profile(path, name, accent):
    if path:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    else:
        data = dict(name="Studio",preferred="dark",variants={
            "dark":dict(canvas="#121922",text="#EDF2FA",accent="#88C2FF"),
            "light":dict(canvas="#F3F6FB",text="#121922",accent="#18599A")})
    name = name or data["name"]
    if not isinstance(name,str) or not name.strip() or len(name)>72 or not name.isprintable():
        raise ValueError("Choose a plain terminal name")
    preferred = data.get("preferred","dark")
    if preferred not in MODES:
        raise ValueError("Choose light or dark")
    schemes = {}
    for mode in MODES:
        variant = dict(data["variants"][mode])
        if accent:
            variant["accent"] = accent
        schemes[mode] = scheme(name.strip(),mode,variant)
    return schemes, preferred


def prompt(s):
    # No user text or paths are interpolated into executable code.
    r,g,b = [round(x*255) for x in rgb(s["cursorColor"])]
    return """# Dot-source in a disposable session to preview. No profile is written.
function prompt {
    $ok = $?
    $here = $ExecutionContext.SessionState.Path.CurrentLocation.Path
    $mark = if ($ok) { '>' } else { '!' }
    $hue = if ($ok) { 'R;G;B' } else { '232;89;95' }
    if ($Host.UI.SupportsVirtualTerminal -and $env:TERM -ne 'dumb' -and -not $env:NO_COLOR) {
        $esc = [char]27
        return "$here $esc[38;2;$($hue)m$mark$esc[0m "
    }
    return "$here $mark "
}
""".replace("R;G;B",f"{r};{g};{b}")


def posh_theme(s, options):
    return posh.theme(s, options, readable, blend)


def preview(schemes, preferred, options=None):
    panels = []
    for mode in (preferred, next(m for m in MODES if m != preferred)):
        s = schemes[mode]
        lines = []
        for bright in (False,True):
            swatches = "".join(f'<span style="color:{s[key(k,bright)]}"><i></i>{k}</span>' for k in NAMES)
            lines.append(f'<h3>{"Bright" if bright else "Normal"}</h3><div class="row">{swatches}</div>')
        example = (posh.sample(posh_theme(s, options), options["glyphs"] == "nerd") if options else
                   f"""<div>PS ~ <b style="color:{s['cursorColor']}">&gt;</b> Get-ChildItem .\\Themes</div>""")
        panels.append(f"""<section id="{mode}" style="color:{s['foreground']};background:{s['background']}">
<div class="bar"><strong>{html.escape(s['name'])}</strong><span>PowerShell &nbsp; +</span></div>
<div class="shell">
{example}
<p style="color:{s['green']}">[OK] Two profiles ready</p>
<p style="color:{s['yellow']}">[NOTE] Preview only</p>
<p><span style="background:{s['selectionBackground']}"> Selected text </span> &nbsp;
Cursor <b style="background:{s['cursorColor']};color:{s['background']}">A</b></p>
{''.join(lines)}
</div><div class="bar"><span>Text {ratio(s['foreground'],s['background']):.1f} : 1</span>
<span>Selection {ratio(s['foreground'],s['selectionBackground']):.1f} : 1</span></div></section>""")
    page = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Terminal study</title>
<style>*{box-sizing:border-box}body{max-width:970px;margin:5vh auto;padding:0 4vw;background:#242731;
color:white;font:16px 'Segoe UI',sans-serif}h1{font-size:clamp(28px,5vw,46px);letter-spacing:-.04em}
button{color:white;background:#383d4b;border:1px solid #9399a8;border-radius:8px;
padding:9px 16px;cursor:pointer}section{border:1px solid #7778;overflow:hidden;border-radius:14px;
margin:20px auto}.bar{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;
padding:14px 4%;background:#8882;font-size:14px;overflow-wrap:anywhere}
.shell{padding:4%;font:clamp(12px,2.1vw,17px)/1.4 Consolas,monospace}
.row{display:grid;grid-template-columns:repeat(8,1fr);gap:10px;font-size:13px}
.row i{display:block;background:currentColor;height:24px;border-radius:4px;margin-bottom:4px}
h3{margin:20px 0 8px;font-size:14px}body:not(.both) section+section{display:none}
@media(max-width:650px){.row{grid-template-columns:repeat(4,1fr)}}</style>
<body class="both"><h1>Terminal color study</h1>
<button onclick="document.body.classList.toggle('both')">Compare / preferred only</button>
"""+"".join(panels)+"</body></html>"
    if options:
        page = page.replace("</style>", posh.STYLE + "</style>", 1).replace(
            "</button>", """</button> <button onclick="document.body.classList.toggle('failure')">Success / error</button>
<p>Oh My Posh · Sample values and symbols</p>""", 1)
    return page


def merge(source, scheme, target, mode=None):
    """Build a separate candidate without touching the supplied settings."""
    data = copy.deepcopy(source)
    entries = data["profiles"]["list"]
    profiles = [entry for entry in entries if target in (entry.get("name"), entry.get("guid"))]
    if len(profiles) != 1 or not target:
        raise ValueError("Choose one unique existing profile name or GUID")
    items = data.setdefault("schemes", [])
    for existing in items:
        if existing["name"].casefold() == scheme["name"].casefold():
            if existing != scheme:
                raise ValueError("A different scheme uses this name. Choose --name.")
            break
    else:
        items.append(scheme)
    default = data["profiles"].get("defaults", {}).get("colorScheme")
    current = profiles[0].get("colorScheme", default)
    if isinstance(current, dict):
        mode = mode or scheme["name"].rsplit(" ", 1)[-1].lower()
        if mode not in MODES:
            raise ValueError("Specify a color mode for a paired profile")
        profiles[0]["colorScheme"] = {**current, mode: scheme["name"]}
    else:
        profiles[0]["colorScheme"] = scheme["name"]
    return data


def write_json(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n", encoding="utf-8")


def check(folder):
    manifest = folder/"prompt-settings.json"
    options = None
    if manifest.exists():
        options = posh.settings(**json.loads(manifest.read_text(encoding="utf-8"), object_pairs_hook=strict_object))
    elif any(folder.glob("*.omp.json")):
        raise ValueError("Missing prompt settings")
    schemes = json.loads((folder/"schemes.json").read_text(encoding="utf-8"))["schemes"]
    if len(schemes) != 2 or schemes[0]["name"] == schemes[1]["name"]:
        raise ValueError("Expected two named schemes")
    for mode, s in zip(MODES, schemes):
        fg, bg = s["foreground"], s["background"]
        if min(ratio(fg,bg), ratio(fg,s["selectionBackground"]), ratio(s["cursorColor"],bg)) < 4.5:
            raise ValueError("Insufficient text, selection or cursor contrast")
        for bright in (False,True):
            if min(ratio(s[key(k,bright)],bg) for k in NAMES) < 3:
                raise ValueError("Insufficient ANSI contrast")
        ref = json.loads((folder/f"profile-{mode}.json").read_text(encoding="utf-8"))
        if ref != {"colorScheme": s["name"]}:
            raise ValueError("Mismatched profile fragment")
        if (not options or options["prompt"] == "both") and (folder/f"prompt-{mode}.ps1").read_text() != prompt(s):
            raise ValueError("Mismatched profile fragment or prompt")
        if options and (folder/f"{mode}.omp.json").read_bytes() != posh.encoded(posh_theme(s, options)):
            raise ValueError("Mismatched Oh My Posh theme")
    if (folder/"index.html").read_text(encoding="utf-8") not in [
            preview(dict(zip(MODES,schemes)),mode,options) for mode in MODES]:
        raise ValueError("Mismatched preview")
    return dict(zip(MODES,schemes))


def strict_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON keys. Use the profile fragments instead.")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build")
    build.add_argument("--theme", type=Path)
    build.add_argument("--name")
    build.add_argument("--accent")
    build.add_argument("--prompt", choices=("powershell", "oh-my-posh", "both"), default="powershell")
    build.add_argument("--layout", choices=posh.LAYOUTS, default="frame")
    build.add_argument("--glyphs", choices=posh.GLYPHS, default="portable")
    build.add_argument("--output", type=Path, required=True)
    sub.add_parser("check").add_argument("folder", type=Path)
    export = sub.add_parser("export-posh", help="Emit a verified theme for the PowerShell installer")
    export.add_argument("folder", type=Path)
    export.add_argument("--mode", choices=MODES, required=True)
    candidate = sub.add_parser("candidate")
    candidate.add_argument("folder", type=Path)
    candidate.add_argument("--settings", type=Path, required=True)
    candidate.add_argument("--profile", required=True)
    candidate.add_argument("--mode", choices=MODES, required=True)
    candidate.add_argument("--output", type=Path, required=True)
    a = parser.parse_args()
    try:
        if a.command == "check":
            print("Verified", len(check(a.folder)), "schemes and prompt pairs")
        elif a.command == "export-posh":
            scheme_data = check(a.folder)[a.mode]
            options = posh.settings(**json.loads((a.folder/"prompt-settings.json").read_text(encoding="utf-8")))
            print(posh.encoded(posh_theme(scheme_data,options)).decode("ascii").rstrip())
        elif a.command == "candidate":
            choice = check(a.folder)[a.mode]
            data = json.loads(a.settings.read_text(encoding="utf-8-sig"), object_pairs_hook=strict_object)
            result = merge(data,choice,a.profile,a.mode)
            text = json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)
            with a.output.open("x", encoding="utf-8") as file:
                file.write(text+"\n")
            print(a.output)
        else:
            if a.output.exists():
                raise ValueError("Choose a new folder")
            schemes, preferred = profile(a.theme,a.name,a.accent)
            a.output.parent.mkdir(exist_ok=True, parents=True)
            with tempfile.TemporaryDirectory(dir=a.output.parent) as tmp:
                folder = Path(tmp)/"bundle"
                folder.mkdir()
                write_json(folder/"schemes.json", dict(schemes=list(schemes.values())))
                options = None
                if a.prompt != "powershell":
                    options = posh.settings(a.prompt, a.layout, a.glyphs)
                    write_json(folder/"prompt-settings.json", options)
                for mode, s in schemes.items():
                    write_json(folder/f"profile-{mode}.json", dict(colorScheme=s["name"]))
                    if a.prompt != "oh-my-posh":
                        (folder/f"prompt-{mode}.ps1").write_text(prompt(s), encoding="ascii")
                    if options:
                        (folder/f"{mode}.omp.json").write_bytes(posh.encoded(posh_theme(s,options)))
                (folder/"index.html").write_text(preview(schemes,preferred,options), encoding="utf-8")
                check(folder)
                folder.rename(a.output)
            print(a.output/"index.html")
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
