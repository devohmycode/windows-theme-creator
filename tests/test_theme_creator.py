"""Check portable Windows bundles with synthetic assets and no settings changes."""
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import unittest

from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "theme-creator" / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    from theme import build, settings, check, POINTERS, theme_bytes, validate_cursor
finally:
    sys.path.pop(0)


class BundleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.wall = self.root / "source image.png"
        Image.new("RGB", (72, 48), "teal").save(self.wall)
        self.out = self.root / "fresh bundle"
        self.profile = self.root / "theme.json"
        data = dict(name="Azure & snow", preferred="light",
                    variants={"light": {"accent": "#347ABC"}, "dark": {"accent": "#008080"}})
        self.profile.write_text(json.dumps(data), encoding="utf-8")
        self.spec = settings(self.profile, None, None, None, "fill", self.wall, None)

    def test_move_bundle_and_validate_assets(self):
        build(self.out, self.spec, self.wall, None, True)
        moved = self.root / "other profile"
        self.out.rename(moved)
        self.assertEqual(check(moved), self.spec)
        text = (moved / "Desktop.theme").read_text(encoding="utf-16")
        self.assertIn("AppMode=Light", text)
        self.assertIn("0xFF347ABC", text)
        self.assertIn(r"Wallpaper=DesktopBackground\Wallpaper.png", text)
        self.assertNotIn(str(self.root), text)
        self.assertNotIn(r"Control Panel\Cursors", text)
        self.assertIn("Azure &amp; snow", (moved / "index.html").read_text(encoding="utf-8"))
        (moved / "Desktop.theme").write_bytes(b"edited")
        with self.assertRaises(ValueError):
            check(moved)

    def test_overrides_and_bad_names(self):
        spec = settings(self.profile, "Custom", "dark", "#012345", "fit", self.wall, None)
        self.assertEqual((spec["name"], spec["accent"], spec["mode"]), ("Custom", "#012345", "dark"))
        for key, value in (("name", "X\n[Theme]"), ("name", "%TEMP%"), ("accent", "pink"),
                           ("image", "../image")):
            with self.assertRaises(ValueError):
                theme_bytes(dict(spec, **{key: value}))

    def test_no_overwrite_or_missing_assets(self):
        self.out.mkdir()
        with self.assertRaises(ValueError):
            build(self.out, self.spec, self.wall, None, True)
        with self.assertRaises(FileNotFoundError):
            settings(None, None, None, None, "fill", self.wall, self.out)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_cursor_table_and_invalid_headers(self):
        text = theme_bytes(dict(self.spec, pointers=True)).decode("utf-16")
        self.assertEqual(len(POINTERS), 17)
        for role, filename in POINTERS.items():
            self.assertIn(f"{role}={filename}\r\n", text)
        for name in ("wait.ani", "arrow.cur"):
            path = self.root / name
            path.write_bytes(b"broken")
            with self.assertRaises(ValueError):
                validate_cursor(path)
        path.write_bytes(struct.pack("<HHHBBBBHHII", 0, 2, 1, 32, 32, 0, 0, 33, 2, 1, 22)+b"x")
        with self.assertRaises(ValueError):
            validate_cursor(path)

    def test_replaced_wallpaper_detected(self):
        build(self.out, self.spec, self.wall, None, True)
        Image.new("RGB", (72, 48), "red").save(self.out / "DesktopBackground/Wallpaper.png")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            check(self.out)

    @unittest.skipUnless(os.name == "nt" and shutil.which("makecab.exe"), "Windows cabinet tools")
    def test_native_round_trip(self):
        build(self.out, self.spec, self.wall, None, False)
        pack = self.out / "Desktop.themepack"
        self.assertEqual(pack.read_bytes()[:4], b"MSCF")
        self.assertEqual(check(self.out), self.spec)
        pack.write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            check(self.out)
