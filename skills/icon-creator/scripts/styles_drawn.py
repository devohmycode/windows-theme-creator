"""Native vector icon families. Only drawing code and color metadata are used."""
from functools import partial
from pathlib import Path
import json
import vector_art as art

from engine import tile_margin
from drawn_symbols import (BLUE, DARK, GOLD, HOT, INK, LEAF, PAPER, STEEL, WHITE,
                           box, dot, group, line, note, path, place, ring, symbol, turn)

STYLES = {"tahoe": "Tahoe - glass edges, pale folders and folded pages",
          "sequoia": "Sequoia - sculpted tiles, stamped folders and layered objects"}
CATALOG = json.loads((Path(__file__).resolve().parents[1] / "assets/drawn/catalog.json").read_text(encoding="utf-8"))
LOOKUP = {k.casefold(): k for k in CATALOG}
FOLDERS = set("Games Music Documents Videos Downloads Desktop Pictures User Icons Favorites Links Searches SavedGames OneDrive".split())
BINS = {"RecycleBinEmpty", "RecycleBinFull"}
PALETTES = {
    "ivory": ("#ffffff", "#e0e5ee"), "night": ("#33363d", "#090a0d"),
    "silver": ("#d5e0e5", "#737884"), "sky": ("#20bcff", "#1450d7"),
    "berry": ("#c361df", "#522178"), "citrus": ("#ffb342", "#ed5219"),
    "sea": ("#18a5cb", "#05396b"), "coral": ("#ff6076", "#e30c38"),
    "mint": ("#64ed8d", "#08a058"), "sand": ("#fff0d6", "#edb791"),
}
BASE = {
    "ivory": "Photos WSL Docker Python Copilot Gemini Antigravity GitHubDesktop WindowsSecurity Network Camera",
    "night": "Terminal CommandPrompt TaskManager ResourceMonitor OhMyPosh WisprFlow Raycast Netflix PrimeVideo DisneyPlus CanalPlus GeForceNow Arturia MiniFuse MsiCenter WizTree Tailscale Factory GameBar",
    "silver": "Settings ControlPanel Calculator ThisPC Notepad Camera SnippingTool DriveStorage Services HyperV Contacts",
    "sky": "Store Mail OneDrive Weather Translator PhoneLink File DriveWindows WindowsSandbox PowerToys",
    "berry": "GitHub Clipchamp",
    "citrus": "VLC Everything DriveExternal",
    "sea": "Steam LocalSend",
    "coral": "MusicPlayer Music",
    "mint": "Xbox",
    "sand": "Claude",
}
GROUND = {name: key for key, names in BASE.items() for name in names.split()}
DARK_MARKS = set("Codex Cursor ChatGPT GrokBot Zed OpenCode T3Code Rust MarkText EpicGames Calendar Browser GitHubDesktop GoogleCalendar Clock TaskScheduler Notes ToDo Chrome Git GitBash Paint MsiAfterburner NvidiaApp".split())
GROUND.update(dict.fromkeys(DARK_MARKS, "ivory"))
GROUND.update(GitHubDesktop="night", Codex="ivory", MusicPlayer="coral", Camera="silver",
              Rockstar="citrus", SnippingTool="ivory", VideoPlayer="night", Ollama="night",
              PowerShell="silver", VSCode="night", DriveUSB="silver", DriveSSD="night",
              VideoPlayerApp="night", VisualStudio="ivory", GitBash="night", RegistryEditor="ivory")
OFFICE = {"Word", "Excel", "PowerPoint", "OneNote", "Access", "Outlook"}


GROUND.update(Explorer="sky", Cubase="ivory", EpicGames="night", Ollama="ivory")


def mix(a, b, weight):
    return "#" + "".join(f"{round(int(a[i:i+2],16)*(1-weight)+int(b[i:i+2],16)*weight):02x}" for i in (1,3,5))


def grad(name, colors, diagonal=False):
    stops = "".join(f'<stop offset="{i/(len(colors)-1):.4f}" stop-color="{color}"/>' for i,color in enumerate(colors))
    return f'<linearGradient id="{name}" x2="{int(diagonal)}" y2="1">{stops}</linearGradient>'


def surface(style, name, color):
    key = GROUND.get(name)
    if style == "sequoia":
        key = {"VSCode":"ivory", "MusicPlayer":"coral", "Clock":"night", "PowerShell":"sky",
               "Settings":"silver", "GitHub":"berry", "VoiceRecorder":"night", "DriveStorage":"silver"}.get(name,key)
    elif style == "tahoe":
        key = {"GitHub":"night", "Chrome":"ivory", "MusicPlayer":"coral", "Clock":"ivory",
               "VSCode":"night", "GitHubDesktop":"berry", "Calculator":"silver", "Weather":"sea",
               "PowerShell":"night", "TaskManager":"night", "VoiceRecorder":"night"}.get(name,key)
    if name in {"DriveWindows","NodeJS","Tailscale","OhMyPosh","LocalSend","DisneyPlus","Steam","IntelGraphics",
                "OneDrive","GitHub","Translator","Outlook","Games","User","Copilot","OpenCode","T3Code",
                "ChatGPT","Rust","Zed","Codex","Cursor","Ollama","MarkText","GrokBot","NvidiaApp","Cubase",
                "Bitwarden","VSCode","Docker","WindowsSecurity","Clock","Calendar","Notes","ToDo"}:
        key = "ivory"
    if name=="GitHubDesktop":
        key = "silver"
    if name in OFFICE:
        key = None
    if key:
        top, bottom = PALETTES[key]
    else:
        top, bottom = mix(color,WHITE,.19), mix(color,"#0a1435",.24)
    if style=="tahoe":
        return mix(top,WHITE,.28), top, bottom, mix(bottom,WHITE,.18)
    return top, mix(top,bottom,.48), bottom


def definitions(style, name, color):
    fills = dict(bg=surface(style,name,color), paper=("#ffffff","#fafbff","#d7e1ef"),
                 blue=("#54d6ff","#168df9","#2345cb"), steel=("#f9fcff","#b5c3d6","#758297"),
                 gold=("#fff478","#ffb224","#ff8200"), hot=("#ff8666","#ff4142","#cf0c39"),
                 leaf=("#acf358","#36cf72","#07946a"), ink=("#45495a","#121423"),
                 prism=("#36bdec","#5a68fc","#b54ff0","#ff6569"),
                 face=("#53c7fb","#60d1ff","#35afe9") if style=="sequoia" else ("#9edbff","#79c3ef","#60a9dc"),
                 bin=("#919bad","#ffffff","#c1cbd2","#f9fbff","#8d97a6"))
    defs = "".join(grad(key, colors, key in ("prism","bin")) for key, colors in fills.items())
    dy, blur, opacity = {"sequoia":(2.4,2,.41),"tahoe":(1.4,1.8,.24)}[style]
    return (defs + '<linearGradient id="edge" x2="0" y2="1"><stop stop-color="white" stop-opacity=".85"/>'
            '<stop offset=".18" stop-color="white" stop-opacity=".12"/><stop offset=".7" stop-color="#08162c" stop-opacity=".1"/>'
            '<stop offset="1" stop-color="#ffffff" stop-opacity=".5"/></linearGradient>'
            '<filter id="lift" x="-60%" y="-60%" width="220%" height="220%" color-interpolation-filters="sRGB">'
            f'<feDropShadow dx="0" dy="{dy}" stdDeviation="{blur}" flood-color="#08102f" flood-opacity="{opacity}"/></filter>')


def lift(body, n):
    return f'<g filter="url(#lift)">{body}</g>' if n >= 32 else body


def folder(name, style, n, mark):
    body = path("M0 19Q0 8 10 8H30Q34 8 38 12L43 16H91Q100 16 100 25V83Q100 92 90 92H10Q0 92 0 82Z",
                "#158fc8" if style=="sequoia" else "#61afdf")
    if style=="tahoe":
        body += box(2,19,96,55,5,WHITE) + box(0,23,100,69,6,"url(#face)")
    else:
        body += box(0,21,100,69,7,"url(#face)") + line("M5 84H95","#38b5ed",1.3)
    return body + group(mark, "", .86 if n<=24 else .65)


def bin_icon(full, style, n):
    back = "#606c80" if style=="sequoia" else "#48596a"
    body = '<ellipse cx="50" cy="17" rx="38" ry="11" fill="'+back+'"/>'
    if full:
        for i,c in enumerate((BLUE,GOLD,PAPER,HOT,LEAF,PAPER)):
            body += group(box(18+i*9,8+i%3*3,20,40,2,c),f"rotate({-24+i*10} {27+i*9} 24)")
    front = "M12 17C15 30 85 30 88 17L78 88C76 101 24 101 22 88Z"
    body += group(path(front,"url(#bin)"),"",.8 if full else .92)
    body += '<ellipse cx="50" cy="17" rx="38" ry="11" fill="none" stroke="#f4f9ff" stroke-width="2"/>'
    if n>=32:
        body += line("M18 29L26 82","#ffffff",1.7)
    return body


def page(name, color, n, style, mark):
    body = path("M24 2H61L84 25V92Q84 98 77 98H23Q16 98 16 91V10Q16 2 24 2Z",PAPER)
    body += lift(path("M61 2V19Q61 25 67 25H84Z",STEEL),n)
    body += mark
    if style=="tahoe" and n>=32:
        body += box(34,87,32,3,1.5,color)
    return body


def tile(style, name, color, n, override):
    small = n<=24
    rim = {"tahoe":3.1,"sequoia":1.55}[style]
    if style=="sequoia" and name in OFFICE | {"TaskManager","Terminal"}:
        rim = 7
    bg = box(0,0,100,100,23,"url(#bg)")
    if n>=24:
        bg += f'<rect width="100" height="100" rx="23" fill="none" stroke="url(#edge)" stroke-width="{rim}"/>'
    if override is not None:
        body = lift(override,n)
    elif name=="Explorer":
        body = symbol(name,color,small)
    elif name=="Calendar":
        body = place(symbol(name,color,small),1.22)
    else:
        mark = symbol(name,color,small)
        if name=="Passwords" and style=="sequoia":
            mark = (turn(ring(38,30,14,PAPER,7)+line("M38 44V80H49M38 68H51",PAPER,7),22)
                    +turn(ring(62,30,14,GOLD,7)+line("M62 44V80H73M62 68H75",GOLD,7),-22))
        if name=="TaskManager" and style=="sequoia":
            bg = box(0,0,100,100,23,STEEL)+box(4,4,92,92,20,INK)
        if name=="Terminal" and style=="sequoia":
            bg = box(0,0,100,100,23,STEEL)+box(5,5,90,90,19,INK)
        size = 1.03 if small else {"tahoe":.99,"sequoia":.96}[style]
        if name in {"TaskManager","Flux"}: size=1
        body = lift(place(mark,size),n)
    if style=="tahoe" and n>=32:
        body += group(path("M0 0H100V14Q45 13 0 60Z",WHITE),"",.075)
    return '<g clip-path="url(#tile)">'+bg+body+'</g>'


def draw(ns, style, n, color, d, ident, shape="tile"):
    name = d["icon"]
    subject = LOOKUP.get(name.casefold(), name)
    m = tile_margin(n)
    art_ref = art.select(style, subject, shape)
    if subject in BINS:
        body = bin_icon(subject=="RecycleBinFull", style, n)
    elif (subject in FOLDERS or (shape=="folder" and subject not in CATALOG)):
        body = folder(subject,style,n,art.emblem(ns,d,n,"#17638e",46,50,56))
    elif shape=="file":
        body = page(subject,color,n,style,art.emblem(ns,d,n,color,49,50,55))
        if style=="sequoia":
            body = tile(style,subject,color,n,place(body,.86))
    elif style=="sequoia" and subject=="DriveStorage":
        body = box(6,5,88,91,9,INK)+box(6,2,88,84,9,STEEL)+place(symbol(subject,color),.9,50,45)+box(17,89,13,3,1,LEAF)
    else:
        mark = None
        if art_ref:
            mark = art.image(art_ref[1], 81 if art_ref[0].startswith("fluent:") else 71)
        elif subject not in art.OBJECTS:
            ink = INK if min(bytes.fromhex(surface(style,subject,color)[0][1:])) > 215 else WHITE
            mark = art.emblem(ns,d,n,art.INK.get(subject,ink),65)
        body = tile(style,subject,color,n,mark)
    defs = definitions(style,subject,color)+'<clipPath id="tile"><rect width="100" height="100" rx="23"/></clipPath>'
    return defs,group(body,f"translate({m} {m}) scale({(n-2*m)/100})")


def make(ns):
    return {key:(desc,partial(draw,ns,key)) for key,desc in STYLES.items()}
