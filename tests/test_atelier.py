"""Atelier drawings, composable finishes and isolated exports."""

import contextlib
import io
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/icon-creator/scripts"))
import engine
import finishes
import folder_icons as fi
import paths
import prototype
import styles_atelier

STYLES = ("vesper", "cassette", "mosaic")
EFFECTS = ("patine", "laque")
ENTRY = {"emblem": "text", "color": "#ce453e", "shape": "file"}


def render(items, *args, **kwargs):
    result = {}
    for key, n, svg in items:
        ET.fromstring(svg)
        image = Image.new("RGBA", (n, n))
        d = ImageDraw.Draw(image)
        d.rounded_rectangle((1, 1, n - 2, n - 2), n // 4, "#714125")
        d.ellipse((n // 4, n // 4, 3 * n // 4, 3 * n // 4), fill="#f3e7d0")
        result[key] = image
    return result


class AtelierTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr, paths, "_current", paths._current)
        self.root = paths.set_root(Path(tmp.name))
        self.series = {
            "styles": ["flat"],
            "style": "flat",
            "icons": {"Report": ENTRY},
            "imports": {s: {"icons": {"Report": "ignored.png"}} for s in STYLES},
        }
        fi.save_series(self.root, self.series)

    def optics(self):
        try:
            return finishes.optics(self.root)
        except RuntimeError as err:
            if "NumPy" in str(err):
                self.skipTest(str(err))
            raise

    def cli(self, *args):
        argv = ["folder_icons.py", "--root", str(self.root), *args]
        with patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
            fi.main()

    def test_available_without_blender(self):
        self.assertEqual(set(styles_atelier.STYLES), set(STYLES))
        self.assertTrue(set(STYLES).isdisjoint(fi.BLENDER_STYLES))
        self.assertTrue(set(STYLES) <= set(fi.offered_styles(self.root)))
        self.assertTrue(set(STYLES) <= finishes.BASES)
        self.assertEqual(
            finishes.parse_layers(["Patine:0.6", "Laque"], []),
            (list(EFFECTS), {"patine": 0.6}),
        )
        self.assertEqual(finishes.resolve("vesper", "patine+laque"), "vesper-patine-laque")
        with self.assertRaises(ValueError):
            finishes.resolve("mosaic", "eclat")

    @patch("finishes.optics", side_effect=AssertionError("unexpected NumPy dependency"))
    def test_vector_ink_and_compact_drawings(self, unused):
        jobs = [(s, "Report", ENTRY) for s in STYLES[:2]]
        models = fi.prepare_objects(self.root, jobs, self.series["imports"])
        for obj in models.values():
            small, large = obj.svg(16), obj.svg(256)
            for svg in (small, large):
                ET.fromstring(svg)
                self.assertIn('id="mark"', svg)
                self.assertNotIn("<image", svg)
                self.assertNotIn(".png", svg)
            self.assertLess(len(small), len(large))
        self.assertNotEqual(models["vesper", "Report"].svg(48), models["cassette", "Report"].svg(48))

    def test_artwork_validation_and_fingerprint(self):
        svg = self.root / "brand.svg"
        spec = {
            "vesper": {
                "art": {"Report": "local:brand"},
                "art_sources": {"local": {"dir": ".", "file": "{name}.svg"}},
            }
        }
        job = [("vesper", "Report", ENTRY)]

        def load():
            return fi.prepare_objects(self.root, job, spec)["vesper", "Report"]

        svg.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M1 1L4 2V20Z"/></svg>',
            encoding="utf-8",
        )
        first = load()
        self.assertIn("M1 1L4 2V20Z", first.svg(48))
        svg.write_text(svg.read_text().replace("L4", "L14"), encoding="utf-8")
        self.assertNotEqual(first.folder, load().folder)
        svg.write_text('<svg viewBox="0 0 24 24"><image href="test.png"/></svg>', encoding="utf-8")
        with self.assertRaises(ValueError):
            load()

    @patch("engine.render", side_effect=render)
    def test_shared_source_and_full_strength_range(self, draw):
        op = self.optics()
        for style in STYLES:
            keys = [style, style + "-patine-laque", style + "-laque-patine"]
            jobs = [(s, "Report", ENTRY) for s in keys]
            result = prototype.render_icons(fi, self.root, jobs, [16, 48, 96])
            for n in (16, 48, 96):
                base, forward, reverse = [result[s, "Report"][n] for s in keys]
                self.assertNotEqual(forward.tobytes(), reverse.tobytes())
                self.assertEqual(base.getchannel("A").tobytes(), forward.getchannel("A").tobytes())
                self.assertEqual(base.size, (n, n))
            self.assertEqual(draw.call_count, 1)
            draw.reset_mock()
        for effect in EFFECTS:
            a = op.apply(base, effect, 1)
            b = op.apply(base, effect, 2)
            self.assertNotEqual(a.tobytes(), b.tobytes())
            self.assertEqual(b.getchannel("A").tobytes(), base.getchannel("A").tobytes())

    @patch("engine.render", side_effect=render)
    def test_new_standalone_exports_and_cache(self, draw):
        self.optics()
        for style in STYLES:
            self.cli("Report", "--style", style, "--png", "128")
            file = self.root / style / "Report.ico"
            self.assertEqual(sorted(engine.read_ico(file)), list(engine.FOLDER_SIZES))
            with Image.open(file.parent / "PNG/Report.png") as im:
                self.assertEqual(im.size, (128, 128))
            draw.reset_mock()
            self.cli("Report", "--style", style, "--png", "128")
            draw.assert_not_called()
        self.cli("Report", "--style", "mosaic", "--effect", "laque:.4+patine:.6")
        self.assertTrue((self.root / "mosaic-laque-patine/Report.ico").is_file())
        self.assertEqual(fi.load_series(self.root), self.series)
        self.assertFalse((self.root / "flat").exists())
