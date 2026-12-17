"""Exercise the standalone theme designer without network or Windows changes."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

SKILL = Path(__file__).resolve().parents[1] / "skills/theme-designer"
sys.path.insert(0, str(SKILL / "scripts"))
import design  # noqa: E402


class ThemeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.example = SKILL / "assets" / "brief.json"
        self.brief = design.read(self.example)
        self.source = design.inspect(None)[0]

    def test_text_profile_and_contrast(self):
        profile = design.build(self.brief, self.source)
        self.assertEqual(self.brief, design.read(self.example))
        self.assertEqual(profile["source"]["kind"], "description")
        self.assertEqual(design.contrast("#000000", "#FFFFFF"), 21)
        for group in design.validate(profile).values():
            self.assertEqual(len(group), 7)
            for pair, ratio in group.items():
                self.assertGreaterEqual(ratio, 3 if pair.startswith("accent/") else 4.5)

    def test_palette_extremes(self):
        for palette in (["#000000", "#010101"], ["#FEFEFE", "#FFFFFF"],
                        ["#00FF00", "#FF0000"], ["#000000", "#FFFFFF"]):
            profile = design.build(dict(self.brief, palette=palette, accent=palette[0]), self.source)
            design.validate(profile)

    def test_invalid_profiles(self):
        for key, value in [("version", "2.0"), ("preferred", "any"), ("name", " "),
                           ("palette", ["#aabbcc", "#AABBCC"]), ("extra", True)]:
            p = design.build(self.brief, self.source)
            p[key] = value
            with self.assertRaises(ValueError):
                design.validate(p)
        with self.assertRaises(ValueError):
            design.build(dict(self.brief, style=dict(self.brief["style"], radiusPx=True)), self.source)
        with self.assertRaises(ValueError):
            design.build(dict(self.brief, palette=["red", "#000000"]), self.source)
        with self.assertRaisesRegex(ValueError, "text on surface"):
            design.build(dict(self.brief, variants={"dark": {"text": "#000000"}}), self.source)

    def test_readable_overrides_preserved(self):
        overrides = {"light": {"text": "#000000"}, "dark": {"text": "#FDFDFD"}}
        result = design.build(dict(self.brief, variants=overrides), self.source)
        for variant in overrides:
            self.assertEqual(result["variants"][variant]["text"], overrides[variant]["text"])
        self.assertEqual(len(overrides["dark"]), 1)

    def test_icon_sampling(self):
        png = self.root / "PNG"
        png.mkdir()
        Image.new("RGB", (64, 64), "red").save(self.root / "A.ico")
        self.assertEqual(design.inspect(self.root / "A.ico")[0]["colors"], ["#FF0000"])
        img = Image.new("RGBA", (16, 16), (0, 255, 0, 0))
        img.putpixel((3, 5), (0, 0, 255, 255))
        img.save(png / "A.png")
        result = design.inspect(self.root)[0]
        self.assertEqual(result, dict(kind="icons", samples=1, colors=["#0000FF"]))
        for index in range(35):
            Image.new("RGB", (10, 10), (index, 0, 0)).save(png / f"x{index}.png")
        self.assertEqual(design.inspect(self.root)[0]["samples"], 24)
        self.assertEqual(design.inspect(self.root)[0], design.inspect(self.root)[0])

    def test_reference_image_and_comparison(self):
        src = self.root / "private.png"
        img = Image.new("RGB", (16, 16), "black")
        img.paste("white", (0, 0, 8, 8))
        img.save(src)
        del self.brief["palette"], self.brief["accent"]
        self.brief["name"] = "</script><script>unexpected()</script>"
        second = self.root / "other.json"
        second.write_text(json.dumps(self.brief))
        output = self.root / "comparison"
        with contextlib.redirect_stdout(io.StringIO()):
            design.export([self.example, second], src, None, output)
        a, b = [design.read(output / n / "theme.json") for n in ("01", "02")]
        self.assertEqual(a["source"], b["source"])
        self.assertEqual(b["palette"], ["#000000", "#FFFFFF"])
        self.assertNotEqual(a["palette"], b["palette"])
        html = (output / "index.html").read_text("utf-8")
        self.assertIn("data:image/jpeg;base64,", html)
        self.assertNotIn("private.png", html)
        self.assertNotIn(self.brief["name"], html)
        with self.assertRaises(FileExistsError):
            design.export([self.example], None, None, output)
        with self.assertRaisesRegex(ValueError, "distinct names"):
            design.export([self.example]*2, None, None, self.root / "unused")

    def test_no_visible_colors(self):
        image = self.root / "empty.png"
        Image.new("RGBA", (12, 12)).save(image)
        with self.assertRaisesRegex(ValueError, "visible"):
            design.inspect(image)


if __name__ == "__main__":
    unittest.main()
