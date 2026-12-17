# -*- coding: utf-8 -*-
"""Verifies that every built-in style generates valid SVG XML for all shapes and sizes."""
from __future__ import annotations

import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "icon-creator" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import engine  # noqa: E402
import folder_icons  # noqa: E402
import paths  # noqa: E402


class TestStylesSvg(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls._tmp.name)
        (cls.root / "_source").mkdir(parents=True, exist_ok=True)
        (cls.root / "_source" / "series.json").write_text('{"style": "obsidian", "icons": {}}', encoding="utf-8")
        paths.set_root(cls.root)
        cls.emblem = folder_icons.find_emblem(cls.root, "text")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_all_styles_shapes_sizes_valid_xml(self):
        for style in folder_icons.STYLES:
            for shape in folder_icons.SHAPES:
                for size in engine.FOLDER_SIZES:
                    with self.subTest(style=style, shape=shape, size=size):
                        svg = folder_icons.icon_svg(size, style, "#3E63DD", self.emblem, shape, "Text")
                        root = ET.fromstring(svg)
                        self.assertEqual(root.get("width"), str(size))
                        self.assertEqual(root.get("height"), str(size))
                        self.assertEqual(root.get("viewBox"), f"0 0 {size} {size}")

    def test_tiles_span_95_percent_of_the_cell(self):
        import styles_squircle
        self.assertEqual({n: engine.tile_margin(n) for n in engine.FOLDER_SIZES},
                         {16: 1, 20: 1, 24: 1, 32: 1, 40: 1, 48: 1, 64: 2, 96: 2, 256: 6})
        for n in engine.FOLDER_SIZES:
            m = engine.tile_margin(n)
            with self.subTest(size=n):
                self.assertEqual(folder_icons.TILE_GEOMETRY[n][0], m)
                self.assertEqual(folder_icons.face_of("drive", n)[:2], (m, n - m))
                self.assertEqual(styles_squircle.GEOMETRY[n][2], n - 2 * m)
                if n >= 32:
                    _, _, top, bottom, *_ = folder_icons.FILE_GEOMETRY[n]
                    self.assertEqual((top, bottom), (m, n - m))

    def test_folder_styles_keep_the_folder_shape(self):
        self.assertEqual(folder_icons.FOLDER_STYLES, {"dunes", "bokeh"})
        for style in folder_icons.FOLDER_STYLES:
            with self.subTest(style=style):
                folder = folder_icons.icon_svg(48, style, "#3E63DD", self.emblem, "folder", "Text")
                tile = folder_icons.icon_svg(48, style, "#3E63DD", self.emblem, "tile", "Text")
                self.assertIn(f'd="{folder_icons.back_path(48, geo=(1, 47, 3, 8, 14, 45, 18, 23, 4, 9))}"', folder)
                self.assertNotIn('id="foc-48"', tile)
        other = folder_icons.icon_svg(48, "flat", "#3E63DD", self.emblem, "folder", "Text")
        self.assertEqual(other, folder_icons.icon_svg(48, "flat", "#3E63DD", self.emblem, "tile", "Text"))

    def test_coin3d_without_blender_render(self):
        svg = folder_icons.icon_svg(48, "coin3d", "#3E63DD", self.emblem, "file", "Text")
        self.assertNotIn("<image", svg)
        self.assertIn("rdw-48", svg)

    def test_hue_sweeps_draw_three_masked_layers(self):
        import styles_hues
        for style in styles_hues.SWEEPS:
            with self.subTest(style=style):
                self.assertTrue(folder_icons.STYLES[style][0].endswith(styles_hues.NOTE))
                svg = folder_icons.icon_svg(48, style, "#3E63DD", self.emblem, "file", "Text")
                ET.fromstring(svg)
                for k in "abc":
                    self.assertIn(f'id="hum-48{k}"', svg)
                self.assertEqual(svg.count("mix-blend-mode:plus-lighter"), 2)

    def test_all_builtin_emblems_load_and_render_valid_xml(self):
        emblem_dir = Path(__file__).resolve().parents[1] / "skills" / "icon-creator" / "assets" / "emblems"
        names = sorted(p.name for p in emblem_dir.iterdir() if p.is_dir() and not p.name.startswith("_"))
        self.assertGreaterEqual(len(names), 11)
        for name in names:
            with self.subTest(emblem=name):
                emb = folder_icons.find_emblem(self.root, name)
                for px in (16, 20, 24):
                    self.assertIn(px, emb.pixels, f"{name} missing {px} px pattern")
                for size in (16, 48, 256):
                    svg = folder_icons.icon_svg(size, "flat", "#3E63DD", emb, "folder", name.title())
                    ET.fromstring(svg)


if __name__ == "__main__":
    unittest.main()
