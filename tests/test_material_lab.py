"""Material Lab integration without a GPU, a browser or a Blender installation."""
import ast
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/icon-creator/scripts"
sys.path.insert(0, str(SCRIPTS))
import paths  # noqa: E402
import engine  # noqa: E402
import folder_icons as fi  # noqa: E402
import prototype  # noqa: E402
import styles_material_lab as lab  # noqa: E402

STYLES = "calibre iris forma nixie silicon summit forge tide apex".split()
ENTRY = {"emblem": "text", "color": "#00CC95", "shape": "file"}
LOGO = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><path d="M1 1H7V7Z"/></svg>'


def fake_blender(jobs, job_file, script):
    assert script == "blender_materials.py"
    for job in jobs:
        assert Path(job["shape"]).read_text(encoding="utf-8").lstrip().startswith("<")
        n = job["size"]
        image = Image.new("RGBA", (n, n))
        ImageDraw.Draw(image).ellipse((4, 4, n-4, n-4), fill="red" if n == 144 else "blue")
        image.save(job["out"])
    return True


class TestMaterials(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.addCleanup(paths.set_root, paths.root())
        paths.set_root(self.root)
        self.data = {"style": "calibre", "styles": STYLES, "icons": {"New": ENTRY},
                     "imports": {"calibre": {"icons": {"New": "forbidden.png"}}}}
        fi.save_series(self.root, self.data)
        self.jobs = [("calibre", "New", ENTRY)]

    def test_registered_models(self):
        tree = ast.parse((SCRIPTS / "blender_materials.py").read_text(encoding="utf-8"))
        dispatch = next(n.value for n in tree.body if isinstance(n, ast.Assign)
                        and getattr(n.targets[0], "id", None) == "MODELS")
        self.assertEqual(list(lab.STYLES), STYLES)
        self.assertEqual([k.value for k in dispatch.keys], STYLES)
        self.assertEqual([fn.attr for fn in dispatch.values], STYLES)
        self.assertTrue(set(STYLES).issubset(fi.STYLES))
        self.assertEqual(lab.palette("Games", {"color": "#7B61FF"}), 2)
        self.assertEqual(lab.palette("New", ENTRY), 4)
        self.assertEqual(lab.palette("Games", ENTRY), 4)

    @patch("emblem_3d.run_jobs", side_effect=fake_blender)
    def test_preview_build_and_cached_svg(self, run):
        sizes = [16, 32, 40, 256]
        rendered = prototype.render_icons(fi, self.root, self.jobs, sizes)["calibre", "New"]
        self.assertEqual([rendered[n].getpixel((n//2, n//2))[:3] for n in sizes],
                         [(255, 0, 0)] * 2 + [(0, 0, 255)] * 2)
        ico = fi.build_icon(self.root, "New", "calibre", ENTRY, sizes, png=96)
        self.assertEqual(sorted(engine.read_ico(ico)), sizes)
        with Image.open(self.root / "PNG/New.png") as im:
            self.assertEqual(im.size, (96, 96))
        svg = fi.icon_svg(32, "calibre", ENTRY["color"], fi.find_emblem(self.root, "text"), "file", "New")
        self.assertIn("data:image/png;base64,", svg)
        run.assert_called_once()
        self.assertEqual(len(run.call_args.args[0]), 2)
        self.assertEqual(fi.load_series(self.root), self.data)

    @patch("emblem_3d.run_jobs", side_effect=fake_blender)
    def test_shared_logo_and_cache(self, run):
        logo = self.root / "sample.svg"
        logo.write_text(LOGO, encoding="utf-8")
        sources = {"materiallab": {"art": {"New": "local:sample"},
                                   "art_sources": {"local": {"dir": ".", "file": "{name}.svg"}}}}
        def generate(**options):
            return lab.prepare(self.root, self.jobs, sources, **options)["calibre", "New"]
        original = generate()
        self.assertTrue(run.call_args.args[0][0]["logo"])
        self.assertEqual(original, generate())
        run.assert_called_once()
        (original.folder / "144.png").write_bytes(b"broken")
        generate()
        self.assertEqual([j["size"] for j in run.call_args.args[0]], [144])
        logo.write_text(LOGO.replace("H7", "H5"), encoding="utf-8")
        self.assertNotEqual(original, generate())
        generate(force=True)
        self.assertEqual(run.call_count, 4)
        logo.write_text(LOGO.replace("<path", '<image href="bad.png"/><path'), encoding="utf-8")
        with self.assertRaises(ValueError):
            generate()
        sources["materiallab"]["art_sources"]["local"]["file"] = "bad.png"
        with self.assertRaises(ValueError):
            generate()

    @patch("emblem_3d.run_jobs", return_value=False)
    def test_no_flat_output_on_failure(self, run):
        with self.assertRaises(RuntimeError):
            fi.build_icon(self.root, "New", "calibre", ENTRY, [16, 32])
        self.assertFalse((self.root / "New.ico").exists())
        self.assertEqual(lab.prepare(self.root, [("flat", "New", ENTRY)], {}), {})
        run.assert_called_once()

    @patch("emblem_3d.run_jobs", side_effect=fake_blender)
    def test_an_explicit_style_overrides_shared_art(self, run):
        for name in ("local", "other"):
            (self.root / f"{name}.svg").write_text(LOGO.replace("H7", "H6" if name == "local" else "H3"),
                                                   encoding="utf-8")
        imports = {key: {"art": {"New": f"src:{name}"},
                         "art_sources": {"src": {"dir": ".", "file": "{name}.svg"}}}
                   for key, name in (("tide", "local"), ("materiallab", "other"))}
        lab.prepare(self.root, self.jobs + [("tide", "New", ENTRY)], imports)
        shapes = {j["style"]: Path(j["shape"]).read_text(encoding="utf-8") for j in run.call_args.args[0]}
        self.assertIn("H6", shapes["tide"])
        self.assertIn("H3", shapes["calibre"])
