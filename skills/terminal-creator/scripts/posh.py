"""Generate local Oh My Posh themes from trusted segment templates."""
import json

LAYOUTS = ("frame", "compact")
GLYPHS = ("portable", "nerd")


def settings(prompt, layout, glyphs):
    if prompt not in ("oh-my-posh", "both") or layout not in LAYOUTS or glyphs not in GLYPHS:
        raise ValueError("Invalid prompt settings")
    return dict(prompt=prompt, layout=layout, glyphs=glyphs)


def theme(s, options, readable, blend):
    """Keep palette names, paths and other user input out of executable templates."""
    nerd = options["glyphs"] == "nerd"
    frame = options["layout"] == "frame"
    ink, paper = s["foreground"], s["background"]
    accent = s["cursorColor"]
    channels = [int(accent[i:i + 2], 16) for i in (1, 3, 5)]
    folder = readable(accent if max(channels) - min(channels) > 24 else s["blue"], ink)
    tool = blend(s["brightYellow"], "#FFFF55", .58)
    error = readable(s["red"], "#FFFFFF")
    left, right = ("\ue0b2", "\ue0b0") if nerd else ("", "")

    def label(kind, text, fg=ink, bg=None, **extra):
        item = dict(type=kind, template=text, foreground=fg, style="plain", **extra)
        if bg:
            item["background"] = bg
            if nerd:
                item.update(style="diamond", leading_diamond=left, trailing_diamond=right)
        return item

    system = label("text", " \uf17a " if nerd else " PS ", paper, ink)
    path = label("path", (" \uf07c " if nerd else " ") + "{{ .Path }} ", ink, folder,
                 options={"style": "folder", "home_icon": "~"})
    status = label("status", " {{ if eq .Code 0 }}" + ("✓" if nerd else "OK") +
                   "{{ else }}! {{ .Code }}{{ end }} ", ink, paper,
                   options={"always_enabled": True},
                   background_templates=["{{ if ne .Code 0 }}" + error + "{{ end }}"],
                   foreground_templates=["{{ if ne .Code 0 }}#FFFFFF{{ end }}"])
    clock = label("time", ' {{ .CurrentDate | date "15:04:05" }}' +
                  (" \uf017 " if nerd else " "), paper, ink)
    if frame:
        tools = label("text", " \uf0ad " if nerd else " PS ", "#000000", tool)
        if not nerd:
            system["template"] = " Win "
        blocks = [
            dict(type="prompt", alignment="left",
                 segments=[label("text", "╭─" if nerd else "+-"), system, path]),
            dict(type="prompt", alignment="right", overflow="hide",
                 segments=[tools, status, clock, label("text", "─╮" if nerd else "-+")]),
            dict(type="prompt", alignment="left", newline=True,
                 segments=[label("text", "╰─" if nerd else "+-")])]
    else:
        blocks = [dict(type="prompt", alignment="left",
                       segments=[path, status, label("text", " >")])]
    return dict(version=4, final_space=True, blocks=blocks)


def encoded(config):
    return (json.dumps(config, indent=2, allow_nan=False) + "\n").encode("ascii")


def sample(config, nerd):
    """Show sample values using the same ordered blocks and colors as the JSON."""
    blocks = config["blocks"]
    def icon(path):
        return f'<svg viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="{path}"/></svg>'
    folder = icon("M1 4V2h5l2 2h6v1H4L1 12z M4 6h12l-3 8H1z")
    values = {"path": folder + " ~" if nerd else "~", "time": "12:19:18 ◷" if nerd else "12:19:18",
              "status": "✓" if nerd else "OK"}
    labels = {"\uf17a": icon("M1 1h6.5v6.5H1z M8.5 1H15v6.5H8.5z M1 8.5h6.5V15H1z M8.5 8.5H15V15H8.5z"),
              "\uf0ad": icon("M11 1a4 4 0 0 0-5 5l-5 5a2.5 2.5 0 0 0 4 4l5-6a4 4 0 0 0 5-5l-3 3-3-3z")}
    def render(item):
        text = values.get(item["type"], item["template"].strip())
        text = labels.get(text, text)
        fg = item["foreground"]
        if "background" not in item:
            return f'<span style="color:{fg}">{text}</span>'
        bg = item["background"]
        cls = "chip arrow" if nerd else "chip"
        if item["type"] == "status":
            red = item["background_templates"][0].split("}}")[1].split("{")[0]
            text = f'<span class="ok">{text}</span><span class="err">! 1</span>'
            cls += " status"
            bg += ";--error:" + red
        return f'<span class="{cls}" style="color:{fg};background:{bg}">{text}</span>'
    groups = ["<div>" + "".join(map(render, b["segments"])) + "</div>" for b in blocks]
    if len(blocks) == 1:
        return '<div class="posh">' + groups[0] + ' <b>git status</b></div>'
    return ('<div class="posh">' + groups[0] + groups[1] + '</div><div class="posh">' +
            groups[2] + ' <b>git status</b></div>')


STYLE = """
.posh,.posh div{display:flex;align-items:center;white-space:nowrap;line-height:1.55}
.posh{flex-wrap:wrap;gap:.45em;font-family:'FiraCode Nerd Font',Consolas,monospace}
.posh div+div{margin-left:auto}.posh b{font-weight:400}
.posh svg{width:.9em;height:.9em;vertical-align:-.08em}
.chip{padding:0 .55em;font-weight:600}.arrow{padding:0 .95em;
clip-path:polygon(.6em 0,calc(100% - .6em) 0,100% 50%,calc(100% - .6em) 100%,.6em 100%,0 50%)}
.err,.failure .ok{display:none}.failure .err{display:inline}
.failure .status{color:white!important;background:var(--error)!important}
@media(max-width:520px){.posh{font-size:11px}.arrow{padding:0 .7em}}
"""
