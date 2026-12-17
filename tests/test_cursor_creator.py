"""Standalone cursor tests. No system pointers, renderer or network required."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

SKILL = Path(__file__).resolve().parents[1] / "skills" / "cursor-creator"


class CursorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cli = shutil.copytree(SKILL, self.root / "isolated") / "scripts" / "cursors.py"
        self.out = self.root / "output directory"

    def run_cli(self, command, *args, ok=True):
        result = subprocess.run([sys.executable, "-EB", self.cli, command, "--root", self.out, *args],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result.stdout

    def test_isolated_default_and_custom(self):
        r = json.loads(self.run_cli("plan", "--style", "obsidian", "--form", "modern",
                                    "--variant", "sky,sky,plum=#778899", "--json"))
        self.assertEqual([Path(s["folder"]).name for s in r["sets"]], ["modern", "modern-plum"])
        self.assertFalse(self.out.exists())

    def test_invalid_selection_leaves_series_alone(self):
        self.run_cli("build", "--accent", "blue", "--style", "missing", ok=False)
        self.run_cli("plan", "--variant", "sky=#EEEEEE", ok=False)
        self.run_cli("plan", "--style", "../escape", ok=False)
        self.assertFalse(self.out.exists())

    def test_collection_and_archive(self):
        for name in ["_archive", "stained-glass"]:
            folder = self.out / name / "PNG"
            folder.mkdir(parents=True)
            Image.new("RGB", (25, 25), "#0066BB").save(folder / "logo.png")
        catalog = json.loads(self.run_cli("styles", "--json"))
        self.assertEqual(catalog["collections"], {"stained-glass": "sample"})
        result = json.loads(self.run_cli("plan", "--icons", folder.parent, "--method", "palette", "--json"))
        self.assertEqual(result["sets"][0]["accent"], "#0868B8")

    def test_theme_profile_and_missing_fields(self):
        theme = self.root / "theme.json"
        theme.write_text('{"name":"Ink","variants":{"light":{"canvas":"#FAFAFA",'
                         '"text":"#080808","accent":"#7766EE"}},"preferred":"light"}')
        row = json.loads(self.run_cli("plan", "--theme", theme, "--json"))["sets"][0]
        self.assertEqual((row["body"], row["outline"], row["variant"]), ("#FAFAFA", "#080808", "theme-light"))
        self.run_cli("plan", "--theme", theme, "--mode", "dark", ok=False)
        self.run_cli("plan", "--theme", theme, "--style", "obsidian", ok=False)
        theme.write_text("{}")
        self.run_cli("plan", "--theme", theme, ok=False)
        self.assertFalse(self.out.exists())

    def test_partial_catalog(self):
        (self.out / "_source").mkdir(parents=True)
        (self.out / "_source/series.json").write_text('{"styles":["flat","unknown"]}')
        rows = json.loads(self.run_cli("plan", "--json"))
        self.assertEqual([r["style"] for r in rows["sets"]], ["flat"])

    def test_build_check_preview_repair(self):
        # Replace SVG rendering only. Exercise the real roles, writer, readers and gallery.
        stub = """
import sys
sys.path.insert(0, sys.argv.pop(1))
import cursors as c
from PIL import Image
def render(jobs, sizes=c.SIZES):
    tiles = {n: Image.new("RGBA", (n, n), "#222222") for n in sizes}
    return {key: tiles for key, _, _ in jobs}
c.render_drawings = render
c.main()
"""
        args = ["--style", "obsidian", "--form", "modern", "--variant", "sky"]
        subprocess.run([sys.executable, "-EB", "-c", stub, self.cli.parent, "build",
                        "--root", self.out, *args], check=True, capture_output=True)
        self.run_cli("check", *args)
        self.run_cli("preview", *args)
        page = (self.out / "_source/cursors/index.html").read_text(encoding="utf-8")
        self.assertEqual(page.count('class="tile"'), 17)
        self.assertEqual(page.count("data:image/png;base64,"), 20)
        self.assertEqual(page.count('class="moving"'), 2)
        self.assertEqual(json.loads(self.run_cli("plan", *args, "--missing", "--json"))["count"], 0)
        folder = self.out / "obsidian/cursors/modern"
        path = folder / "arrow.cur"
        data = bytearray(path.read_bytes())
        data[10] ^= 1
        path.write_bytes(data)
        self.run_cli("check", *args, ok=False)
        data[10] ^= 1
        path.write_bytes(data)
        path = folder / "wait.ani"
        path.write_bytes(path.read_bytes()[:-25])
        self.run_cli("check", *args, ok=False)
        self.assertEqual(json.loads(self.run_cli("plan", *args, "--missing", "--json"))["count"], 1)

    @unittest.skipUnless(shutil.which("powershell"), "Windows PowerShell required")
    def test_registry_lifecycle_in_memory(self):
        script = (self.cli.parent / "apply_cursors.ps1").read_text(encoding="utf-8")
        # Strip the native interop block and replace both registry paths before running.
        fake = (script[:script.index("Add-Type")] + script[script.index("$SetFolder ="):]
                .replace("[PointerScheme]::Reload()", "$true"))
        fake = fake.replace("HKCU:", "MockDrive:")
        self.assertFalse(any(x in fake for x in ("HKCU:", "user32", "PointerScheme", "Add-Type")))
        sample = self.root / "mock.ps1"
        sample.write_text(fake, encoding="utf-8")
        result = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                 Path(__file__).with_name("mock_cursor_registry.ps1"), sample, self.root],
                                capture_output=True, text=True, errors="replace")
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
