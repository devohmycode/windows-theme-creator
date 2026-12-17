"""Cross-image recognition on moving, rotated motifs in anonymous folders."""
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "cursor-creator" / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    from gallery import geometry_panel
    from geometry_graph import graph_for
    from pattern_analysis import detect
    from pattern_geometry import validate_pattern
    from pattern_learning import learn
    from pattern_synthesis import synthesize
finally:
    sys.path.pop(0)


def artwork(i, shape="connected"):
    image = Image.new("RGBA",(192,192), (9,35+i*4,63,255))
    d = ImageDraw.Draw(image)
    x, y = 48+4*i, 64+i*3
    if shape in ("connected", "detached", "line"):
        end = x if shape != "detached" else x+41
        d.line([(x-26,3),(x-26,y-26),(x,y)],(60,125,155),width=5)
        if shape != "line":
            d.ellipse((end-8,y-8,end+8,y+8),"#F6CB6A")
            d.ellipse((end-3,y-3,end+3,y+3),"#1D1D1D")
    if shape == "repeat":
        for j in range(3):
            p = x+13*j
            d.rectangle((p,156,p+6,166),fill="#FBF8EE")
    d.rectangle((79+i,81,105,109),fill="#CCDDEF")
    return image.transpose([Image.Transpose.ROTATE_90,Image.Transpose.ROTATE_180,Image.Transpose.ROTATE_270][i%3])


class GraphTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "anonymous"
        self.root.mkdir()

    def save(self, shape):
        for i in range(6):
            artwork(i, shape).save(self.root / f"{i}.png")

    def test_translation_rotation_and_connection(self):
        self.save("connected")
        layers, evidence = detect(self.root)
        self.assertEqual(evidence["selection"], "graph")
        first = evidence["graph"]["candidates"][0]
        self.assertEqual((first["kind"], first["support"]), ("ring-path", 6))
        self.assertEqual(first["confidence"], "high")
        self.assertAlmostEqual(abs(first["turns"][0]), 45, delta=6)
        self.assertEqual(first["color"], "#F6CB6A")
        validate_pattern({"motifs": layers})
        self.assertEqual(layers[0]["primitive"]["points"][0], layers[1]["primitive"]["center"])
        self.assertEqual(layers[1]["fill"], "#1D1D1D")
        self.assertEqual(detect(self.root.rename(self.root.with_name("unrelated"))), (layers, evidence))

    def test_detached_nodes_are_not_linked(self):
        self.save("detached")
        layers, evidence = detect(self.root)
        self.assertFalse(layers)
        self.assertEqual(evidence["graph"]["primitives"]["attached"], 0)
        self.assertEqual(evidence["graph"]["candidates"][0]["confidence"], "medium")
        stencil, extracted = detect(self.root, extract=True)
        self.assertNotIn("graph", extracted)
        self.assertTrue(all(l["primitive"]["type"] == "stencil" for l in stencil))

    def test_repeated_marks_gallery_and_density(self):
        self.save("repeat")
        layers, evidence = detect(self.root)
        self.assertEqual(evidence["graph"]["candidates"][0]["count"], 3)
        self.assertEqual(layers[0]["primitive"]["type"], "rectangle")
        self.assertEqual(layers[0]["transform"]["count"], 3)
        self.assertTrue(any(l.get("clip") == "spinner" for l in layers))
        panel = geometry_panel(self.root)
        self.assertIn("6/6", panel)
        self.assertIn("High confidence", panel)

    def test_support_is_per_image(self):
        low = learn([artwork(i) for i in range(2)] + [artwork(i, "none") for i in range(6)])
        self.assertFalse(synthesize(low))
        self.assertEqual(low["candidates"][0]["support"], 2)
        self.assertFalse(synthesize(learn([artwork(0), artwork(1)])))
        self.assertFalse(synthesize(learn([Image.new("RGBA", (144, 144))]*6)))

    def test_junctions_and_tiny_inputs(self):
        im = Image.new("RGBA", (192,192), "navy")
        d = ImageDraw.Draw(im)
        d.line([(26,70), (154,70)], "cyan", width=4)
        d.line([(76,70), (76,148)], "cyan", width=4)
        _, edges, _ = graph_for(im)
        self.assertGreaterEqual(sum(e.branches for e in edges), 3)
        self.assertEqual(graph_for(im.resize((32,32))), ([], [], []))

    def test_no_geometry_in_transparent_or_plain_backgrounds(self):
        blank = [Image.new("RGBA", (160,160), "teal") for _ in range(4)]
        self.assertFalse(synthesize(learn(blank)))
        hidden = [artwork(i) for i in range(4)]
        for im in hidden:
            im.putalpha(0)
        self.assertFalse(synthesize(learn(hidden)))
