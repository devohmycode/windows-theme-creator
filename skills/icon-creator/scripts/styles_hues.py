"""Hue sweeps: six styles draw the icon's color across three neighboring hues instead of one.

A swept style is drawn three times, in the color turned -spread, 0 and +spread degrees of hue
(OKLCH; lightness raised by `lift` at the start and lowered by it at the end, so the sweep goes
from light to deep), and each drawing is kept through a linear mask along a direction: the first
fades out by the middle, the second peaks there, the third fades in after it. The masks add up to
one everywhere and the three drawings are summed (mix-blend-mode plus-lighter inside an isolated
group), so whatever the style paints in the color sweeps across the hues while the parts that do
not depend on it (black, white, paper, gold, a fixed vermilion) stay exactly as they were, and the
pixels of the small sizes do not move. The base style's ids take the drawing's suffix (a, b, c).

The sum needs the browser renderer, which blends plus-lighter. The SVG is three times as large
and takes about three times as long to render.

folder_icons applies the sweeps with apply(STYLES, globals()), once every style is registered.
"""

# style: (direction as x1, y1, x2, y2 on the unit square, spread in degrees, lift)
SWEEPS = {
    "linocut": ((0, 0, 1, 1), 55, 0.04),      # a rainbow roll across the block
    "lowpoly": ((0, 0, 1, 1), 40, 0.05),      # triangles along a gradient
    "longshadow": ((0, 0, 1, 1), 35, 0.06),   # flat 2.0: light at the top left, deep at the bottom right
    "ukiyo": ((0, 0, 0, 1), 55, 0.0),         # bokashi: the sky graded over two hues
    "artdeco": ((0, 1, 0, 0), 55, 0.0),       # a dusk: the lacquer changing hue from the bottom up
    "obsidian": ((0, 0, 1, 1), 40, 0.04),     # the luminous emblem
}
NOTE = "the color swept across three neighboring hues"
RAMPS = (((0, 1), (0.5, 0)), ((0, 0), (0.5, 1), (1, 0)), ((0.5, 0), (1, 1)))


def sweep(fn, direction, spread, lift, ns):
    """The style function fn drawn across three hues along direction."""
    num, oklch, from_oklch = ns["num"], ns["oklch"], ns["from_oklch"]
    u1, v1, u2, v2 = direction

    def style(n, c, d, i, shape="folder"):
        L0, C0, h0 = oklch(c)
        colors = (from_oklch(L0 + lift, C0, h0 - spread), c, from_oklch(L0 - lift, C0, h0 + spread))
        pad = n * 0.3
        box = f'x="{num(-pad)}" y="{num(-pad)}" width="{num(n + 2 * pad)}" height="{num(n + 2 * pad)}"'
        defs, layers = "", ""
        for k, (color, ramp) in enumerate(zip(colors, RAMPS)):
            key = f"{i}{'abc'[k]}"
            de, be = fn(n, color, d, key, shape)
            stops = "".join(f'<stop offset="{num(o)}" stop-color="#FFFFFF" stop-opacity="{num(a)}"/>' for o, a in ramp)
            defs += (de + f'<linearGradient id="hug{key}" gradientUnits="userSpaceOnUse" x1="{num(u1 * n)}" '
                     f'y1="{num(v1 * n)}" x2="{num(u2 * n)}" y2="{num(v2 * n)}">{stops}</linearGradient>'
                     f'<mask id="hum{key}" maskUnits="userSpaceOnUse" {box} style="mask-type:alpha">'
                     f'<rect {box} fill="url(#hug{key})"/></mask>')
            blend = "" if k == 0 else ' style="mix-blend-mode:plus-lighter"'
            layers += f'<g mask="url(#hum{key})"{blend}>{be}</g>'
        return defs, f'<g style="isolation:isolate">{layers}</g>'

    return style


def apply(styles: dict, ns: dict) -> None:
    """Replace each swept style of `styles` by its sweep."""
    for name, (direction, spread, lift) in SWEEPS.items():
        if name in styles:
            desc, fn = styles[name]
            styles[name] = (f"{desc}; {NOTE}", sweep(fn, direction, spread, lift, ns))
