"""Public style selection and archive handling."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/icon-creator/scripts"))
import folder_icons as fi
import paths


class CatalogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.addCleanup(setattr, paths, "_current", paths._current)

    def cli(self, *args):
        with patch.object(sys, "argv", ["folder_icons.py", "--root", str(self.root), *args]):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                fi.main()
        return out.getvalue()

    def test_default_catalog(self):
        keys = [item["name"] for item in json.loads(self.cli("--styles", "--json"))]
        self.assertEqual(keys, sorted(set(keys)))
        self.assertEqual(len(keys), 57)
        self.assertTrue({"vesper", "cassette", "mosaic"} <= set(keys))
        self.assertEqual(sum(bool(fi.finishes.split(key)) for key in keys), 7)
        self.assertNotIn("coinaccent", keys)
        self.assertNotIn("sapphire-nacre-prisme", keys)
        self.assertIn("coin3d", keys)

    def test_effect_catalog_and_retired_styles(self):
        names = {row["name"] for row in json.loads(self.cli("--effects", "--json"))}
        self.assertEqual(names, {"eclat", "caustique", "anodisation", "laque", "patine", "vernis"})
        lacquer = {"lily3d-laque", "borealis3d-laque", "metropolis3d-laque", "rosette3d-laque", "plume3d-laque"}
        self.assertEqual(set(fi.CATALOG), set(fi.STYLES) | lacquer | {"forge-anodisation-laque", "artdeco3d-laque"})
        retired = """brutalist captivacolor captivaduo captivamono captivamononight captivanight
                     dotmatrix fluentfold goldengate lowpoly-nacre-prisme-laque orbit pocket regalia
                     sapphire signal summit3d ticket3d tide3d-caustique watercolor""".split()
        self.assertTrue(set(retired).isdisjoint(fi.CATALOG))
        for key in ("ambre", "filigrane", "givre", "nacre", "prisme", "cannelure"):
            with self.assertRaises(ValueError):
                fi.finishes.resolve("flat", key)

    def test_declared_styles_before_first_build(self):
        (self.root / "_archive/onyx").mkdir(parents=True)
        fi.save_series(self.root, {"styles": ["vesper", "onyx", "brutalist"], "icons": {}})
        self.assertEqual(fi.offered_styles(self.root), ["vesper"])

    def test_collection_and_stale_series(self):
        for folder in ["_archive/coin", "flat", "brutalist", "tide3d-caustique", "artdeco3d-laque", "docs", "_source/obsidian"]:
            path = self.root / folder
            path.mkdir(parents=True)
            (path / "Music.ico").touch()
        fi.save_series(self.root, {"style": "coin", "styles": ["coin", "flat"], "icons": {}})
        self.assertEqual(json.loads(self.cli("--list", "--json"))["styles"], ["flat"])
        self.assertEqual([line.split()[0] for line in self.cli("--styles").splitlines()],
                         ["artdeco3d-laque", "flat"])
        self.cli("--style-folders", "all")
        self.assertEqual(fi.load_series(self.root)["styles"], ["artdeco3d-laque", "flat"])
        self.assertFalse((self.root / "coin").exists())

    def test_no_active_folders(self):
        (self.root / "_archive/flat").mkdir(parents=True)
        self.assertEqual(fi.offered_styles(self.root), [])
        with self.assertRaisesRegex(SystemExit, "No active styles"):
            self.cli("--style-folders", "all")
