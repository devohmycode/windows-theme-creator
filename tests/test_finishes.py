"""CLI, compositing, artwork and output isolation tests for ordered optical layers."""
import base64
import contextlib
import io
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
import finishes  # noqa: E402
import folder_icons as fi  # noqa: E402
import paths  # noqa: E402
import prototype  # noqa: E402

EFFECTS = "caustique anodisation laque patine vernis".split()
ENTRY = dict(emblem="text", color="#3E63DD", shape="file")


def frame(n):
    surface = Image.new("RGBA", (n, n))
    draw = ImageDraw.Draw(surface)
    draw.rounded_rectangle((1, 1, n-2, n-2), n//5, fill="#225991")
    draw.ellipse((n//4, n//4, 3*n//4, 3*n//4), fill="#E3D8C0")
    draw.point((n//2, 1), fill=(200, 210, 220, 100))
    return surface


def render(items, *args, **kwargs):
    return {key: frame(n) for key, n, svg in items}


class TestFinishes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(paths.set_root, paths.root())
        self.root = paths.set_root(Path(tmp.name))
        self.series = {"style": "flat", "styles": ["flat", "obsidian"], "icons": {"Text": ENTRY},
                       "imports": {"flat": {"icons": {"Text": "not-art.png"}}}}
        fi.save_series(self.root, self.series)

    def cli(self, *args):
        with patch.object(sys, "argv", ["folder_icons.py", "--root", str(self.root), *args]):
            fi.main()

    def optics(self):
        try:
            return finishes.optics(self.root)
        except RuntimeError as err:
            if "NumPy" in str(err):
                self.skipTest(str(err))
            raise

    def test_lacquered_glass_desktop_contrast(self):
        shader = self.optics()
        for color, bg in [(90, engine.DARK_BG), (163, engine.LIGHT_BG)]:
            src = Image.new("RGBA", (48, 48), (color, color, color, 255))
            src.putpixel((0, 0), (0, 0, 0, 0))
            result = shader.balance_desktop_frame(src)
            self.assertLess(engine.contrast_share(src, bg), .5)
            self.assertGreaterEqual(engine.contrast_share(result, bg), .5)
            self.assertEqual(result.getchannel("A").tobytes(), src.getchannel("A").tobytes())
        stable = Image.new("RGBA", (48, 48), (123, 123, 123, 255))
        self.assertIs(shader.balance_desktop_frame(stable), stable)

    def test_explicit_aliases_only(self):
        self.assertEqual(list(finishes.EFFECTS), EFFECTS)
        self.assertTrue(finishes.BASES.issubset(fi.STYLES))
        self.assertTrue({"dunes", "forma", "tahoe", "tide", "apex", "forge", "onyx"} <= finishes.BASES)
        for base in finishes.BASES:
            for fx in EFFECTS:
                alias = finishes.resolve(base, fx)
                self.assertEqual(finishes.split(alias), (base, fx))
                self.assertTrue(fi.known_style(alias))
                self.assertNotIn(alias, fi.STYLES)
        for bad in ("unknown3d", "captiva", "../flat", "dunes-anodisation"):
            with self.assertRaises(ValueError):
                finishes.resolve(bad, "anodisation")

    def test_invalid_args_leave_project_alone(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for args in (["--effect", "laque"], ["--style", "flat", "--intensity", "1"],
                         ["--style", "tide", "--effect", "eclat", "--intensity", ".7"],
                         ["--style", "tide", "--effect", "patine", "--effect", "eclat"],
                         ["--style", "flat", "--effect", "caustique", "--effect", "caustique"],
                         ["--prototype", "flat-caustique", "--effect", "caustique"],
                         ["--prototype", "tide3d", "--effect", "patine:nan"],
                         ["--style", "tide", "--effect", "eclat:1+laque"],
                         ["--style", "tide", "--effect", "eclat+eclat"],
                         ["--style", "flat", "--effect", "anodisation++laque"],
                         ["--style", "flat", "--effect", "anodisation:1+laque", "--intensity", ".5"],
                         ["--style", "flat", "--effect", "anodisation", "--intensity", "1", "--intensity", "0"],
                         ["--style", "flat", "--effect", "eclat+laque"],
                         ["--style", "flat", "--effect", "caustique+unknown"],
                         ["--prototype", "flat", "tide", "--effect", "eclat+anodisation"],
                         ["--prototype", "tide3d-laque", "--effect", "eclat"],
                         ["--prototype", "tide", "--effect", "anodisation", "--glass", ".5"],
                         *(["--style", "flat", "--effect", "caustique", "--intensity", val]
                           for val in ("nan", "inf", "-0.1", "2.1"))):
                with self.subTest(args=args), self.assertRaises(SystemExit):
                    self.cli("Text", *args)
        self.assertEqual(fi.load_series(self.root), self.series)
        self.assertFalse(list(self.root.rglob("*.ico")))

    @patch("prototype.run")
    def test_prototype_and_compare(self, run):
        self.cli("Text", "--prototype", "tide", "flat", "flat", "--effect", "Caustique", "--no-open")
        self.assertEqual(run.call_args.args[3], ["tide-caustique", "flat-caustique"])
        self.cli("Text", "--style", "forge", "--effect", "anodisation", "--prototype", "--no-open")
        self.assertEqual(run.call_args.args[3], ["forge-anodisation"])
        with patch.object(fi, "compare") as compare:
            self.cli("Text", "--compare", "flat", "flat-caustique", "flat-anodisation")
            self.assertEqual(compare.call_args.args[3], ["flat", "flat-caustique", "flat-anodisation"])
        self.assertEqual(fi.load_series(self.root), self.series)

    def test_composable_keys_and_intensities(self):
        full = "sapphire3d-" + "-".join(EFFECTS)
        self.assertEqual(finishes.resolve("sapphire", "eclat+" + "+".join(EFFECTS)), full)
        self.assertEqual(finishes.resolve("sapphire3d-caustique", "+".join(EFFECTS[1:])), full)
        self.assertEqual(finishes.resolve("dunes-caustique", "anodisation"), "dunes-caustique-anodisation")
        self.assertTrue(fi.known_style(full))
        self.assertNotIn(full, fi.STYLES)
        self.assertFalse(fi.known_style("dunes-anodisation-anodisation"))
        self.assertFalse(fi.known_style("sapphire-caustique-eclat"))
        self.assertFalse(fi.known_style("sapphire3d-"))
        self.assertEqual(finishes.parse_layers(["Caustique", "anodisation"], [.3, .7]),
                         finishes.parse_layers(["caustique:.3+anodisation:.7"], []))
        self.assertEqual(finishes.parse_layers(["eclat+laque+patine"], [.5])[1],
                         {"laque": .5, "patine": .5})

    @patch("prototype.run")
    def test_cli_mixed_panels_options_and_scoping(self, run):
        seen = []
        def collect(_fi, root, entries, styles, sizes, **kwargs):
            seen.append((styles, finishes.settings(styles[0], {}), eclat.settings("tide3d", {})))
        run.side_effect = collect
        self.cli("Text", "--prototype", "tide", "--effect", "\u00c9clat+caustique:.65+laque:.4",
                 "--glass", ".8", "--joints", ".3", "--reflections", ".4", "--no-open")
        self.cli("Text", "--prototype", "tide3d", "--effect", "caustique", "--intensity", ".65",
                 "--effect", "laque", "--intensity", ".4", "--no-open")
        self.cli("Text", "--prototype", "tide3d-caustique", "--effect", "laque", "--no-open")
        self.assertEqual(seen[0], (["tide3d-caustique-laque"], (("caustique", .65), ("laque", .4)),
                                   dict(glass=.8, joints=.3, reflections=.4)))
        self.assertEqual(seen[1][:2], seen[0][:2])
        self.assertEqual(seen[1][2], eclat.DEFAULTS)
        self.assertEqual(seen[2][1], (("caustique", 1.), ("laque", 1.)))
        self.assertEqual(fi.load_series(self.root), self.series)

    @patch("engine.render", side_effect=render)
    def test_actual_order_and_zero_bypass(self, draw):
        op = self.optics()
        keys = ["flat-caustique-laque", "flat-laque-caustique", "flat-caustique", "flat-"+ "-".join(EFFECTS)]
        jobs = [(key, "Text", ENTRY) for key in keys]
        values = dict(caustique=.6, laque=.8)
        with finishes.intensity(values):
            objs = fi.prepare_objects(self.root, jobs, {})
        output = [objs[key, "Text"].frames([48])[48].tobytes() for key in keys]
        self.assertEqual(draw.call_count, 1)
        self.assertEqual(len(set(output)), len(keys))
        for key, actual in zip(keys, output):
            expected = frame(48)
            for effect in key.split("-")[1:]:
                expected = op.apply(expected, effect, values.get(effect, 1))
            self.assertEqual(actual, expected.tobytes())
        with finishes.intensity(dict(laque=0, caustique=.6)):
            single = fi.prepare_objects(self.root, jobs[:1], {})[keys[0], "Text"]
        self.assertEqual(single.frames([48])[48].tobytes(), output[2])
        with finishes.intensity(0):
            bypass = fi.prepare_objects(self.root, jobs[-1:], {})[keys[-1], "Text"]
        self.assertEqual(bypass.frames([48])[48].tobytes(), frame(48).tobytes())

    def test_vernis_uses_vector_materials_instead_of_source_hues(self):
        op = self.optics()
        original = Image.new("RGBA", (96, 96), (26, 73, 113, 220))

        def finish(color):
            mask = Image.new("RGB", original.size, color)
            image = op.apply(original, "vernis", 1, materials=mask)
            self.assertEqual(image.getchannel("A").tobytes(), original.getchannel("A").tobytes())
            return image.getpixel((48, 48))[:3]

        resin, copper, solder, gold = map(finish, ("#000", "#F00", "#0F0", "#00F"))
        self.assertGreater(resin[2], resin[0])
        self.assertGreater(copper[0], copper[1])
        self.assertLess(max(solder) - min(solder), 20)
        self.assertGreater(gold[1], copper[1])
        self.assertGreater(gold[1], gold[2])

    def test_vernis_compact_pcb_contrast(self):
        op = self.optics()
        for n in (16, 20, 24, 48):
            board = Image.new("RGBA", (n, n), "#005435")
            coverage = Image.new("RGB", board.size, "#000")
            center = (n//4, n//4, 3*n//4, 3*n//4)
            ImageDraw.Draw(board).rectangle(center, fill="#F2D27A")
            ImageDraw.Draw(coverage).rectangle(center, fill="#00F")
            result = op.apply(board, "vernis", 1, materials=coverage)
            for bg in (engine.LIGHT_BG, engine.DARK_BG):
                self.assertGreaterEqual(engine.contrast_share(result, bg), .5, (n, bg))

    @patch("engine.render", side_effect=render)
    def test_vernis_shares_pcb_map_and_skips_it_at_zero(self, draw):
        op = self.optics()
        keys = ["pcb-vernis", "pcb-laque-vernis", "pcb-vernis-laque"]
        jobs = [(key, "Text", ENTRY) for key in keys]
        objs = fi.prepare_objects(self.root, jobs, {})
        sizes = [16, 32, 48, 96]
        results = [objs[key, "Text"].frames(sizes) for key in keys]
        draw.assert_called_once()
        items = draw.call_args.args[0]
        self.assertEqual(len(items), 2*len(sizes))
        masks = {n: svg for (key, _), n, svg in items if key[-1] == "materials"}
        for n in sizes:
            self.assertIn("#00F", masks[n])
            self.assertEqual("#F00" in masks[n], n >= 32)
            self.assertEqual("#0F0" in masks[n], n >= 48)
            self.assertEqual(len({result[n].tobytes() for result in results}), 3)
            expected = op.apply(op.apply(frame(n), "laque", 1), "vernis", 1, materials=frame(n))
            self.assertEqual(expected.tobytes(), results[1][n].tobytes())
        draw.reset_mock()
        with finishes.intensity({"vernis": 0}):
            bypass = fi.prepare_objects(self.root, jobs[:1], {})[keys[0], "Text"]
        self.assertEqual(bypass.frames([48])[48].tobytes(), frame(48).tobytes())
        self.assertEqual(len(draw.call_args.args[0]), 1)

    @patch("engine.render", side_effect=render)
    def test_series_override_order_and_cache(self, draw):
        self.optics()
        key = "flat-laque-patine"
        self.series["styles"].append(key)
        self.series["effects"] = {"finishes": {key: {"patine": .2, "laque": .7}}}
        fi.save_series(self.root, self.series)
        self.cli("Text", "--style", key)
        ico = self.root / key / "Text.ico"
        first = ico.read_bytes()
        draw.reset_mock()
        self.cli("Text", "--style", "flat", "--effect", "laque+patine")
        draw.assert_not_called()
        self.cli("Text", "--style", "flat", "--effect", "laque+patine:.8")
        self.assertNotEqual(first, ico.read_bytes())
        self.cli("Text", "--style", key)
        self.assertEqual(first, ico.read_bytes())
        self.assertEqual(fi.load_series(self.root), self.series)
        self.assertEqual(finishes.settings(key, self.series["effects"]["finishes"]),
                         (("laque", .7), ("patine", .2)))
        for bad in ({"laque": True}, {"anodisation": .7}, {"patine": 9}, [], None):
            with self.assertRaises(ValueError):
                finishes.settings(key, {key: bad})

    @patch("styles_vitrail3d.prepare")
    def test_single_source_for_eclat_and_finished_frames(self, glass):
        self.optics()
        model = finishes.lab.Renders(self.root)
        for n in (144, 512):
            frame(n).save(self.root / f"{n}.png")
        glass.return_value = {("tide3d", "Text"): model}
        jobs = [(key, "Text", ENTRY) for key in ("tide3d", "tide3d-caustique", "tide3d-patine-laque")]
        result = fi.prepare_objects(self.root, jobs, {}, True)
        glass.assert_called_once_with(self.root, [jobs[0]], {}, True)
        self.assertEqual(set(result), {(k, n) for k, n, _ in jobs})
        for n in (16, 48, 96):
            frames = [obj.frames([n])[n] for obj in result.values()]
            self.assertEqual(len({f.tobytes() for f in frames}), 3)
            self.assertEqual(len({f.getchannel("A").tobytes() for f in frames}), 1)

    def test_vector_only_inputs(self):
        def svg(uri):
            return f'<svg xmlns="http://www.w3.org/2000/svg"><image href="{uri}"/></svg>'
        def embedded(text):
            return "data:image/svg+xml;base64," + base64.b64encode(text.encode()).decode()
        finishes.check_svg(svg(embedded('<svg><path d="M1 1L4 2"/></svg>')))
        for uri in ("art.png", "data:image/png;base64,AAA=", embedded(svg("art.png"))):
            with self.assertRaises(ValueError):
                finishes.check_svg(svg(uri))

    def test_determinism_alpha_and_controls(self):
        op = self.optics()
        for n in (16, 48, 96):
            original = frame(n)
            seen = set()
            for fx in EFFECTS:
                out = op.apply(original, fx, 1)
                self.assertEqual(out.tobytes(), op.apply(original, fx, 1).tobytes())
                self.assertEqual(original.tobytes(), op.apply(original, fx, 0).tobytes())
                self.assertNotEqual(out.tobytes(), op.apply(original, fx, .5).tobytes())
                self.assertEqual(original.getchannel("A").tobytes(), out.getchannel("A").tobytes())
                seen.add(out.tobytes())
            self.assertEqual(len(seen), len(EFFECTS))

    @patch("engine.render", side_effect=render)
    def test_isolated_export_cache_and_single_style(self, draw):
        self.optics()
        for multi in (True, False):
            if not multi:
                del self.series["styles"]
                fi.save_series(self.root, self.series)
            base = self.root / ("flat" if multi else "") / "Text.ico"
            base.parent.mkdir(exist_ok=True)
            base.write_bytes(b"untouched")
            fx = "laque" if multi else "caustique"
            args = ["Text", "--style", "flat", "--effect", fx, "--png", "96"]
            self.cli(*args)
            folder = self.root / ("flat-" + fx)
            ico = folder / "Text.ico"
            self.assertEqual(sorted(engine.read_ico(ico)), list(engine.FOLDER_SIZES))
            self.assertTrue((folder / "PNG/Text.png").exists())
            first = ico.read_bytes()
            draw.reset_mock()
            self.cli(*args)
            draw.assert_not_called()
            self.cli(*args, "--intensity", "0")
            self.assertNotEqual(ico.read_bytes(), first)
            self.cli(*args)
            self.assertEqual(ico.read_bytes(), first)
            self.assertEqual(fi.load_series(self.root), self.series)
            self.assertEqual(base.read_bytes(), b"untouched")

    @patch("engine.render", side_effect=render)
    def test_batch_and_registered_style(self, draw):
        self.optics()
        jobs = [("flat-"+fx, "Text", ENTRY) for fx in EFFECTS]
        frames = prototype.render_icons(fi, self.root, jobs, [16, 48])
        self.assertEqual(len(frames), len(EFFECTS))
        self.assertEqual(draw.call_count, 1)
        self.assertEqual(len(draw.call_args.args[0]), 2)
        self.cli("--style-folders", "flat,obsidian,flat-patine")
        self.cli("Text", "--style", "flat-patine")
        self.assertTrue((self.root / "flat-patine/Text.ico").is_file())
        self.assertEqual(fi.load_series(self.root)["style"], "flat")

    @patch("styles_material_lab.prepare")
    def test_scene_base_uses_generated_frames(self, lab):
        self.optics()
        model = finishes.lab.Renders(self.root)
        for n in (144, 512):
            frame(n).save(self.root / f"{n}.png")
        lab.return_value = {("tide", "Text"): model}
        jobs = [("tide-caustique", "Text", ENTRY)]
        result = finishes.prepare(fi, self.root, jobs, {}, True)
        lab.assert_called_once_with(self.root, [("tide", "Text", ENTRY)], {}, True)
        frames = result["tide-caustique", "Text"].frames([16, 48])
        self.assertEqual(sorted(frames), [16, 48])


if __name__ == "__main__":
    unittest.main()
