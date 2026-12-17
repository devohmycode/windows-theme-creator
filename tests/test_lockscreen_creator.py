import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "lockscreen-creator" / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    import lockscreen as api
finally:
    sys.path.pop(0)

from PIL import Image


class LockScreenTests(unittest.TestCase):
    def test_two_ratios(self):
        image = Image.new("RGB", (800, 500), "black")
        areas = api.zones("top")
        for size in [(800, 500), (800, 450)]:
            row = api.fit(image.size, size, (.64, .25, .80, .83), areas)
            self.assertTrue(api.safe(row["subject"], areas))
            export = api.render(image, row, areas)
            self.assertEqual(export.size, size)
            self.assertIsNone(export.getbbox())

    def test_no_destructive_fallback(self):
        with self.assertRaises(ValueError):
            api.fit((800, 500), (800, 500), (0, 0, 1, 1), api.zones("top"))
        self.assertFalse(api.safe((.1,.6,.2,.7), api.zones("left")))

    def test_bad_arguments(self):
        for arg in ("0,1,1,0", "nan,0,1,1", "-.2,0,.8,1"):
            with self.assertRaises(ValueError):
                api.rect(arg)
        with self.assertRaises(ValueError):
            api.positive_sizes("640x480,640x480", True)

    def test_theme_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d)
            p = target/"theme.json"
            colors = dict(canvas="#101010", accent="#CCEEEE")
            p.write_text(json.dumps(dict(preferred="dark", variants=dict(dark=colors))))
            self.assertEqual(api.palette(p, None), colors)
            with self.assertRaises(ValueError):
                api.export(target, None)
