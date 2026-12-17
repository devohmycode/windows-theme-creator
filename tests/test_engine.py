# -*- coding: utf-8 -*-
"""Unit tests for engine.py: OKLCH colors, contrast, and ICO read/write/inspect."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "icon-creator" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import engine  # noqa: E402


class TestColors(unittest.TestCase):
    def test_hex_rgb_roundtrip(self):
        for color in ("#000000", "#FFFFFF", "#3E63DD", "#E5484D", "#30A46C"):
            self.assertEqual(engine.rgb_hex(engine.hex_rgb(color)), color)

    def test_oklch_roundtrip(self):
        for color in ("#3E63DD", "#E5484D", "#30A46C", "#F5B640"):
            L, C, h = engine.oklch(color)
            back = engine.from_oklch(L, C, h)
            r1, g1, b1 = (round(v * 255) for v in engine.hex_rgb(color))
            r2, g2, b2 = (round(v * 255) for v in engine.hex_rgb(back))
            self.assertLessEqual(max(abs(r1 - r2), abs(g1 - g2), abs(b1 - b2)), 2)

    def test_from_oklch_clamps_out_of_gamut(self):
        out = engine.from_oklch(0.95, 0.4, 140.0)
        self.assertRegex(out, r"^#[0-9A-F]{6}$")

    def test_mix_endpoints(self):
        self.assertEqual(engine.mix("#3E63DD", "#E5484D", 0.0), "#3E63DD")
        self.assertEqual(engine.mix("#3E63DD", "#E5484D", 1.0), "#E5484D")

    def test_contrast_share(self):
        black = Image.new("RGBA", (16, 16), (0, 0, 0, 255))
        white = Image.new("RGBA", (16, 16), (255, 255, 255, 255))
        empty = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
        self.assertAlmostEqual(engine.contrast_share(black, (255, 255, 255)), 1.0)
        self.assertAlmostEqual(engine.contrast_share(white, (255, 255, 255)), 0.0)
        self.assertAlmostEqual(engine.contrast_share(empty, (255, 255, 255)), 0.0)


class TestIcoFormat(unittest.TestCase):
    def test_write_read_inspect_ico(self):
        sizes = (16, 32, 48, 256)
        images = {}
        for s in sizes:
            im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            for y in range(2, s - 2):
                for x in range(2, s - 2):
                    im.putpixel((x, y), (62, 99, 221, 255))
            images[s] = im

        with tempfile.TemporaryDirectory() as tmp:
            ico = Path(tmp) / "Sample.ico"
            engine.write_ico(ico, images)
            entries = engine.inspect_ico(ico)
            self.assertEqual([(w, h, fmt) for w, h, _, fmt, _ in entries],
                             [(16, 16, "BMP"), (32, 32, "BMP"), (48, 48, "BMP"), (256, 256, "PNG")])
            loaded = engine.read_ico(ico)
            self.assertEqual(sorted(loaded), list(sizes))
            for s in sizes:
                self.assertEqual(loaded[s].tobytes(), images[s].tobytes())

    def test_write_ico_rejects_oversized_image(self):
        big = Image.new("RGBA", (512, 512), (255, 0, 0, 255))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                engine.write_ico(Path(tmp) / "Bad.ico", {512: big})

    def test_dib_block_and_mask_exact_bit_layout(self):
        import random
        rng = random.Random(123)
        for w in (1, 7, 16, 20, 24, 30, 31, 32, 33, 40, 48, 64, 96):
            im = Image.new("RGBA", (w, w))
            im.putdata([
                (rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255),
                 0 if rng.random() < 0.4 else rng.randint(1, 255))
                for _ in range(w * w)
            ])
            block = engine.dib_block(im)
            row = (w + 31) // 32 * 4
            expected_mask = bytearray(row * w)
            alpha = im.getchannel("A").transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes()
            for y in range(w):
                for x in range(w):
                    if alpha[y * w + x] == 0:
                        expected_mask[y * row + x // 8] |= 0x80 >> (x % 8)
            color_bytes = w * w * 4
            self.assertEqual(block[40 + color_bytes:], bytes(expected_mask), f"AND mask mismatch at width {w}")


class TestPackingAndSupersampling(unittest.TestCase):
    def test_adaptive_supersample(self):
        self.assertEqual(engine.supersample_for(16), 4)
        self.assertEqual(engine.supersample_for(64), 4)
        self.assertEqual(engine.supersample_for(96), 2)
        self.assertEqual(engine.supersample_for(256), 2)
        self.assertEqual(engine.supersample_for(256, 4), 4)
        self.assertEqual(engine.supersample_for(16, 1), 1)

    def test_2d_packing_no_overlap_and_compact(self):
        items = [((i, s), s, "<svg/>") for i in range(11) for s in engine.FOLDER_SIZES]
        batches = engine._pack_batches(items)
        # All 11 full icons (99 SVGs) must pack into a single <= 4096x4096 sheet.
        self.assertEqual(len(batches), 1)
        sheet_w, sheet_h, placed = batches[0]
        self.assertLessEqual(sheet_w, engine.SHEET_MAX)
        self.assertLessEqual(sheet_h, engine.SHEET_MAX)
        self.assertEqual(len(placed), len(items))
        rects = [(x, y, x + n * k, y + n * k) for _, n, k, x, y, _ in placed]
        for i, (ax0, ay0, ax1, ay1) in enumerate(rects):
            self.assertGreaterEqual(ax0, 0)
            self.assertGreaterEqual(ay0, 0)
            self.assertLessEqual(ax1, sheet_w)
            self.assertLessEqual(ay1, sheet_h)
            for bx0, by0, bx1, by1 in rects[i + 1:]:
                overlaps = not (ax1 <= bx0 or bx1 <= ax0 or ay1 <= by0 or by1 <= ay0)
                self.assertFalse(overlaps, "packed SVG rectangles overlap")

    def test_renderer_selection(self):
        self.assertEqual(engine.renderer("browser"), "browser")
        self.assertEqual(engine.renderer("auto"), "browser")   # resvg only when asked
        with self.assertRaises(ValueError):
            engine.renderer("invalid-backend")

    @unittest.skipUnless(engine.has_resvg(), "resvg-py not installed")
    def test_resvg_renders_exact_size_and_alpha(self):
        svg = '<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 32 32">' \
              '<rect x="4" y="4" width="24" height="24" rx="4" fill="#3E63DD"/></svg>'
        out = engine.render([("a", 32, svg), ("b", 48, svg)], backend="resvg")
        self.assertEqual(out["a"].size, (32, 32))
        self.assertEqual(out["b"].size, (48, 48))
        self.assertEqual(out["a"].getpixel((0, 0))[3], 0)
        self.assertEqual(out["a"].getpixel((16, 16)), (62, 99, 221, 255))


if __name__ == "__main__":
    unittest.main()
