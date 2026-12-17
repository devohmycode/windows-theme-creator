# -*- coding: utf-8 -*-
"""The style clone (theme_from_source.py clone): measurements recovered from a synthetic model
drawn with known parameters, the theme format's plate/layers/sizes, and, with a browser, the
built-in style onyx written as data, and a whole clone run."""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "icon-creator" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from PIL import Image, ImageDraw  # noqa: E402

import clone_measure as cm  # noqa: E402
import theme_plate  # noqa: E402
import themes  # noqa: E402

KNOWN = {"margin": 0.03, "ratio": 0.27, "top": (40, 40, 40), "bottom": (12, 12, 12), "rim": 0.25,
         "emblem": (235, 235, 235), "ring": (90, 200, 255)}


def lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def synthetic(n: int = 256, ring: bool = False) -> Image.Image:
    """A model icon: a plate with the engine's quadratic corners, a vertical gradient, a 1 px
    white rim at a known opacity, a light star-shaped emblem with a hole, and an orbit."""
    ss = 4
    N = n * ss
    p = {"margin": KNOWN["margin"], "ratio": KNOWN["ratio"]}
    x, y, w, h, _ = theme_plate.box(p, n)
    mask = Image.new("L", (N, N))
    ImageDraw.Draw(mask).polygon([(a * ss, b * ss) for a, b in theme_plate.outline_points(p, n, 48)], fill=255)
    grad = Image.new("RGB", (N, N))
    gd = ImageDraw.Draw(grad)
    for yy in range(N):
        t = min(1.0, max(0.0, (yy / ss - y) / h))
        gd.line([(0, yy), (N, yy)], fill=lerp(KNOWN["top"], KNOWN["bottom"], t))
    im = Image.new("RGBA", (N, N))
    im.paste(grad, (0, 0), mask)
    # the rim: the outline one pixel in, white at a known opacity
    inner = Image.new("L", (N, N))
    q = {"margin": KNOWN["margin"] + 1 / n, "ratio": (KNOWN["ratio"] * min(w, h) - 1) / (min(w, h) - 2)}
    ImageDraw.Draw(inner).polygon([(a * ss, b * ss) for a, b in theme_plate.outline_points(q, n, 48)], fill=255)
    band = Image.eval(Image.composite(Image.new("L", (N, N), 0), mask, inner), lambda v: round(v * KNOWN["rim"]))
    im.paste(Image.new("RGBA", (N, N), (255, 255, 255, 255)), (0, 0), band)
    d = ImageDraw.Draw(im)
    cx, cy = n / 2 * ss, n / 2 * ss
    star = []
    for k in range(10):
        r = (0.32 if k % 2 == 0 else 0.16) * n * ss
        a = math.pi * k / 5 - math.pi / 2
        star.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    d.polygon(star, fill=KNOWN["emblem"] + (255,))
    d.ellipse((cx - 0.06 * N, cy - 0.06 * N, cx + 0.06 * N, cy + 0.06 * N), fill=lerp(KNOWN["top"], KNOWN["bottom"], 0.5) + (255,))
    if ring:
        L = {"cx": 0.5, "cy": 0.62, "rx": 0.46, "ry": 0.16, "width": 0.05, "taper": 0.05, "angle": -12}
        side = min(w, h)
        pts = cm.ribbon_points(L, "front", n, side, (x, y))
        d.polygon([(a * ss, b * ss) for a, b in pts], fill=KNOWN["ring"] + (255,))
    return im.resize((n, n), Image.BOX)       # no ringing: a renderer's anti-aliasing


class TestMeasurements(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.im = synthetic()
        cls.seg = cm.segment(cls.im)

    def test_segmentation_finds_the_emblem_and_its_hole(self):
        n = self.seg["n"]
        self.assertGreater(cm.count(self.seg["emblem"]), 0.05 * n * n)
        self.assertFalse(self.seg["emblem"][(n // 2) * n + n // 2], "the hole in the emblem's middle stays background")
        self.assertEqual(cm.count(self.seg["decor"]), 0)

    def test_outline_is_recovered(self):
        o = cm.fit_outline(self.im, self.seg)
        self.assertEqual(o["corner"], "quadratic")
        self.assertAlmostEqual(o["ratio"], KNOWN["ratio"], delta=0.02)
        for m in o["margin"]:
            self.assertAlmostEqual(m * 256, KNOWN["margin"] * 256, delta=0.6)

    def test_fill_stops_are_recovered(self):
        o = cm.fit_outline(self.im, self.seg)
        fill = cm.fit_fill(self.seg, o["margin"])
        self.assertIsInstance(fill, dict)
        top = cm.hex_lab("#%02X%02X%02X" % KNOWN["top"])
        bottom = cm.hex_lab("#%02X%02X%02X" % KNOWN["bottom"])
        self.assertLess(100 * cm.dist(cm.fill_lab_at(fill, 0.0), top), 2.0)
        self.assertLess(100 * cm.dist(cm.fill_lab_at(fill, 1.0), bottom), 2.0)

    def test_rim_is_found(self):
        o = cm.fit_outline(self.im, self.seg)
        fill = cm.fit_fill(self.seg, o["margin"])
        rim = cm.fit_rim(self.seg, o["margin"], fill)
        self.assertIsNotNone(rim)
        self.assertEqual(rim["color"], "#FFFFFF")
        self.assertGreater(rim["top"], 0.08)

    def test_emblem_box_is_centered(self):
        o = cm.fit_outline(self.im, self.seg)
        b = cm.emblem_box(self.seg, o["margin"])
        self.assertLess(abs(b["center"][0]), 0.02)
        self.assertAlmostEqual(b["box"], 0.64 / (1 - 2 * KNOWN["margin"]), delta=0.05)

    def test_orbit_becomes_a_ribbon(self):
        im = synthetic(ring=True)
        seg = cm.segment(im)
        o = cm.fit_outline(im, seg)
        self.assertGreater(cm.count(seg["decor"]), 0)
        fits = cm.fit_decor(seg, o["margin"])
        ribbons = [f for f in fits if f["layer"]["type"] == "ribbon"]
        self.assertTrue(ribbons, fits)
        L = ribbons[0]["layer"]
        self.assertAlmostEqual(L["cx"], 0.5, delta=0.06)
        self.assertAlmostEqual(L["rx"], 0.46, delta=0.08)
        self.assertGreater(ribbons[0]["iou"], 0.6)

    def test_stops_fit_a_three_part_curve(self):
        ts = [k / 40 for k in range(41)]
        vs = [(0.2 + 0.4 * t, 0, 0) if t < 0.5 else (0.4 - 0.2 * (t - 0.5), 0, 0) for t in ts]
        stops = cm.fit_stops(ts, vs, tol=0.004)
        self.assertLessEqual(len(stops), 4)
        self.assertTrue(any(abs(o - 0.5) < 0.05 for o, _ in stops))


class TestThemeFormat(unittest.TestCase):
    def test_example_themes_validate(self):
        for name in ("onyxdata", "sapphiredata"):
            spec = json.loads((SCRIPTS.parent / "assets" / "themes" / name / "theme.json").read_text(encoding="utf-8"))
            themes.validate(spec)

    def test_bad_plate_and_layers_are_reported(self):
        spec = {"name": "bad", "plate": {"margin": [0.1, 0.1], "corner": "round", "fill": {"stops": [[0, "#FFF"]]}},
                "layers": [{"type": "ribbon", "rx": 0.4}, {"type": "radial"}], "sizes": {"x": {}}}
        with self.assertRaises(ValueError) as e:
            themes.validate(spec)
        text = str(e.exception)
        for part in ("plate.margin", "plate.corner", "plate.fill.stops", "layers[0]: a ribbon needs ry",
                     "layers[1]: a radial layer needs stops", "sizes:"):
            self.assertIn(part, text)

    def test_sizes_take_the_nearest_size(self):
        spec = {"name": "t", "plate": {"margin": 0.05}, "sizes": {"16": {"plate": {"margin": 0.0625}},
                                                                 "256": {"plate": {"margin": 0.02}}}}
        self.assertEqual(themes.settings(spec, "tile", 20)["plate"]["margin"], 0.0625)
        self.assertEqual(themes.settings(spec, "tile", 96)["plate"]["margin"], 0.02)


def _has_browser() -> bool:
    import engine
    try:
        return engine.browser().is_file()
    except SystemExit:
        return False


@unittest.skipUnless(sys.platform == "win32" and _has_browser(), "requires Windows and headless Edge/Chrome")
class TestWithBrowser(unittest.TestCase):
    def test_builtin_styles_written_as_data_render_the_same(self):
        import folder_icons as fi
        from engine import render
        with tempfile.TemporaryDirectory() as tmp:
            for builtin, data in (("onyx", "onyxdata"),):
                shutil.copytree(SCRIPTS.parent / "assets" / "themes" / data, Path(tmp) / "themes" / data)
                spec = themes.load_all(Path(tmp))[data]
                fi.STYLES[data] = ("", themes.style_for(spec, vars(fi)))
                emb = fi.find_emblem(Path(tmp), "gear")
                items = [((st, shape, n), n, fi.icon_svg(n, st, "#3E63DD", emb, shape))
                         for st in (builtin, data) for shape in ("tile", "file", "drive") for n in (16, 32, 48, 256)]
                out = render(items)
                for shape in ("tile", "file", "drive"):
                    for n in (16, 32, 48, 256):
                        a, b = out[(builtin, shape, n)], out[(data, shape, n)]
                        la, lb = cm.labs(a), cm.labs(b)
                        aa, ab = cm.alphas(a), cm.alphas(b)
                        des = [100 * cm.dist(la[p], lb[p]) for p in range(n * n) if aa[p] > 8 or ab[p] > 8]
                        self.assertLess(sum(des) / len(des), 1.0, f"{data} {shape} {n}")

    def test_clone_recovers_a_synthetic_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp) / "model"
            model.mkdir()
            big = synthetic(256)
            for n in (16, 32, 48, 256):
                (big if n == 256 else synthetic(n)).save(model / f"{n}.png")
            r = subprocess.run([sys.executable, str(SCRIPTS / "theme_from_source.py"), "clone", str(model),
                                "--name", "synth", "--root", tmp], capture_output=True, text=True, timeout=900)
            self.assertIn(r.returncode, (0, 4), r.stdout + r.stderr)
            folder = Path(tmp) / "themes" / "synth"
            self.assertTrue((folder / "clone.png").is_file())
            spec = json.loads((folder / "theme.json").read_text(encoding="utf-8"))
            self.assertAlmostEqual(spec["sizes"]["256"]["plate"]["ratio"], KNOWN["ratio"], delta=0.02)
            fit = spec["fit"]
            self.assertTrue(fit["passed"], json.dumps(fit["failing"]))


if __name__ == "__main__":
    unittest.main()
