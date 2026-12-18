import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "taskbar-styler" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import taskbar_style as style

hosts = style.hosts


def tiny_pe64(is_dll: bool = False) -> bytes:
    data = bytearray(160)
    data[0:2] = b"MZ"
    data[0x3C:0x40] = (128).to_bytes(4, "little")
    data[128:132] = b"PE\0\0"
    data[132:134] = (0x8664).to_bytes(2, "little")
    data[150:152] = (0x2000 if is_dll else 0x0002).to_bytes(2, "little")
    return bytes(data)


def write_theme(folder: Path, canvas: str = "#10141F", accent: str = "#B75B09", material: str = "acrylic") -> Path:
    path = folder / "theme.json"
    path.write_text(json.dumps({
        "version": "1.0",
        "name": "CopperHarbor",
        "preferred": "dark",
        "variants": {
            "dark": {"canvas": canvas, "accent": accent},
            "light": {"canvas": "#F4F1EA", "accent": "#8A4306"},
        },
        "style": {"material": material},
        "components": {"windows": "translucent"},
    }), encoding="utf-8")
    return path


class TaskbarStyleTests(unittest.TestCase):
    def test_plan_does_not_write_registry_or_settings(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            theme = write_theme(root)
            ttb_dir = root / "ttb"
            ttb_dir.mkdir()
            (ttb_dir / "TranslucentTB.exe").write_bytes(tiny_pe64())
            settings = ttb_dir / "settings.json"
            original_settings = json.dumps({"desktop_appearance": {"accent": "normal"}, "hide_tray": True})
            settings.write_text(original_settings, encoding="utf-8")

            reg = style.MemoryRegistry({
                ("HKCU", style.ADVANCED_KEY): {"TaskbarAl": 1},
                ("HKCU", style.PERSONALIZE_KEY): {"ColorPrevalence": 0, "EnableTransparency": 1},
            })
            found = hosts.detect(reg, roots=[ttb_dir], path_dirs=[], packages_dir=root / "nopkg", running_exes=[], windhawk_mod_dirs=[])
            plan = style.build_plan(reg, found, path="two-layers", preset="tinted-acrylic", windows_preset="accent-left", theme=str(theme))

            self.assertFalse(plan["applied"])
            self.assertEqual(settings.read_text(encoding="utf-8"), original_settings)
            self.assertEqual(reg.read_value("HKCU", style.ADVANCED_KEY, "TaskbarAl"), 1)
            self.assertEqual(reg.read_value("HKCU", style.PERSONALIZE_KEY, "ColorPrevalence"), 0)
            self.assertIn(style.SYSTEM_ACCENT_NOTE, plan["notes"])
            self.assertIn(hosts.EXPLORER_TAP_RISK_NOTE, plan["notes"])
            self.assertEqual(plan["translucentTB"]["desktop"]["color"], "#10141F40")
            self.assertEqual(plan["translucentTB"]["maximized"]["color"], "#10141FFF")

    def test_material_preset_requires_profile_or_color_while_windows_default_plans(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            ttb_dir = root / "ttb"
            ttb_dir.mkdir()
            (ttb_dir / "TranslucentTB.exe").write_bytes(tiny_pe64())
            (ttb_dir / "settings.json").write_text(json.dumps({"desktop_appearance": {"accent": "normal"}}), encoding="utf-8")
            reg = style.MemoryRegistry()
            found = hosts.detect(reg, roots=[ttb_dir], path_dirs=[], packages_dir=root / "nopkg", running_exes=[], windhawk_mod_dirs=[])

            for preset in ("tinted-acrylic", "clear-desktop", "opaque-accent"):
                with self.assertRaises(ValueError):
                    style.build_plan(reg, found, path="translucenttb", preset=preset)

            # propose should ask color and only offer windows-default
            prop = hosts.proposal(found, path="translucenttb")
            color_q = next(q for q in prop["questions"] if q["id"] == "color")
            preset_q = next(q for q in prop["questions"] if q["id"] == "preset")
            self.assertTrue(color_q["ask"])
            self.assertEqual([o["id"] for o in preset_q["options"]], ["windows-default"])

            # windows-default still plans without profile or --color
            plan_default = style.build_plan(reg, found, path="translucenttb", preset="windows-default")
            self.assertEqual(plan_default["translucentTB"]["desktop"]["accent"], "normal")
            self.assertFalse(plan_default["translucentTB"]["maximized"]["enabled"])

            # --color unlocks tinted presets
            plan_color = style.build_plan(reg, found, path="translucenttb", preset="opaque-accent", color="#224466")
            self.assertEqual(plan_color["translucentTB"]["desktop"]["color"], "#224466FF")

    def test_blur_is_not_a_preset_and_explicit_blur_states_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            theme = write_theme(root)
            ttb_dir = root / "ttb"
            ttb_dir.mkdir()
            (ttb_dir / "TranslucentTB.exe").write_bytes(tiny_pe64())
            (ttb_dir / "settings.json").write_text("{}", encoding="utf-8")
            reg = style.MemoryRegistry()
            found = hosts.detect(reg, roots=[ttb_dir], path_dirs=[], packages_dir=root / "nopkg", running_exes=[], windhawk_mod_dirs=[])
            prop = hosts.proposal(found, path="translucenttb", theme=str(theme))
            preset_q = next(q for q in prop["questions"] if q["id"] == "preset")
            self.assertNotIn("blur", [o["id"] for o in preset_q["options"]])

            plan_blur = style.build_plan(reg, found, path="translucenttb", preset="blur", theme=str(theme))
            self.assertEqual(plan_blur["translucentTB"]["desktop"]["accent"], "blur")
            self.assertIn(hosts.BLUR_LIMIT_NOTE, plan_blur["notes"])

    def test_apply_requires_yes_and_refuses_unresolved_conflict(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            theme = write_theme(root)
            ttb_dir = root / "ttb"
            ttb_dir.mkdir()
            (ttb_dir / "TranslucentTB.exe").write_bytes(tiny_pe64())
            settings = ttb_dir / "settings.json"
            settings.write_text(json.dumps({"desktop_appearance": {"accent": "acrylic"}}), encoding="utf-8")

            reg = style.MemoryRegistry()
            found_clean = hosts.detect(reg, roots=[ttb_dir], path_dirs=[], packages_dir=root / "nopkg", running_exes=[], windhawk_mod_dirs=[])
            plan = style.build_plan(reg, found_clean, path="translucenttb", preset="clear-desktop", theme=str(theme))
            state = root / "state.json"

            # Refuses without --yes
            code, res_no_yes = style.apply_plan(plan, reg, state, yes=False, found_live=found_clean)
            self.assertEqual(code, 2)
            self.assertFalse(res_no_yes["applied"])

            # Refuses when live check finds an unresolved host conflict (Windhawk enabled after plan)
            conflict_reg = style.MemoryRegistry({
                ("HKLM", r"SOFTWARE\Windhawk"): {},
                ("HKLM", hosts.WINDHAWK_MODS_KEY + r"\windows-11-taskbar-styler"): {"Disabled": 0},
            })
            found_conflict = hosts.detect(conflict_reg, roots=[ttb_dir], path_dirs=[], packages_dir=root / "nopkg", running_exes=[], windhawk_mod_dirs=[])
            code, res_conflict = style.apply_plan(plan, conflict_reg, state, yes=True, found_live=found_conflict)
            self.assertEqual(code, 2)
            self.assertFalse(res_conflict["applied"])
            self.assertIn("Windhawk", res_conflict["reason"])

    def test_apply_and_restore_round_trip_registry_and_settings_even_during_conflict(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            theme = write_theme(root, canvas="#10141F", accent="#B75B09")
            ttb_dir = root / "ttb"
            ttb_dir.mkdir()
            (ttb_dir / "TranslucentTB.exe").write_bytes(tiny_pe64())
            settings = ttb_dir / "settings.json"
            original_json = json.dumps({
                "hide_tray": True,
                "desktop_appearance": {"accent": "normal", "color": "#00000000", "show_line": True},
                "maximized_window_appearance": {"enabled": False, "accent": "normal"},
            }, indent=2) + "\n"
            settings.write_text(original_json, encoding="utf-8")

            original_palette = bytes(range(32))
            reg = style.MemoryRegistry({
                ("HKCU", style.ADVANCED_KEY): {"TaskbarAl": 1},
                ("HKCU", style.PERSONALIZE_KEY): {"ColorPrevalence": 0, "EnableTransparency": 1},
                ("HKCU", style.DWM_KEY): {"AccentColor": 0xFF112233, "ColorizationColor": 0xC4332211, "ColorizationAfterglow": 0xC4332211},
                ("HKCU", style.ACCENT_KEY): {"AccentColorMenu": 0xFF112233, "StartColorMenu": 0xFF0A141E, "AccentPalette": original_palette},
            })
            found = hosts.detect(reg, roots=[ttb_dir], path_dirs=[], packages_dir=root / "nopkg", running_exes=[], windhawk_mod_dirs=[])
            plan = style.build_plan(reg, found, path="two-layers", preset="tinted-acrylic", windows_preset="accent-left", theme=str(theme))
            state = root / "study-state.json"

            code, applied = style.apply_plan(plan, reg, state, yes=True, found_live=found)
            self.assertEqual(code, 0)
            self.assertTrue(applied["applied"])
            self.assertEqual(reg.read_value("HKCU", style.ADVANCED_KEY, "TaskbarAl"), 0)
            self.assertEqual(reg.read_value("HKCU", style.PERSONALIZE_KEY, "ColorPrevalence"), 1)
            # #B75B09 -> AABBGGRR = 0xFF095BB7
            self.assertEqual(reg.read_value("HKCU", style.DWM_KEY, "AccentColor"), 0xFF095BB7)
            self.assertEqual(reg.read_value("HKCU", style.ACCENT_KEY, "AccentColorMenu"), 0xFF095BB7)
            self.assertEqual(len(reg.read_value("HKCU", style.ACCENT_KEY, "AccentPalette")), 32)
            # EnableTransparency must never be touched
            self.assertEqual(reg.read_value("HKCU", style.PERSONALIZE_KEY, "EnableTransparency"), 1)

            written_ttb = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(written_ttb["desktop_appearance"]["accent"], "acrylic")
            self.assertEqual(written_ttb["desktop_appearance"]["color"], "#10141F40")
            self.assertTrue(written_ttb["hide_tray"])

            # Simulate Windhawk mod becoming enabled -> restore MUST still succeed during a conflict
            reg.write_dword("HKLM", hosts.WINDHAWK_MODS_KEY + r"\windows-11-taskbar-styler", "Disabled", 0)
            code, restored = style.restore_state(state, reg)
            self.assertEqual(code, 0)
            self.assertTrue(restored["ok"])
            self.assertEqual(reg.read_value("HKCU", style.ADVANCED_KEY, "TaskbarAl"), 1)
            self.assertEqual(reg.read_value("HKCU", style.PERSONALIZE_KEY, "ColorPrevalence"), 0)
            self.assertEqual(reg.read_value("HKCU", style.DWM_KEY, "AccentColor"), 0xFF112233)
            self.assertEqual(reg.read_value("HKCU", style.ACCENT_KEY, "AccentPalette"), original_palette)
            self.assertEqual(settings.read_text(encoding="utf-8"), original_json)
            self.assertFalse(state.exists())

    def test_windhawk_apply_and_restore_only_writes_listed_theme(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            mod_dir = root / "ModsSource"
            mod_dir.mkdir()
            (mod_dir / "windows-11-taskbar-styler.wh.cpp").write_text(
                "// ==WindhawkModSettings==\n/*\n- theme: \"\"\n  $options:\n  - \"\": None\n  - DockLike: DockLike\n*/\n// ==/WindhawkModSettings==\n",
                encoding="utf-8",
            )
            mod_key = hosts.WINDHAWK_MODS_KEY + r"\windows-11-taskbar-styler"
            reg = style.MemoryRegistry({
                ("HKLM", r"SOFTWARE\Windhawk"): {},
                ("HKLM", mod_key): {"Disabled": 0},
                ("HKLM", mod_key + r"\Settings"): {"theme": "TranslucentTaskbar"},
            })
            found = hosts.detect(reg, roots=[], path_dirs=[], packages_dir=root / "nopkg", running_exes=[], windhawk_mod_dirs=[mod_dir])
            self.assertEqual([t["id"] for t in found["windhawk"]["themes"]], ["DockLike"])

            with self.assertRaises(ValueError):
                style.build_plan(reg, found, path="two-layers", host="windhawk", preset="NotInModList")

            plan = style.build_plan(reg, found, path="two-layers", host="windhawk", preset="DockLike", windows_preset="keep")
            state = root / "wh-state.json"
            code, applied = style.apply_plan(plan, reg, state, yes=True, found_live=found)
            self.assertEqual(code, 0)
            self.assertEqual(applied["appliedWindhawk"], ["theme"])
            self.assertEqual(reg.read_value("HKLM", mod_key + r"\Settings", "theme"), "DockLike")

            code, _ = style.restore_state(state, reg)
            self.assertEqual(code, 0)
            self.assertEqual(reg.read_value("HKLM", mod_key + r"\Settings", "theme"), "TranslucentTaskbar")

    def test_preview_html_contains_desktop_and_maximized_states(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            theme = write_theme(root)
            ttb_dir = root / "ttb"
            ttb_dir.mkdir()
            (ttb_dir / "TranslucentTB.exe").write_bytes(tiny_pe64())
            (ttb_dir / "settings.json").write_text("{}", encoding="utf-8")

            reg = style.MemoryRegistry()
            found = hosts.detect(reg, roots=[ttb_dir], path_dirs=[], packages_dir=root / "nopkg", running_exes=[], windhawk_mod_dirs=[])
            plan = style.build_plan(reg, found, path="two-layers", preset="tinted-acrylic", windows_preset="accent-left", theme=str(theme))
            html = style.render_preview_html(plan)

            self.assertIn("Desktop", html)
            self.assertIn("Maximized", html)
            self.assertIn('id="state-desktop"', html)
            self.assertIn('id="state-maximized"', html)
            self.assertIn('data-state="desktop"', html)
            self.assertIn('data-state="maximized"', html)
            self.assertIn("align-left", html)
            self.assertIn("#10141F40", html)
            self.assertIn("#10141FFF", html)
            self.assertIn("line-off", html)

    def test_windows_accent_bar_without_profile_leaves_accent_bytes_untouched(self):
        reg = style.MemoryRegistry({
            ("HKCU", style.PERSONALIZE_KEY): {"ColorPrevalence": 0},
            ("HKCU", style.DWM_KEY): {"AccentColor": 0xFF123456},
        })
        found = hosts.detect(reg, roots=[], path_dirs=[], packages_dir=Path("/nonexistent"), running_exes=[], windhawk_mod_dirs=[])
        plan = style.build_plan(reg, found, path="windows-settings", preset="accent-bar")
        names = [c["name"] for c in plan["windows"]["changes"]]
        self.assertEqual(names, ["ColorPrevalence"])
        self.assertFalse(plan["windows"]["accentBytesChanged"])
        self.assertIn(style.NO_PROFILE_ACCENT_NOTE, plan["notes"])

    def test_cli_plan_preview_and_apply_refusal(self):
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            theme = write_theme(root)
            out_dir = root / "Study" / "Taskbar"

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = style.main([
                    "plan",
                    "--path", "windows-settings",
                    "--preset", "accent-left",
                    "--theme", str(theme),
                    "--output", str(out_dir),
                ])
            self.assertEqual(code, 0)
            plan_file = out_dir / "plan.json"
            self.assertTrue(plan_file.is_file())
            planned = json.loads(buf.getvalue())
            self.assertEqual(planned["path"], "windows-settings")

            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                code2 = style.main([
                    "preview",
                    "--plan", str(plan_file),
                    "--output", str(out_dir),
                ])
            self.assertEqual(code2, 0)
            html_file = out_dir / "index.html"
            self.assertTrue(html_file.is_file())
            self.assertIn("Desktop", html_file.read_text(encoding="utf-8"))
            self.assertIn("Maximized", html_file.read_text(encoding="utf-8"))

            buf3 = io.StringIO()
            with contextlib.redirect_stdout(buf3):
                code3 = style.main(["apply", "--plan", str(plan_file)])
            self.assertEqual(code3, 2)
            self.assertFalse(json.loads(buf3.getvalue())["applied"])


if __name__ == "__main__":
    unittest.main()
