"""Cursor looks matching the icon styles of icon-creator, and the SVG painter that dresses a role.

Every look keeps the rule that makes a cursor visible on any background: a fill and an outline of
opposite lightness (Windows' own: near-white fill, near-black outline). Painting order: shadow,
glow, halo (an outer edge around the whole cursor), outline, body, gloss, accent marks, accent
parts with their outline, details.
"""
from dataclasses import dataclass, replace

from cursor_engine import from_oklch, oklch, tone  # noqa: E402
from roles import Drawing, f  # noqa: E402

DEFAULT_ACCENT = "#4CC2FF"
ACCENTS = {
    "blue": "#0078D4",        # Windows' default accent
    "sky": "#4CC2FF",
    "neon-pink": "#FF2E97",
    "gold": "#D9A521",
    "mauve": "#B47EDB",
    "sky-green": "#45D483",
    "orange": "#FF8A1F",
    "cyan": "#22D3EE",
    "navy": "#1F3F99",
    "black": "#141414",
}
SPINNER_RIM = 0.7    # rim of the trackless spinner, in units


@dataclass(frozen=True)
class Look:
    body: object                 # "#rrggbb", "rgba(…)", ("v", top, bottom) or ("d", start, end) gradient
    line: str                    # outline around the body
    line_w: float = 1.0          # outline width, in units (pixels of the 32 px cursor)
    halo: str | None = None      # outer edge around the whole cursor, beyond the outline
    halo_w: float = 0.0
    accent: str = "#0078D4"      # badges, "?", spinner arc, sand
    accent_line: str | None = None   # outline of the accent parts (default: line)
    detail: str | None = None    # finger lines and other details (default: line)
    glow: tuple | None = None    # (color, blur in units, opacity)
    shadow: tuple | None = None  # (dx, dy, color, blur in units, opacity)
    gloss: float = 0.0           # opacity of a white gloss over the upper half of the body
    pixel: bool = False          # pixel art: no anti-aliasing (alpha and colors snapped after rendering)
    variant: str | None = None   # role variant ("hourglass" for the busy cursors)
    tone: str = "light"          # "light" or "dark" body, or "accent" (the body takes the accent): set names
    spinner: str | None = None   # color of the trackless spinner (looks() sets the pure accent)
    note: str = ""
    material: dict | None = None


def looks(accent: str = DEFAULT_ACCENT) -> dict:
    """{style: Look} for a set whose accent color is `accent`."""
    _, chroma, hue = oklch(accent)

    def t(L, c=1.0):
        return tone(accent, L=L, chroma=c)

    def shifted(dh, L, c):
        return from_oklch(L, min(0.37, chroma * c), (hue + dh) % 360)

    table = {
        "obsidian": Look(("v", "#3A3A41", "#1B1B1F"), "#E2E2E7", accent=accent,
                         glow=(t(.70, 1.3), 0.9, .5), tone="dark",
                         note="graphite body, light outline, a glow of the accent"),
        "tinted": Look(("v", t(.70), t(.56)), t(.24), accent="#FFFFFF", accent_line=t(.24),
                       tone="accent",
                       note="body tinted in the accent, dark outline of the same hue"),
        "engraved": Look(("v", t(.88, .35), t(.74, .45)), t(.30, .6), accent=t(.42, .9),
                         accent_line=t(.88, .35), gloss=.3, tone="accent",
                         note="tone on tone: pale tint of the accent, darker outline and badges"),
        "flat": Look(t(.52), "#FFFFFF", accent="#FFFFFF", accent_line=t(.52), tone="accent",
                     note="flat accent fill, white outline, no effect"),
        "glass": Look("rgba(255,255,255,.38)", "#FFFFFF", halo="rgba(16,16,24,.85)", halo_w=1.0,
                      gloss=.55, accent=accent, note="frosted translucent body, white rim, dark edge"),
        "outline": Look("#FFFFFF", t(.42, 1.1), line_w=1.5, accent=accent,
                        note="white body, thick outline in the accent"),
        "neon": Look("#0D0D11", t(.80, 1.25), accent=t(.80, 1.25), glow=(t(.75, 1.4), 1.3, .9), tone="dark",
                     note="dark body, glowing neon outline"),
        "fluent": Look("#FFFFFF", "#000000", accent=accent,
                       note="Windows 11: pure white body, 1 px pure black outline, accent spinner"),
        "sticker": Look(("v", t(.62), t(.50)), "#FFFFFF", line_w=1.5, halo="rgba(0,0,0,.6)", halo_w=1.0,
                        accent="#FFFFFF", accent_line=t(.45), tone="accent",
                        note="accent body, thick white rim, dark edge"),
        "vivid": Look(("d", shifted(-25, .64, 1.3), shifted(35, .52, 1.4)), "#FFFFFF",
                      halo="rgba(20,16,40,.8)", halo_w=1.0, accent="#FFFFFF", accent_line=shifted(35, .42, 1.2),
                      tone="accent",
                      note="saturated two-hue gradient, white outline, dark edge"),
        "retro": Look("#FFFFFF", "#000000", accent=accent, pixel=True, variant="hourglass",
                      note="Windows 95 pixel art: white, black outline, no anti-aliasing, hourglass"),
        "brutalist": Look("#FFFFFF", "#000000", line_w=2.0, shadow=(1.5, 1.5, "#000000", 0, 1.0),
                          accent=accent, note="white body, thick black outline, hard offset shadow"),
        "duotone": Look(t(.90, .55), t(.40), accent=t(.62), tone="accent", note="two tones of the accent"),
        "clear": Look("rgba(255,255,255,.14)", "#FFFFFF", halo="rgba(0,0,0,.8)", halo_w=1.0, gloss=.35,
                      accent=accent, note="almost transparent body, white rim, dark edge"),
        "aqua": Look(("v", t(.82), t(.52, 1.25)), t(.28, 1.1), gloss=.7, accent="#FFFFFF", accent_line=t(.30),
                     tone="accent", note="glossy gel in the accent, white gloss on the top half"),
        "clay": Look(("v", t(.88, .55), t(.74, .65)), t(.46, .7), accent=t(.58, .9), gloss=.25, tone="accent",
                     note="soft pastel of the accent, soft outline"),
        "skeuo": Look(("v", "#FBFBFC", "#C9C9CF"), "#34343A", gloss=.45, accent=accent,
                      note="light metal gradient, dark outline, top highlight"),
        # the seven material styles of icon-creator's styles_material.py
        "papercut": Look(("v", t(.72), t(.62)), t(.28), accent="#FFFFFF", accent_line=t(.28),
                         shadow=(0.5, 1.0, "#000000", 0.6, .35), tone="accent",
                         note="paper sheet of the accent lifted by a short soft shadow"),
        "enamel": Look(t(.52, 1.1), "#D9AE45", halo="#4A3710", halo_w=1.2, gloss=.3, accent="#F5D77A",
                       accent_line="#4A3710", tone="accent",
                       note="enamel of the accent in a gold line with a dark bronze edge"),
        "chrome": Look(("v", "#F4F6F8", "#8C929B"), "#24272C", gloss=.55, accent=accent,
                       note="polished silver, dark outline, strong gloss"),
        "holo": Look(("d", "#FFC2EC", "#B8F2FF"), t(.40, .7), gloss=.4, accent=accent,
                     note="pastel holographic foil with a dark rim"),
        "halftone": Look(t(.66, 1.2), shifted(15, .26, .6), shadow=(1.0, 1.0, shifted(15, .26, .6), 0, .85),
                         accent="#FFF6E3", accent_line=shifted(15, .26, .6), tone="accent",
                         note="risograph: accent ink, dark key outline printed off register"),
        "lowpoly": Look(("d", t(.70, 1.1), t(.52, 1.1)), t(.28), accent="#FFFFFF", accent_line=t(.28),
                        tone="accent", note="faceted light to dark accent, dark outline"),
        "patch": Look(t(.56), t(.30, .9), line_w=2.0, accent=t(.93, .35), accent_line=t(.30, .9), tone="accent",
                      note="embroidered: accent fill, thick dark thread edge, light thread badges"),
        "captiva": Look(t(.63), t(.30, .9), line_w=1.2, gloss=.18, shadow=(0.6, 1.2, "#000000", 1.0, .35),
                        accent="#FFFFFF", accent_line=t(.30, .9), tone="accent",
                        note="the Captiva tile's flat accent face, darker outline, faint top gloss, soft shadow"),
        "captivacolor": Look(t(.63), t(.30, .9), line_w=1.2, gloss=.18, shadow=(0.6, 1.2, "#000000", 1.0, .35),
                             accent="#FFFFFF", accent_line=t(.30, .9), tone="accent",
                             note="the same cursors as captiva, for its illustrated icon family"),
        "captiva3d": Look(t(.63), t(.30, .9), line_w=1.2, gloss=.18, shadow=(0.6, 1.2, "#000000", 1.0, .35),
                          accent="#FFFFFF", accent_line=t(.30, .9), tone="accent",
                          note="the same cursors as captiva, for its 3D icon family"),
        "captivamono": Look(t(.63), t(.30, .9), line_w=1.2, gloss=.18, shadow=(0.6, 1.2, "#000000", 1.0, .35),
                            accent="#FFFFFF", accent_line=t(.30, .9), tone="accent",
                            note="the same cursors as captiva, for its monochrome-logo icon family"),
        "captivaink": Look(t(.63), t(.30, .9), line_w=1.2, gloss=.18, shadow=(0.6, 1.2, "#000000", 1.0, .35),
                           accent="#FFFFFF", accent_line=t(.30, .9), tone="accent",
                           note="the same cursors as captiva, for its black-logo icon family"),
        "squircle": Look(("v", tone(accent, dL=.03), tone(accent, dL=-.05)), t(.30, .9), line_w=1.2,
                         shadow=(0, 1.2, "#000000", 1.0, .40), accent="#FFFFFF", accent_line=t(.30, .9),
                         tone="accent", note="the Captiva preview's vivid accent face, darker outline, soft shadow"),
    }
    # the progress ring takes the accent itself, vivid like Windows 11's, not a tone of the look
    return {name: replace(look, spinner=look.spinner or accent) for name, look in table.items()}


def palette(look: Look) -> list:
    """Opaque colors a pixel-art look may use: rendered colors are snapped to these."""
    colors = [look.body, look.line, look.accent, look.accent_line or look.line, look.detail or look.line]
    return sorted({c for c in colors if isinstance(c, str) and c.startswith("#")})


# ── painter ────────────────────────────────────────────────────────────────

def _silhouette(parts: list, extra: float, color: str) -> str:
    """The union of the parts grown by `extra` units, in one color."""
    shapes = "".join(p[1] for p in parts if p[0] == "shape")
    out = []
    if shapes:
        out.append(f'<g fill="{color}" stroke="{color}" stroke-width="{f(2 * extra)}" '
                   f'stroke-linejoin="round">{shapes}</g>')
    for p in parts:
        if p[0] == "stroke":
            _, d, w, cap = p
            out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{f(w + 2 * extra)}" '
                       f'stroke-linecap="{cap}" stroke-linejoin="round"/>')
    return "".join(out)


def _filled(parts: list, paint: str) -> str:
    shapes = "".join(p[1] for p in parts if p[0] == "shape")
    out = [f'<g fill="{paint}">{shapes}</g>'] if shapes else []
    for p in parts:
        if p[0] == "stroke":
            _, d, w, cap = p
            out.append(f'<path d="{d}" fill="none" stroke="{paint}" stroke-width="{f(w)}" stroke-linecap="{cap}"/>')
    return "".join(out)


def svg(d: Drawing, look: Look, n: int, surface: str | None = None, ring=None) -> str:
    """The role drawn in the look, as an SVG of n x n pixels (viewBox: the 32-unit grid)."""
    defs, layers = [], []
    x0, y0, x1, y1 = d.box
    body = look.body
    if surface:
        defs.append('<pattern id="finish" width="32" height="32" patternUnits="userSpaceOnUse">'
                    '<image xmlns:xlink="http://www.w3.org/1999/xlink" width="32" height="32" '
                    f'xlink:href="data:image/png;base64,{surface}"/></pattern>')
        body = "url(#finish)"
    if isinstance(body, tuple):
        kind, c0, c1 = body
        gx2, gy2 = (x0, y1) if kind == "v" else (x1, y1)
        defs.append(f'<linearGradient id="b" gradientUnits="userSpaceOnUse" x1="{f(x0)}" y1="{f(y0)}" '
                    f'x2="{f(gx2)}" y2="{f(gy2)}"><stop offset="0" stop-color="{c0}"/>'
                    f'<stop offset="1" stop-color="{c1}"/></linearGradient>')
        body = "url(#b)"
    everything = d.body + d.accent + d.spinner
    line_w = max(look.line_w, d.line_min)          # a form may ask for a thicker outline
    outer = line_w + look.halo_w
    shadow = look.shadow or (None if look.pixel else d.shadow)   # or bring its own soft shadow
    if shadow:
        dx, dy, color, blur, opacity = shadow
        filt = ""
        if blur:
            defs.append(f'<filter id="s" x="-50%" y="-50%" width="200%" height="200%">'
                        f'<feGaussianBlur stdDeviation="{f(blur)}"/></filter>')
            filt = ' filter="url(#s)"'
        layers.append(f'<g transform="translate({f(dx)} {f(dy)})" opacity="{f(opacity)}"{filt}>'
                      f'{_silhouette(everything, outer, color)}</g>')
    if look.glow:
        color, blur, opacity = look.glow
        defs.append(f'<filter id="g" x="-50%" y="-50%" width="200%" height="200%">'
                    f'<feGaussianBlur stdDeviation="{f(blur)}"/></filter>')
        layers.append(f'<g filter="url(#g)" opacity="{f(opacity)}">{_silhouette(everything, outer, color)}</g>')
    if look.halo:
        layers.append(_silhouette(everything, outer, look.halo))
    layers.append(_silhouette(d.body, line_w, look.line))
    layers.append(_filled(d.body, body))
    shapes = "".join(p[1] for p in d.body if p[0] == "shape")
    if look.gloss and shapes:
        defs.append(f'<clipPath id="c">{shapes}</clipPath>'
                    f'<linearGradient id="l" x1="0" y1="0" x2="0" y2="1">'
                    f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="{f(look.gloss)}"/>'
                    f'<stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/></linearGradient>')
        layers.append(f'<rect x="{f(x0)}" y="{f(y0)}" width="{f(x1 - x0)}" height="{f((y1 - y0) * .55)}" '
                      f'fill="url(#l)" clip-path="url(#c)"/>')
    layers.append(_filled(d.marks, look.accent))
    if d.spinner:      # trackless arc: a thin rim one shade darker (or lighter), then the color
        color = look.spinner or look.accent
        rim = tone(color, dL=-.24) if oklch(color)[0] > .5 else tone(color, dL=.3)
        if look.material:
            rim = look.line
        layers.append(_silhouette(d.spinner, .96 if look.material else SPINNER_RIM, rim))
        if ring:
            defs.append('<pattern id="ornament" width="32" height="32" patternUnits="userSpaceOnUse">'
                        '<image xmlns:xlink="http://www.w3.org/1999/xlink" width="32" height="32" '
                        f'xlink:href="data:image/png;base64,{ring}"/></pattern>')
            color = "url(#ornament)"
        elif look.material:
            p = look.material["palette"]
            defs.append(f'<linearGradient id="arc"><stop stop-color="{p["secondary"]}"/>'
                        f'<stop offset=".45" stop-color="{color}"/>'
                        f'<stop offset="1" stop-color="{p["primary"]}"/></linearGradient>')
            color = "url(#arc)"
        layers.append(_filled(d.spinner, color))
    if d.accent:
        layers.append(_silhouette(d.accent, line_w, look.accent_line or look.line))
        layers.append(_filled(d.accent, look.accent))
    for paint, part in d.details:
        badge = look.accent_line if look.material else body
        color = {"line": look.detail or look.line, "body": badge, "accent": look.accent}[paint]
        layers.append(_filled([part], color))
    content = "".join(layers)
    if look.pixel:
        content = f'<g shape-rendering="crispEdges">{content}</g>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{n}" height="{n}" viewBox="0 0 32 32">'
            f'<defs>{"".join(defs)}</defs>{content}</svg>')
