"""Exercise lattice inference independently from icon and directory names."""
import math
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image, ImageChops, ImageDraw

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "cursor-creator" / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    from gallery import geometry_panel
    from material_analysis import analyze, load_material, save_material
    from pattern_analysis import detect
    from pattern_engine import decorate
    from pattern_geometry import validate_pattern
    from periodic_geometry import analyze_lattice, fit, lattice_layers, adapt_surface
finally:
    sys.path.pop(0)


def array(angle=0, skew=90, dx=16, dy=16, shift=0, two=True, holes=False):
    image = Image.new("RGBA", (256, 256), "#181825")
    pen = ImageDraw.Draw(image)
    a, b = math.radians(angle), math.radians(angle+skew)
    for i in range(-16, 17):
        for j in range(-16, 17):
            x = round(128+shift+dx*i*math.cos(a)+dy*j*math.cos(b))
            y = round(128-shift+dx*i*math.sin(a)+dy*j*math.sin(b))
            if not (6 < x < 250 and 6 < y < 250) or (holes and (i+3*j)%7 == 0):
                continue
            active = not two or (i+j+shift)%4 == 0
            pen.ellipse((x-4, y-4, x+4, y+4), "#79E2DD" if active else "#384052")
    return image


class PeriodicTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for i in range(4):
            array(shift=i).save(self.root / f"{i}.png")

    def test_cells_and_precedence(self):
        layers, evidence = detect(self.root)
        self.assertEqual(evidence["selection"], "pointLattice")
        data = evidence["lattice"]
        self.assertEqual(data["support"], 4)
        self.assertEqual(data["colors"]["inactive"], "#384052")
        self.assertEqual(data["colors"]["active"], "#79E2DD")
        self.assertAlmostEqual(data["pitch"], 1/16, places=3)
        self.assertEqual(layers[1]["clip"], "spinner")
        self.assertIn("4/4", geometry_panel(self.root))
        self.assertNotIn("lattice", detect(self.root, extract=True)[1])

    def test_translations_rotations_and_missing_cells(self):
        for angle, skew, dx, dy in [(24, 90, 16, 16), (45, 90, 16, 16),
                                    (13, 74, 14, 18), (0, 90, 16, 24)]:
            data = fit(array(angle, skew, dx, dy, holes=True))
            self.assertAlmostEqual(data["ratio"], dy/dx, delta=.04)
            self.assertAlmostEqual(data["angle"], angle, delta=1)
            self.assertAlmostEqual(data["skew"], skew, delta=1)

    def test_single_tone_and_rejections(self):
        single = array(two=False)
        self.assertIsNone(fit(single)["inactive"])
        self.assertIsNone(analyze_lattice([single]*2))
        blank = Image.new("RGBA", (256, 256), "black")
        self.assertIsNone(analyze_lattice([single]*3+[blank]*5))
        pen = ImageDraw.Draw(blank)
        for i in range(10, 248, 16):
            pen.ellipse((i, 125, i+8, 133), "white")
        self.assertIsNone(fit(blank))
        single.putalpha(0)
        self.assertIsNone(fit(single))

    def test_material_round_trip_and_clipping(self):
        m = analyze(self.root)
        layers, evidence = detect(self.root)
        m.update(motifs=layers, ornament="balanced")
        adapt_surface(m, evidence["lattice"])
        dest = self.root / "profile.json"
        save_material(dest, m)
        self.assertEqual(load_material(dest), m)
        mask = Image.new("L", (160, 160))
        base = Image.new("RGB", mask.size, "#181825")
        draw = ImageDraw.Draw(mask)
        draw.ellipse((30, 30, 130, 130), fill=255)
        small, large = [decorate(base, mask, m, n, "Arrow", (1, 1)) for n in (32, 128)]
        self.assertNotEqual(small.tobytes(), large.tobytes())
        changed = ImageChops.difference(large, base).convert("L")
        self.assertTrue(changed.getbbox())
        self.assertIsNone(ImageChops.multiply(changed, ImageChops.invert(mask)).getbbox())
        self.assertEqual(large.tobytes(), decorate(base, mask, m, 128, "Arrow", (1, 1)).tobytes())

    def test_invalid_spacing_rejected(self):
        info = analyze_lattice([array(shift=i) for i in range(3)])
        for k, bad in [("pitch", 0), ("skew", 180), ("ratio", -1), ("diameter", 1.5)]:
            with self.assertRaises(ValueError):
                validate_pattern({"motifs": lattice_layers(dict(info, **{k: bad}))})
