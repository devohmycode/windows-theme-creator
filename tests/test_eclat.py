"""CLI, material controls and plate geometry tests. Blender runs are mocked here."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/icon-creator/scripts"
sys.path.insert(0, str(SCRIPTS))
import eclat  # noqa: E402
import engine  # noqa: E402
import folder_icons as fi  # noqa: E402
import paths  # noqa: E402
import styles_vitrail3d as glass  # noqa: E402

BASES = ("artdeco", "lowpoly", "sapphire", "tide", "regalia")
ENTRY = dict(emblem="text", color="#3E63DD", shape="file")


def fake_cycles(jobs, job_file, script):
    assert script == "blender_vitrail3d.py"
    assert len({j['size'] for j in jobs}) == 1
    for j in jobs:
        n = j["size"]
        canvas = Image.new("RGBA", (n, n))
        ImageDraw.Draw(canvas).rectangle((n//4, 4, n*3//4-1, n-5), fill="red" if n == 144 else "green")
        canvas.save(j["out"])
    return True


class TestEclat(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(paths.set_root, paths.root())
        self.root = paths.set_root(Path(tmp.name))
        self.series = {"style": "flat", "styles": ["flat", "artdeco", "lowpoly", "tide", *eclat.STYLES],
                       "icons": {"Text": ENTRY}, "sizes": [16, 32, 48, 256]}
        fi.save_series(self.root, self.series)

    def cli(self, *args):
        with patch.object(sys, "argv", ["folder_icons.py", "--root", str(self.root), *args]):
            fi.main()

    def test_registration(self):
        for key in ("vitrail", *BASES):
            self.assertEqual(key in fi.STYLES, key not in {"regalia", "sapphire"})
            self.assertIn(key + "3d", fi.OBJECT_STYLES)
            self.assertEqual(eclat.resolve(key), key + "3d")
            self.assertEqual(eclat.resolve(key + "3d"), key + "3d")
        with self.assertRaises(ValueError):
            eclat.resolve("unknown")

    def test_reject_ambiguous_or_invalid_parameters_before_writes(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for args in (["--effect", "eclat"], ["--style", "artdeco", "--glass", "1.5"],
                         ["--effect", "eclat", "--prototype", "flat"],
                         ["--style", "tide3d", "--joints", "-1"],
                         ["--style", "sapphire3d", "--reflections", "inf"],
                         ["--style", "regalia3d", "--glass", "nan"],
                         ["--style", "lowpoly3d", "--joints", "2.01"]):
                with self.subTest(args=args), self.assertRaises(SystemExit):
                    self.cli("Text", *args)
        self.assertEqual(fi.load_series(self.root), self.series)
        self.assertFalse(list(self.root.rglob("*.ico")))

    def test_controls_are_independent_and_scoped(self):
        config = {"glass": .6, "styles": {"tide": {"glass": .3, "joints": 1.75}}}
        with eclat.controls(reflections=0):
            self.assertEqual(eclat.settings("tide3d", config), dict(glass=.3, joints=1.75, reflections=0))
            self.assertEqual(eclat.settings("artdeco", config), dict(glass=.6, joints=1, reflections=0))
        self.assertEqual(eclat.settings("tide", {}), eclat.DEFAULTS)
        for settings in ({"invalid": 2}, {"joints": True}, {"styles": {"unknown": {}}}):
            with self.assertRaises(ValueError):
                eclat.settings("artdeco", settings)

    @patch("styles_vitrail3d.prepare")
    def test_prerender_cli(self, prepare):
        import emblem_3d
        seen = []
        def collect(_root, jobs, imports, force):
            seen.append((jobs, eclat.settings("artdeco", {}), force))
            return {}
        prepare.side_effect = collect
        argv = ["emblem_3d.py", "render", "artdeco", "--effect", "\u00c9clat",
                "--only", "Text", "--glass", ".25", "--root", str(self.root), "--force"]
        with patch.object(sys, "argv", argv), patch.object(emblem_3d, "ROOT", self.root), \
                patch.object(emblem_3d, "OUT", self.root):
            emblem_3d.main()
        self.assertEqual(seen, [([("artdeco3d", "Text", ENTRY)],
                                 dict(glass=.25, reflections=1, joints=1), True)])
        self.assertEqual(eclat.settings("artdeco", {}), eclat.DEFAULTS)

    @patch("prototype.run")
    def test_prototype_arguments(self, run):
        self.cli("Text", "--prototype", *BASES, "--effect", "eclat", "--no-open")
        self.assertEqual(run.call_args.args[3], [s+"3d" for s in BASES])
        self.assertEqual(fi.load_series(self.root), self.series)

    def require_geometry(self):
        try:
            return glass.cutter(self.root)
        except RuntimeError as err:
            self.skipTest(str(err))

    @patch("emblem_3d.run_jobs", side_effect=fake_cycles)
    def test_cli_build_preserves_source_and_invalidates_only_the_target(self, run):
        self.require_geometry()
        src = self.root / "artdeco/Text.ico"
        src.parent.mkdir()
        src.write_bytes(b"keep")
        self.cli("Text", "--effect", "eclat", "--style", "artdeco", "--png")
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args.args[0][0]["base"], "artdeco")
        self.assertEqual(src.read_bytes(), b"keep")
        self.assertEqual(fi.load_series(self.root), self.series)
        self.cli("Text", "--style", "artdeco3d", "--png")
        self.assertEqual(run.call_count, 2)
        self.cli("Text", "--effect", "eclat", "--style", "artdeco", "--glass", ".5",
                 "--reflections", "0", "--joints", "1.6", "--png")
        self.assertEqual(run.call_count, 4)
        self.assertEqual(run.call_args.args[0][0]["eclat"], dict(glass=.5, reflections=0, joints=1.6))
        self.assertTrue((self.root / "artdeco3d/PNG/Text.png").exists())
        self.assertEqual(src.read_bytes(), b"keep")
        frames = engine.read_ico(self.root / "artdeco3d/Text.ico")
        self.assertEqual(sorted(frames), self.series["sizes"])
        self.assertEqual(frames[16].getpixel((8, 8))[:3], (255, 0, 0))
        self.assertEqual(frames[48].getpixel((24, 24))[:3], (0, 128, 0))
        x, y, w, h = frames[48].getbbox()
        self.assertLess(w-x, h-y)
        self.assertEqual(eclat.settings("artdeco", {}), eclat.DEFAULTS)

    @patch("emblem_3d.run_jobs", side_effect=fake_cycles)
    def test_all_layouts_and_json(self, run):
        self.require_geometry()
        self.series["effects"] = {"eclat": {"glass": 1.1, "styles": {"lowpoly3d": {"joints": .7}}}}
        fi.save_series(self.root, self.series)
        jobs = [(s, "Text", ENTRY) for s in eclat.STYLES]
        result = glass.prepare(self.root, jobs, {})
        self.assertEqual(len(result), len(eclat.STYLES))
        self.assertEqual(run.call_count, 2)
        for call, size in zip(run.call_args_list, (512, 144)):
            self.assertEqual(len(call.args[0]), len(eclat.STYLES))
            for job in call.args[0]:
                self.assertEqual(job["size"], size)
                self.assertEqual(job["eclat"]["glass"], 1.1)
                expected = .94 if job["base"] + "3d" in eclat.LACQUER else 1
                self.assertEqual(job["eclat"]["joints"], .7 if job["base"] == "lowpoly" else expected)
                self.assertEqual({p["kind"] for p in job["pieces"]}, {"glass", "amber"})
                self.assertNotIn("png", json.dumps(job["pieces"]))
        self.series["effects"]["eclat"]["styles"]["lowpoly3d"]["joints"] = 1.25
        fi.save_series(self.root, self.series)
        updated = glass.prepare(self.root, jobs, {})
        self.assertEqual([k[0] for k in updated if updated[k] != result[k]], ["lowpoly3d"])
        self.assertNotEqual(run.call_args_list[1].args[0][2]["pieces"], run.call_args.args[0][0]["pieces"])

    def test_new_glass_presets(self):
        for layout, value in (("lily", .55), ("borealis", .15), ("metropolis", .72),
                              ("rosette", .24), ("plume", .29)):
            with self.subTest(layout=layout):
                key = layout + "3d-laque"
                self.assertEqual(fi.finishes.resolve(layout, "eclat+laque"), key)
                self.assertIn(key, fi.PRESETS)
                self.assertEqual(eclat.settings(layout, {}), dict(glass=1.04, reflections=.73, joints=.94))
                self.assertEqual(fi.finishes.settings(key, {}), (("laque", value),))
                config = {key: {"laque": .4}}
                self.assertEqual(fi.finishes.settings(key, config), (("laque", .4),))
                with fi.finishes.intensity({"laque": 0}):
                    self.assertEqual(fi.finishes.settings(key, config), (("laque", 0),))

    @patch("emblem_3d.run_jobs", side_effect=fake_cycles)
    def test_raster_is_not_used_and_svg_mapping_follows_the_base(self, run):
        self.require_geometry()
        jobs = [("artdeco3d", "Text", ENTRY)]
        src = self.root / "mark.svg"
        src.write_text('<svg xmlns="http://www.w3.org/2000/svg"><path d="M1 1L4 1L4 4Z"/></svg>')
        art = {"icons": {"Text": "old.png"}, "art": {"Text": "src:mark"},
               "art_sources": {"src": {"dir": ".", "file": "{name}.svg"}}}
        a = glass.prepare(self.root, jobs, {"artdeco": art})
        b = glass.prepare(self.root, jobs, {"artdeco3d": art})
        self.assertEqual(a, b)
        self.assertEqual(run.call_count, 2)
        src.write_text('<svg xmlns="http://www.w3.org/2000/svg"><image href="old.png"/></svg>')
        with self.assertRaises(ValueError):
            glass.prepare(self.root, jobs, {"artdeco": art})
