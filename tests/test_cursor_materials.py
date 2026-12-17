"""Material behavior on invented collections. No browser, named presets or network."""
import base64
import copy
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "cursor-creator" / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    import cursors
    from material_analysis import analyze, atlas_brief, load_material, save_material, summary, validate_material
    from material_renderer import SIDE, material_look, paint
finally:
    sys.path.pop(0)


class SurfaceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.icons = self.root / "Unknown Finish"
        self.icons.mkdir()
        image = Image.new("RGB", (160, 160))
        image.putdata([(20, 92 + ((x + y) % 35), 206 + (x % 38)) if x % 32 >= 3 else (5, 5, 5)
                       for y in range(160) for x in range(160)])
        image.save(self.icons / "sample.png")
        self.image = image
        self.mask = Image.new("L", (SIDE, SIDE))
        ImageDraw.Draw(self.mask).polygon([(6, 6), (81, 64), (6, 87)], fill=255)

    def test_collection_name_is_not_a_renderer_key(self):
        other = self.root / "Unrelated"
        shutil.copytree(self.icons, other)
        first = analyze(self.icons)
        second = analyze(other)
        self.assertEqual(first["method"], "hybrid")
        self.assertGreater(len(first["tiles"]), 0)
        self.assertNotEqual(first["name"], second["name"])
        self.assertEqual(paint(self.mask, first, 0), paint(self.mask, second, 0))

    def test_replay_without_artwork(self):
        path = self.root / "surface.json"
        m = analyze(self.icons)
        save_material(path, m)
        self.icons.rename(self.root / "relocated")
        restored = load_material(path)
        self.assertEqual(summary(restored), summary(m))
        self.assertEqual(paint(self.mask, restored, 1), paint(self.mask, m, 1))
        self.assertNotIn(str(self.root), path.read_text())

    def test_texture_and_effects_are_visible(self):
        m = analyze(self.icons)
        m["structure"]["pattern"] = "cells"
        rendered = paint(self.mask, m, 2)
        self.assertNotEqual(rendered, paint(self.mask, m, 0))
        alternate = copy.deepcopy(m)
        alternate["surface"]["textureStrength"] = 0
        self.assertNotEqual(rendered, paint(self.mask, alternate, 2))
        alternate = copy.deepcopy(m)
        outputs = set()
        for pattern in ("cells", "grain", "weave", "stripes", "smooth"):
            alternate["structure"]["pattern"] = pattern
            outputs.add(paint(self.mask, alternate, 1))
        self.assertEqual(len(outputs), 5)
        self.assertGreater(len(Image.open(io.BytesIO(base64.b64decode(rendered))).getcolors(65536)), 100)
        self.assertNotEqual(rendered, paint(self.mask, analyze(self.icons, "extract"), 2))

    def test_flat_art_and_explicit_extraction(self):
        Image.new("RGB", (64, 64), "white").save(self.icons / "sample.png")
        m = analyze(self.icons)
        self.assertEqual((m["method"], m["tiles"]), ("procedural", []))
        with self.assertRaises(ValueError):
            analyze(self.icons, "extract")

    def test_external_atlas(self):
        file = self.root / "atlas.png"
        self.image.save(file)
        material = validate_material(analyze(self.icons, texture=file, layout=2))
        self.assertEqual((material["textureSource"], material["method"]), ("external", "texture"))
        self.assertEqual(len(material["tiles"]), 4)
        self.assertNotEqual(paint(self.mask, material, 1), paint(self.mask, analyze(self.icons), 1))
        Image.new("RGBA", (160, 160)).save(file)
        with self.assertRaises(ValueError):
            analyze(self.icons, texture=file)
        with self.assertRaises(ValueError):
            analyze(self.icons, "texture")

    def test_offline_brief_is_square_and_text_only(self):
        source = analyze(self.icons)
        route = self.root / "route.json"
        target = self.root / "brief.json"
        config = dict(api="runway", provider="Runway API", unit="credits", model="gen4_image")
        route.write_text(json.dumps(dict(config, resolution="1920x1080")))
        with self.assertRaises(ValueError):
            atlas_brief(source, route, target)
        route.write_text(json.dumps(dict(config, resolution="1024x1024")))
        atlas_brief(source, route, target)
        brief = json.loads(target.read_text())
        self.assertEqual(brief["total"], 1)
        self.assertIn(source["palette"]["primary"], brief["prompt"])
        self.assertNotIn(source["name"], brief["prompt"])
        self.assertNotIn("tiles", brief)
        with self.assertRaises(ValueError):
            atlas_brief(source, route, target)

    def test_invalid_input_rejected_before_render(self):
        source = analyze(self.icons)
        for key, bad in (("name", "../escape"), ("name", "con"), ("tiles", ["invalid"]),
                         ("method", "unknown"), ("detail", "unknown"), ("tiles", [])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_material({**source, key: bad})
        for key, bad in (("palette", 'url("https://example.invalid")'), ("geometry", float("nan")),
                         ("lighting", "<image>"), ("surface", -1)):
            m = copy.deepcopy(source)
            m[key][next(iter(m[key]))] = bad
            with self.assertRaises(ValueError):
                validate_material(m)

    def test_mask_reuse_and_stable_geometry(self):
        m = material_look(analyze(self.icons))
        arrow = cursors.draw("Arrow", form="modern")
        jobs = [("a", m, arrow), ("b", m, cursors.draw("AppStarting", 12, form="modern"))]
        rgba = Image.new("RGBA", self.mask.size, "white")
        rgba.putalpha(self.mask)
        def fake(items, **kwargs):
            self.assertEqual(len(items), 1)
            return {items[0][0]: rgba}
        with patch("material_renderer.render", side_effect=fake):
            surface = cursors.surface_factory(jobs)
        self.assertEqual(surface(m, arrow, 32), surface(m, jobs[1][2], 32))
        self.assertEqual(arrow.hotspot, jobs[1][2].hotspot)
        self.assertIn("data:image/png;base64,", cursors.svg(arrow, m, 32, surface(m, arrow, 32)))

    def test_profile_build_and_stale_selection(self):
        m = analyze(self.icons)
        path = self.root / "material.json"
        save_material(path, m)
        dest = self.root / "result"
        def invoke(cmd, *extra):
            with patch.object(sys, "argv", ["cursors", cmd, "--root", str(dest), "--material", str(path), *extra]):
                cursors.main()
        def render(jobs, sizes=cursors.SIZES):
            tiles = {n: Image.new("RGBA", (n, n), "#222222") for n in sizes}
            return {key: tiles for key, _, _ in jobs}
        with patch.object(cursors, "render_drawings", side_effect=render):
            invoke("build")
        invoke("check")
        stored = list(dest.rglob("material.json"))
        self.assertEqual(len(stored), 1)
        self.assertEqual(json.loads(stored[0].read_text()), m)
        m["surface"]["gloss"] = .01
        save_material(path, m)
        with self.assertRaisesRegex(ValueError, "Material differs"):
            invoke("check")
