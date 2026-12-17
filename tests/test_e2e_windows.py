# -*- coding: utf-8 -*-
"""Windows end-to-end smoke test: build an icon, check incremental cache, verify and lint."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "icon-creator" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def _has_browser() -> bool:
    import engine
    try:
        return engine.browser().is_file()
    except SystemExit:
        return False


@unittest.skipUnless(sys.platform == "win32" and _has_browser(), "requires Windows and headless Edge/Chrome")
class TestEndToEndWindows(unittest.TestCase):
    def test_build_incremental_verify_and_lint(self):
        with tempfile.TemporaryDirectory() as tmp:
            r1 = subprocess.run(
                [sys.executable, str(SCRIPTS / "folder_icons.py"), "--root", tmp,
                 "Text", "--emblem", "text", "--color", "#3E63DD", "--shape", "file"],
                capture_output=True, text=True, check=False, timeout=120,
            )
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            ico = Path(tmp) / "Text.ico"
            self.assertTrue(ico.is_file())

            # Second build should hit the incremental cache.
            r2 = subprocess.run(
                [sys.executable, str(SCRIPTS / "folder_icons.py"), "--root", tmp, "Text"],
                capture_output=True, text=True, check=False, timeout=60,
            )
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            self.assertIn("up to date", r2.stdout)

            # Windows native LoadImage verification (text and JSON).
            rv = subprocess.run(
                [sys.executable, str(SCRIPTS / "ico_tool.py"), "verify", str(ico), "--json"],
                capture_output=True, text=True, check=False, timeout=60,
            )
            self.assertEqual(rv.returncode, 0, rv.stdout + rv.stderr)
            import json
            verify_data = json.loads(rv.stdout)
            self.assertTrue(verify_data[0]["ok"])

            # List series as JSON.
            rlist = subprocess.run(
                [sys.executable, str(SCRIPTS / "folder_icons.py"), "--root", tmp, "--list", "--json"],
                capture_output=True, text=True, check=False, timeout=60,
            )
            self.assertEqual(rlist.returncode, 0, rlist.stdout + rlist.stderr)
            list_data = json.loads(rlist.stdout)
            self.assertEqual(list_data["icons"][0]["name"], "Text")
            self.assertEqual(list_data["icons"][0]["missing"], [])

            # Legibility lint.
            rl = subprocess.run(
                [sys.executable, str(SCRIPTS / "ico_tool.py"), "lint", str(ico)],
                capture_output=True, text=True, check=False, timeout=60,
            )
            self.assertEqual(rl.returncode, 0, rl.stdout + rl.stderr)


if __name__ == "__main__":
    unittest.main()
