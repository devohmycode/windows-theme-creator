# -*- coding: utf-8 -*-
"""Unit tests for mono_logo.py, import_glyph.py, logo_fetch.py, and themes.py."""
from __future__ import annotations

import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "icon-creator" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import import_glyph  # noqa: E402
import logo_fetch  # noqa: E402
import mono_logo  # noqa: E402
import themes  # noqa: E402


class TestMonoLogo(unittest.TestCase):
    def test_parse_opacity(self):
        self.assertAlmostEqual(mono_logo._parse_opacity("50%"), 0.5)
        self.assertAlmostEqual(mono_logo._parse_opacity("0.25"), 0.25)
        self.assertAlmostEqual(mono_logo._parse_opacity("inherit"), 1.0)
        self.assertAlmostEqual(mono_logo._parse_opacity(None), 1.0)

    def test_rgb_formats(self):
        self.assertEqual(mono_logo.rgb("#abc", {}), (170, 187, 204))
        self.assertEqual(mono_logo.rgb("#11223380", {}), (17, 34, 51))
        self.assertEqual(mono_logo.rgb("rgba(10, 20, 30, 0.5)", {}), (10.0, 20.0, 30.0))
        self.assertEqual(mono_logo.rgb("crimson", {}), (220, 20, 60))

    def test_convert_svg(self):
        sample = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
            '  <rect x="10" y="10" width="80" height="80" fill="crimson"/>'
            '  <rect x="20" y="20" width="20" height="20" fill="#FFFFFF"/>'
            '  <rect x="50" y="50" width="20" height="20" fill="#000000" opacity="20%"/>'
            '</svg>'
        )
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "in.svg", Path(tmp) / "out.svg"
            src.write_text(sample, encoding="utf-8")
            counts = mono_logo.convert(src, dst)
            self.assertEqual(counts, {"ink": 1, "cut": 1, "skipped": 1})
            root = ET.parse(dst).getroot()
            self.assertEqual(root.get("viewBox"), "0 0 100 100")


class TestImportGlyph(unittest.TestCase):
    def test_safe_xml_comment(self):
        cleaned = import_glyph._safe_xml_comment("foo --bar --- baz-")
        self.assertNotIn("--", cleaned)
        self.assertFalse(cleaned.endswith("-"))


class TestLogoFetch(unittest.TestCase):
    def test_builtin_connectors_are_valid(self):
        connectors = logo_fetch.load_connectors()
        self.assertGreaterEqual(len(connectors), 5)
        for name, c in connectors.items():
            self.assertEqual(logo_fetch.problems(c), [], f"connector {name} has problems")

    def test_http_rejects_non_http_scheme(self):
        with self.assertRaises(logo_fetch.FetchError):
            logo_fetch.http("file:///C:/Windows/win.ini")


class TestThemes(unittest.TestCase):
    def test_validate_accepts_valid_theme(self):
        spec = {
            "name": "custom-test",
            "description": "A minimal valid test theme",
            "materials": {"back": [{"L": 0.5}, {"L": 0.4}], "front": [{"L": 0.7}, {"L": 0.6}]},
            "emblem": {"paint": "mono", "color": "#FFFFFF"},
        }
        themes.validate(spec, reserved=themes.builtin_styles())

    def test_validate_rejects_reserved_name(self):
        spec = {"name": "obsidian", "description": "Conflicts with built-in style"}
        with self.assertRaises(ValueError):
            themes.validate(spec, reserved=themes.builtin_styles())


if __name__ == "__main__":
    unittest.main()
