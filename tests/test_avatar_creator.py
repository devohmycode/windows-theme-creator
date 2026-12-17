import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "avatar-creator" / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    import avatar as api
finally:
    sys.path.pop(0)

from PIL import Image


class AvatarTests(unittest.TestCase):
    def test_round_safe(self):
        for size in (32, 96, 448):
            source = Image.new("RGBA", (260, 100), "#FFBB00")
            frame = api.framing(source.size, (.25, .2, .5, .8), .07)
            square = api.picture(source, frame, "white", size)
            circle = api.masked(square)
            self.assertEqual(circle.getpixel((0,0))[3], 0)
            l,t,r,b = frame["protected"]
            for x in (l,r):
                for y in (t,b):
                    self.assertGreater(circle.getpixel((int(x*size),int(y*size)))[3], 245)

    def test_edge_padding_and_transparency(self):
        image = Image.new("RGBA", (60, 120), "#00000000")
        frame = api.framing(image.size, (0,0,.7,.5), .1)
        self.assertTrue(frame["padding"])
        export = api.picture(image, frame, "#AAF0AB", 64)
        self.assertEqual(export.getcolors(), [(4096, (170,240,171))])

    def test_invalid_requests(self):
        for text in ("3", "32,32", "99999"):
            with self.assertRaises(ValueError):
                api.positive_sizes(text)
        with self.assertRaises(ValueError):
            api.framing((36,36), (0,0,1,1), .51)

    def test_tampering(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder/"index.html").write_text("changed")
            (folder/"manifest.json").write_text(json.dumps({"sha256": {}}))
            with self.assertRaises(ValueError):
                api.check(folder)
