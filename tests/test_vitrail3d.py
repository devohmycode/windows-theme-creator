"""Vitrail3D tests run without Blender. Exercise the cutter when available."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/icon-creator/scripts"
sys.path.insert(0, str(SCRIPTS))
import engine  # noqa: E402
import folder_icons as fi  # noqa: E402
import paths  # noqa: E402
import prototype  # noqa: E402
import styles_vitrail3d as glass  # noqa: E402

ENTRY = {"emblem": "text", "color": "#3E63DD", "shape": "file"}
LOGO = '<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0H9V9H0Z M2 2H7V7H2Z"/></svg>'


def fake_blender(jobs, job_file, script):
    assert script == "blender_vitrail3d.py"
    for job in jobs:
        assert job['pieces']
        n = job['size']
        im = Image.new("RGBA", (n, n))
        ImageDraw.Draw(im).rectangle((4, 4, n-5, n-5), fill="red" if n == 144 else "blue")
        im.save(job['out'])
    return True


class TestGlass(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.addCleanup(paths.set_root, paths.root())
        paths.set_root(self.root)
        self.jobs = [('vitrail3d', 'Text', ENTRY)]
        self.series = {'style': 'vitrail', 'styles': ['vitrail', 'vitrail3d'],
                       'icons': {'Text': ENTRY},
                       'imports': {'vitrail3d': {'icons': {'Text': 'never.png'}}}}
        fi.save_series(self.root, self.series)

    def test_registered_without_affecting_vitrail(self):
        self.assertIn('vitrail', fi.STYLES)
        self.assertIn('vitrail3d', fi.STYLES)
        self.assertNotIn('vitrail', fi.OBJECT_STYLES)
        self.assertEqual(glass.prepare(self.root, [('vitrail', 'Text', ENTRY)], {}), {})
        self.assertEqual(glass.palette('Games', {'color': '#7B61FF'}), 2)
        self.assertEqual(glass.palette('Music', {'color': '#E5484D'}), 0)
        self.assertEqual(glass.palette('Custom', {'color': '#E69910'}), 6)

    @patch("emblem_3d.run_jobs", side_effect=fake_blender)
    @patch("styles_vitrail3d.cutter")
    def test_preview_build_and_cache(self, cutter, run):
        cutter.return_value.pieces.return_value = [{"kind": "amber"}]
        sizes = list(engine.FOLDER_SIZES)
        images = prototype.render_icons(fi, self.root, self.jobs, sizes)['vitrail3d', 'Text']
        self.assertEqual([[j['size'] for j in c.args[0]] for c in run.call_args_list], [[512], [144]])
        for n in sizes:
            m = engine.tile_margin(n)
            self.assertEqual(images[n].getbbox(), (m, m, n-m, n-m))
            self.assertEqual(images[n].getpixel((n//2, n//2))[:3],
                             (255, 0, 0) if n <= 32 else (0, 0, 255))
        file = fi.build_icon(self.root, "Text", "vitrail3d", ENTRY, sizes,
                             self.root / "vitrail3d", preview=False, png=512)
        self.assertEqual(sorted(engine.read_ico(file)), sizes)
        self.assertTrue((file.parent / "PNG/Text.png").exists())
        self.assertIn("data:image/png;base64,", fi.icon_svg(
            48, "vitrail3d", ENTRY["color"], fi.find_emblem(self.root, "text"), "file", "Text"))
        self.assertEqual(run.call_count, 2)
        self.assertEqual(fi.load_series(self.root), self.series)
        Path(run.call_args.args[0][0]['out']).write_bytes(b"broken")
        glass.prepare(self.root, self.jobs, {})
        self.assertEqual([j["size"] for j in run.call_args.args[0]], [144])
        run.return_value = False
        run.side_effect = None
        with self.assertRaises(RuntimeError):
            glass.prepare(self.root, self.jobs, {}, force=True)

    def test_reject_raster_mapping(self):
        for suffix in ("png", "svg"):
            (self.root / ("mark." + suffix)).write_text(
                LOGO.replace("<path", '<image href="x.png"/><path'), encoding="utf-8")
            art = {"art": {"Text": "local:mark"},
                   "art_sources": {"local": {"dir": ".", "file": "{name}." + suffix}}}
            with self.assertRaises(ValueError):
                glass.prepare(self.root, self.jobs, {"vitrail3d": art})

    @patch("emblem_3d.run_jobs", side_effect=fake_blender)
    def test_geometry_and_logo_priority(self, run):
        try:
            cutter = glass.cutter(self.root)
        except RuntimeError as err:
            self.skipTest(str(err))
        logo = self.root / "mark.svg"
        logo.write_text(LOGO, encoding="utf8")
        shape = cutter.artwork({"shape": logo}, True)
        self.assertAlmostEqual(shape.area, 56)
        art = {"art": {"Text": "local:mark"},
               "art_sources": {"local": {"dir": ".", "file": "{name}.svg"}}}
        glass.prepare(self.root, self.jobs, {"vitrail3d": art})
        for job in (c.args[0][0] for c in run.call_args_list):
            pieces = job['pieces']
            self.assertEqual({p['kind'] for p in pieces}, {'glass', 'amber'})
            self.assertTrue(any(len(p['loops']) == 2 for p in pieces if p['kind'] == 'amber'))
        glass.prepare(self.root, self.jobs, {})
        self.assertEqual(run.call_count, 4)
        logo.write_text(LOGO.replace('<path d="M0 0H9V9H0Z M2 2H7V7H2Z"/>',
                                    '<rect width="1" height="4" rx=".5"/>'), encoding="utf8")
        self.assertGreater(cutter.artwork({"shape": logo}, True).area, 3)
