"""Exercise pattern discovery and rendering on synthetic, unnamed collections."""
import copy
import math
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image, ImageChops, ImageDraw

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "cursor-creator" / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    from material_analysis import analyze, load_material, save_material
    from pattern_analysis import detect
    from pattern_engine import anchors, decorate, repeat_limit
    from pattern_geometry import validate_pattern
    from roles import draw
    from material_renderer import material_look, surface_factory
finally:
    sys.path.pop(0)


def layer(primitive, **fields):
    return {"id": "test", "primitive": primitive,
            "stroke": {"color": "outline", "width": .8}, **fields}


class GeometryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "anonymous"
        self.root.mkdir()
        self.mask = Image.new("L", (160, 160))
        ImageDraw.Draw(self.mask).rounded_rectangle((15, 15, 145, 145), 15, fill=255)
        self.base = Image.new("RGB", self.mask.size, "#002044")
        self.axis = {"type": "line", "from": [.5, 1], "to": [.5, -.5]}
        self.fan = layer(self.axis, anchor="base", align="inward",
                         transform={"type": "radialRepeat", "center": [.5, 1],
                                    "count": 11, "startAngle": -60, "endAngle": 60})

    def render(self, layers, size=128, role="Arrow", target="body"):
        spec = validate_pattern({"motifs": layers})
        spec["detail"] = "balanced"
        spec["palette"] = {"outline": "#FFC877"}
        return decorate(self.base, self.mask, spec, size, role, (1, 1), target)

    def artwork(self, shape="rays"):
        for i in range(5):
            image = Image.new("RGB", (144, 144), (12, 14 + i*4, 37))
            brush = ImageDraw.Draw(image)
            if shape == "rays":
                for angle in range(-65, 66, 13):
                    t = math.radians(angle)
                    brush.line((72, 136, 72 + 132*math.sin(t), 136 - 132*math.cos(t)),
                               fill="#FFCF74", width=3)
            if shape == "grid":
                for x in range(16, 135, 18):
                    brush.line((x, 0, x, 143), fill="white", width=2)
            brush.rectangle((10 + 20*i, 34, 24 + 20*i, 59), fill="#EEEEEE")
            image.save(self.root / f"{i}.png")

    def test_inference_independent_of_collection_name(self):
        self.artwork()
        layers, evidence = detect(self.root)
        self.assertAlmostEqual(evidence["convergence"]["origin"][0], .5, delta=.08)
        self.assertEqual(layers[0]["transform"]["type"], "radialRepeat")
        renamed = self.root.rename(self.root.with_name("something-else"))
        self.assertEqual(detect(renamed), (layers, evidence))

    def test_recurring_grid_and_stencil(self):
        self.artwork("grid")
        layers, evidence = detect(self.root)
        self.assertGreater(evidence["columns"], 3)
        self.assertEqual(layers[0]["primitive"]["type"], "grid")
        layers, _ = detect(self.root, extract=True)
        self.assertEqual(layers[0]["primitive"]["type"], "stencil")
        self.assertIsNotNone(ImageChops.difference(self.base, self.render(layers)).getbbox())

    def test_unrelated_emblems_do_not_become_a_motif(self):
        self.artwork("none")
        self.assertEqual(detect(self.root)[0], [])
        self.assertEqual(detect(self.root, extract=True)[0], [])

    def test_primitives_are_visible_and_clipped(self):
        a, b = [.17, .12], [.86, .84]
        points = [a, [.1, .9], b]
        for primitive in [
            self.axis, dict(type="rectangle", **{"from": a, "to": b}),
            dict(type="path", points=points), dict(type="polygon", points=points),
            dict(type="curve", points=points), dict(type="grid", columns=5, rows=3),
            dict(type="arc", center=[.5, .5], radius=.3, startAngle=45, endAngle=270),
            dict(type="circle", center=[.5, .5], radius=.4),
            dict(type="voronoi", points=points), dict(type="contour", inset=1),
            dict(type="wave", amplitude=.1, cycles=3, **{"from": a, "to": b}),
            dict(type="spiral", center=[.5, .5], radius=.4, turns=3)
        ]:
            with self.subTest(primitive=primitive["type"]):
                delta = ImageChops.difference(self.base, self.render([layer(primitive)]))
                self.assertIsNotNone(delta.getbbox())
                self.assertIsNone(ImageChops.multiply(delta.convert("L"), ImageChops.invert(self.mask)).getbbox())

    def test_transform_chain_is_repeatable(self):
        ops = [dict(type="repeat", delta=[.08, 0], count=3), dict(type="mirror", axis="x"),
               dict(type="rotate", angle=15), dict(type="scale", factor=.75),
               dict(type="offset", delta=[.02, .05]), dict(type="jitter", amount=.01)]
        spec = [layer(self.axis, transform=ops)]
        self.assertEqual(self.render(spec).tobytes(), self.render(spec).tobytes())
        curved = [layer(self.axis, transform=dict(type="warp", cycles=2, amplitude=.15))]
        self.assertNotEqual(self.render(curved).tobytes(), self.render(spec).tobytes())

    def test_mask_intersection_and_subtraction(self):
        gate = layer(dict(type="circle", center=[.5, .5], radius=.2), fill="outline")
        gate["id"] = "gate"
        gate["op"] = "intersect"
        self.assertNotEqual(self.render([self.fan, gate]).getpixel((80, 80)), self.base.getpixel((80, 80)))
        gate["op"] = "subtract"
        self.assertEqual(self.render([self.fan, gate]).getpixel((80, 80)), self.base.getpixel((80, 80)))

    def test_density_and_role_guards(self):
        self.assertLess(repeat_limit(100, 32, 1, .6), repeat_limit(100, 128, 1, .6))
        self.assertNotEqual(self.render([self.fan], 32).tobytes(), self.render([self.fan], 128).tobytes())
        self.fan.update(roles=["Hand"], minSize=64)
        self.assertEqual(self.render([self.fan]).tobytes(), self.base.tobytes())
        self.assertEqual(self.render([self.fan], 32, "Hand").tobytes(), self.base.tobytes())
        self.assertNotEqual(self.render([self.fan], 64, "Hand").tobytes(), self.base.tobytes())
        locations = anchors(self.mask, (1, 1))[0]
        self.assertLess(locations["top"][1], locations["base"][1])

    def test_saved_material_and_stationary_spinner_texture(self):
        self.artwork()
        original = analyze(self.root)
        path = self.root / "example.json"
        save_material(path, original)
        self.assertEqual(load_material(path), original)
        ring = copy.deepcopy(self.fan)
        ring.update(clip="spinner", anchor="center", align="fixed")
        original.update(motifs=[ring], ornament="faithful")
        save_material(path, original)
        look = material_look(load_material(path))
        # The animation path moves, its underlying pattern stays fixed.
        a, b = draw("Wait", 0, form="modern"), draw("Wait", 8, form="modern")
        surface = surface_factory([("a", look, a), ("b", look, b)])
        self.assertTrue(surface.ring(look, a, 64))
        self.assertEqual(surface.ring(look, a, 64), surface.ring(look, b, 64))

    def test_reject_unsafe_or_unbounded_input(self):
        for bad in [dict(stroke={"color": "url(file)", "width": 1}),
                    dict(primitive={"type": "svg", "data": "<svg/>"}),
                    dict(roles=["Unknown"]), dict(anchor="xxx"), dict(align="invalid"),
                    dict(transform=[self.fan["transform"]]*4),
                    dict(transform=dict(type="scale", factor=math.nan))]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_pattern({"motifs": [{**self.fan, **bad}]})
        with self.assertRaises(ValueError):
            validate_pattern({"motifs": [self.fan, self.fan]})
