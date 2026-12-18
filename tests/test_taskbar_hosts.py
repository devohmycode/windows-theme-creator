import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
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
    characteristics = 0x2000 if is_dll else 0x0002
    data[150:152] = characteristics.to_bytes(2, "little")
    return bytes(data)


def question_by_id(document: dict, qid: str) -> dict:
    return next(item for item in document["questions"] if item["id"] == qid)


def option_ids(document: dict, qid: str) -> list[str]:
    return [item["id"] for item in question_by_id(document, qid)["options"]]


def write_theme(folder: Path, material: str = "frosted acrylic", windows_text: str = "subtle translucent bar") -> Path:
    path = folder / "theme.json"
    path.write_text(json.dumps({
        "version": "1.0",
        "name": "Harbor",
        "preferred": "dark",
        "variants": {
            "dark": {
                "canvas": "#10141F",
                "surface": "#1A2030",
                "text": "#F2F4F8",
                "muted": "#9AA3B5",
                "border": "#2C3548",
                "accent": "#C47A2C",
                "onAccent": "#FFFFFF",
            },
            "light": {
                "canvas": "#F4F1EA",
                "surface": "#FFFFFF",
                "text": "#181C24",
                "muted": "#5C6470",
                "border": "#D4D8E0",
                "accent": "#9A5B1A",
                "onAccent": "#FFFFFF",
            },
        },
        "style": {"material": material},
        "components": {"windows": windows_text},
    }), encoding="utf-8")
    return path


class TaskbarHostTests(unittest.TestCase):
    def test_official_urls_assets_and_digests_are_pinned(self):
        with self.assertRaises(ValueError):
            hosts.validate_url("http://github.com/TranslucentTB/TranslucentTB/releases/download/2026.4/TranslucentTB-portable-x64.zip")
        with self.assertRaises(ValueError):
            hosts.validate_url("https://example.com/TranslucentTB-portable-x64.zip")
        with self.assertRaises(ValueError):
            hosts.validate_url(
                "https://github.com/other/TranslucentTB/releases/download/2026.4/TranslucentTB-portable-x64.zip",
                "TranslucentTB",
                "TranslucentTB",
            )
        selected = hosts.select_asset("translucenttb", [
            {
                "name": "TranslucentTB-portable-x64.zip",
                "browser_download_url": "https://github.com/TranslucentTB/TranslucentTB/releases/download/2026.4/TranslucentTB-portable-x64.zip",
                "digest": "sha256:" + ("ab" * 32),
                "size": 100,
                "tag": "2026.4",
            },
            {
                "name": "bundle.msixbundle",
                "browser_download_url": "https://github.com/TranslucentTB/TranslucentTB/releases/download/2026.4/bundle.msixbundle",
                "digest": "sha256:" + ("cd" * 32),
            },
        ])
        self.assertEqual(selected["name"], "TranslucentTB-portable-x64.zip")
        with self.assertRaises(ValueError):
            hosts.select_asset("translucenttb", [{
                "name": "TranslucentTB-portable-x64.zip",
                "browser_download_url": "https://github.com/TranslucentTB/TranslucentTB/releases/download/2026.4/TranslucentTB-portable-x64.zip",
            }])
        with self.assertRaises(ValueError):
            hosts.select_asset("windhawk", [{
                "name": "windhawk_setup.exe",
                "browser_download_url": "https://github.com/ramensoftware/windhawk/releases/download/v1.7.3/windhawk_setup.exe",
            }])

    def test_portable_zip_extract_pins_layout_and_rejects_extras(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            good = root / "TranslucentTB-portable-x64.zip"
            with zipfile.ZipFile(good, "w") as zf:
                zf.writestr("TranslucentTB.exe", tiny_pe64(is_dll=False))
                zf.writestr("ExplorerTAP.dll", tiny_pe64(is_dll=True))
                zf.writestr("ExplorerHooks.dll", tiny_pe64(is_dll=True))
                zf.writestr("Assets/SplashScreen.jpeg", b"jpeg")
            digest = hashlib.sha256(good.read_bytes()).hexdigest()
            sidecar = {
                "product": "translucenttb",
                "name": "TranslucentTB-portable-x64.zip",
                "url": "https://github.com/TranslucentTB/TranslucentTB/releases/download/2026.4/TranslucentTB-portable-x64.zip",
                "digest": digest,
                "tag": "2026.4",
            }
            good.with_suffix(".zip.source.json").write_text(json.dumps(sidecar), encoding="utf-8")
            dest = root / "ttb"
            result = hosts.install_translucenttb(good, dest, launch=False)
            self.assertTrue(result["ok"])
            self.assertFalse(result["launched"])
            self.assertTrue((dest / "TranslucentTB.exe").is_file())
            self.assertTrue((dest / "ExplorerTAP.dll").is_file())
            self.assertTrue((dest / "Assets" / "SplashScreen.jpeg").is_file())

            extra_exe = root / "bad.zip"
            with zipfile.ZipFile(extra_exe, "w") as zf:
                zf.writestr("TranslucentTB.exe", tiny_pe64(is_dll=False))
                zf.writestr("ExplorerTAP.dll", tiny_pe64(is_dll=True))
                zf.writestr("unexpected.exe", tiny_pe64(is_dll=False))
            with self.assertRaises(ValueError):
                hosts.extract_translucenttb(extra_exe, root / "out1")

            escaped = root / "escape.zip"
            with zipfile.ZipFile(escaped, "w") as zf:
                zf.writestr("../TranslucentTB.exe", tiny_pe64(is_dll=False))
                zf.writestr("ExplorerTAP.dll", tiny_pe64(is_dll=True))
            with self.assertRaises(ValueError):
                hosts.extract_translucenttb(escaped, root / "out2")

    def test_propose_fixtures_nothing_ttb_windhawk_and_both(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            theme = write_theme(root)

            # 1. Nothing installed
            found_none = hosts.detect(style.MemoryRegistry(), roots=[], path_dirs=[], packages_dir=root / "nopkg", running_exes=[], windhawk_mod_dirs=[])
            prop_none = hosts.proposal(found_none, theme=str(theme))
            path_q = question_by_id(prop_none, "path")
            self.assertTrue(path_q["ask"])
            rec_none = next(opt["id"] for opt in path_q["options"] if opt["recommended"])
            self.assertEqual(rec_none, "windows-settings")
            self.assertFalse(question_by_id(prop_none, "host")["ask"])

            # 2. TranslucentTB only (portable, active via acrylic accent)
            ttb_dir = root / "ttb"
            ttb_dir.mkdir()
            (ttb_dir / "TranslucentTB.exe").write_bytes(tiny_pe64(is_dll=False))
            (ttb_dir / "settings.json").write_text(json.dumps({"desktop_appearance": {"accent": "acrylic"}}), encoding="utf-8")
            found_ttb = hosts.detect(style.MemoryRegistry(), roots=[ttb_dir], path_dirs=[], packages_dir=root / "nopkg", running_exes=[], windhawk_mod_dirs=[])
            self.assertTrue(found_ttb["translucentTB"]["installed"])
            self.assertTrue(found_ttb["translucentTB"]["active"])
            prop_ttb = hosts.proposal(found_ttb, theme=str(theme))
            rec_ttb = next(opt["id"] for opt in question_by_id(prop_ttb, "path")["options"] if opt["recommended"])
            self.assertEqual(rec_ttb, "two-layers")

            # 3. Windhawk only (styler enabled)
            wh_reg = style.MemoryRegistry({
                ("HKLM", r"SOFTWARE\Windhawk"): {},
                ("HKLM", hosts.WINDHAWK_MODS_KEY + r"\windows-11-taskbar-styler"): {"Disabled": 0},
                ("HKLM", hosts.WINDHAWK_MODS_KEY + r"\windows-11-taskbar-styler\Settings"): {"theme": "DockLike"},
            })
            found_wh = hosts.detect(wh_reg, roots=[], path_dirs=[], packages_dir=root / "nopkg", running_exes=[], windhawk_mod_dirs=[])
            self.assertTrue(found_wh["windhawk"]["stylerEnabled"])
            prop_wh = hosts.proposal(found_wh, theme=str(theme))
            rec_wh = next(opt["id"] for opt in question_by_id(prop_wh, "path")["options"] if opt["recommended"])
            self.assertEqual(rec_wh, "two-layers")

            # 4. Both active -> conflict
            found_both = hosts.detect(wh_reg, roots=[ttb_dir], path_dirs=[], packages_dir=root / "nopkg", running_exes=[], windhawk_mod_dirs=[])
            self.assertTrue(found_both["conflict"])
            prop_both = hosts.proposal(found_both, theme=str(theme), path="agent")
            self.assertTrue(question_by_id(prop_both, "host")["ask"])
            self.assertEqual(option_ids(prop_both, "host"), ["translucenttb", "windhawk"])

    def test_decision_rule_all_six_cases(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            ttb_active_dir = root / "ttb_active"
            ttb_active_dir.mkdir()
            (ttb_active_dir / "TranslucentTB.exe").write_bytes(tiny_pe64())
            (ttb_active_dir / "settings.json").write_text(json.dumps({"desktop_appearance": {"accent": "acrylic"}}), encoding="utf-8")

            ttb_idle_dir = root / "ttb_idle"
            ttb_idle_dir.mkdir()
            (ttb_idle_dir / "TranslucentTB.exe").write_bytes(tiny_pe64())
            (ttb_idle_dir / "settings.json").write_text(json.dumps({"desktop_appearance": {"accent": "normal"}}), encoding="utf-8")

            wh_enabled_reg = style.MemoryRegistry({
                ("HKLM", r"SOFTWARE\Windhawk"): {},
                ("HKLM", hosts.WINDHAWK_MODS_KEY + r"\windows-11-taskbar-styler"): {"Disabled": 0},
            })
            wh_disabled_reg = style.MemoryRegistry({
                ("HKLM", r"SOFTWARE\Windhawk"): {},
                ("HKLM", hosts.WINDHAWK_MODS_KEY + r"\windows-11-taskbar-styler"): {"Disabled": 1},
            })
            empty_reg = style.MemoryRegistry()
            nopkg = root / "nopkg"

            # Rule 1: active TTB + enabled Windhawk -> ask host
            f1 = hosts.detect(wh_enabled_reg, roots=[ttb_active_dir], path_dirs=[], packages_dir=nopkg, running_exes=[], windhawk_mod_dirs=[])
            d1 = hosts.decide_agent_path(f1)
            self.assertEqual(d1["ruleLine"], 1)
            self.assertTrue(d1["askHost"])
            self.assertIsNone(d1["host"])

            # Rule 2: TTB installed (idle or active) + Windhawk not enabled -> two-layers + translucenttb
            f2 = hosts.detect(wh_disabled_reg, roots=[ttb_idle_dir], path_dirs=[], packages_dir=nopkg, running_exes=[], windhawk_mod_dirs=[])
            d2 = hosts.decide_agent_path(f2)
            self.assertEqual(d2["ruleLine"], 2)
            self.assertEqual(d2["path"], "two-layers")
            self.assertEqual(d2["host"], "translucenttb")

            # Rule 3: idle TTB + enabled Windhawk -> two-layers + windhawk (idle settings untouched)
            f3 = hosts.detect(wh_enabled_reg, roots=[ttb_idle_dir], path_dirs=[], packages_dir=nopkg, running_exes=[], windhawk_mod_dirs=[])
            self.assertTrue(f3["translucentTB"]["idle"])
            d3 = hosts.decide_agent_path(f3)
            self.assertEqual(d3["ruleLine"], 3)
            self.assertEqual(d3["path"], "two-layers")
            self.assertEqual(d3["host"], "windhawk")
            plan3 = style.build_plan(wh_enabled_reg, f3, path="agent")
            self.assertIsNone(plan3["translucentTB"])
            self.assertEqual(plan3["host"], "windhawk")

            # Rule 4: enabled Windhawk + no TTB -> two-layers + windhawk
            f4 = hosts.detect(wh_enabled_reg, roots=[], path_dirs=[], packages_dir=nopkg, running_exes=[], windhawk_mod_dirs=[])
            d4 = hosts.decide_agent_path(f4)
            self.assertEqual(d4["ruleLine"], 4)
            self.assertEqual(d4["path"], "two-layers")
            self.assertEqual(d4["host"], "windhawk")

            # Rule 5: disabled styler + no TTB -> windows-settings, does not enable mod
            f5 = hosts.detect(wh_disabled_reg, roots=[], path_dirs=[], packages_dir=nopkg, running_exes=[], windhawk_mod_dirs=[])
            d5 = hosts.decide_agent_path(f5)
            self.assertEqual(d5["ruleLine"], 5)
            self.assertEqual(d5["path"], "windows-settings")
            self.assertIsNone(d5["host"])

            # Rule 6: neither installed -> windows-settings
            f6 = hosts.detect(empty_reg, roots=[], path_dirs=[], packages_dir=nopkg, running_exes=[], windhawk_mod_dirs=[])
            d6 = hosts.decide_agent_path(f6)
            self.assertEqual(d6["ruleLine"], 6)
            self.assertEqual(d6["path"], "windows-settings")
            self.assertIsNone(d6["host"])

    def test_two_layers_and_translucenttb_missing_hosts_install_options(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            found_none = hosts.detect(style.MemoryRegistry(), roots=[], path_dirs=[], packages_dir=root / "nopkg", running_exes=[], windhawk_mod_dirs=[])
            prop_two = hosts.proposal(found_none, path="two-layers")
            install_q = question_by_id(prop_two, "install")
            self.assertTrue(install_q["ask"])
            self.assertEqual(
                [opt["id"] for opt in install_q["options"]],
                ["install-translucenttb", "install-windhawk", "already-installed", "windows-only"],
            )
            self.assertTrue(install_q["options"][0]["recommended"])

            prop_ttb = hosts.proposal(found_none, path="translucenttb")
            install_ttb = question_by_id(prop_ttb, "install")
            self.assertTrue(install_ttb["ask"])
            self.assertEqual(
                [opt["id"] for opt in install_ttb["options"]],
                ["install-translucenttb", "already-installed", "stop"],
            )

    def test_two_settings_files_ask_copy_unless_running_process_disambiguates(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            pkg_dir = root / "Packages"
            store_roaming = pkg_dir / "28017CharlesMilette.TranslucentTB_v826wp6bftszj" / "RoamingState"
            store_roaming.mkdir(parents=True)
            store_settings = store_roaming / "settings.json"
            store_settings.write_text(json.dumps({"desktop_appearance": {"accent": "normal"}}), encoding="utf-8")

            portable_dir = root / "Portable"
            portable_dir.mkdir()
            portable_exe = portable_dir / "TranslucentTB.exe"
            portable_exe.write_bytes(tiny_pe64())
            portable_settings = portable_dir / "settings.json"
            portable_settings.write_text(json.dumps({"desktop_appearance": {"accent": "normal"}}), encoding="utf-8")

            found_ambig = hosts.detect(
                style.MemoryRegistry(),
                roots=[portable_dir],
                path_dirs=[],
                packages_dir=pkg_dir,
                running_exes=[],
                windhawk_mod_dirs=[],
            )
            self.assertEqual(len(found_ambig["translucentTB"]["copies"]), 2)
            prop_ambig = hosts.proposal(found_ambig, path="translucenttb")
            copy_q = question_by_id(prop_ambig, "copy")
            self.assertTrue(copy_q["ask"])
            self.assertEqual(len(copy_q["options"]), 2)

            # Now portable process is running -> disambiguates without asking copy
            found_running = hosts.detect(
                style.MemoryRegistry(),
                roots=[portable_dir],
                path_dirs=[],
                packages_dir=pkg_dir,
                running_exes=[portable_exe],
                windhawk_mod_dirs=[],
            )
            prop_running = hosts.proposal(found_running, path="translucenttb")
            self.assertFalse(question_by_id(prop_running, "copy")["ask"])
            selected, needs = hosts.select_ttb_copy(found_running)
            self.assertFalse(needs)
            self.assertEqual(Path(selected["settingsPath"]).resolve(), portable_settings.resolve())

    def test_rrggbbaa_format_and_settings_merge_preserves_unknown_and_rules(self):
        self.assertEqual(hosts.format_rrggbbaa("#10141f", 0x40), "#10141F40")
        self.assertEqual(hosts.format_rrggbbaa("1e1e1e", 0x80), "#1E1E1E80")
        self.assertEqual(hosts.format_rrggbbaa("#10141F", 0x00), "#10141F00")
        self.assertEqual(hosts.format_rrggbbaa("#10141F", 0xFF), "#10141FFF")

        existing = {
            "custom_unknown_key": {"nested": [1, 2, 3]},
            "hide_tray": True,
            "language": "fr-FR",
            "verbosity": "warn",
            "ignored_windows": {"process_name": ["obs64.exe"]},
            "visible_window_appearance": {
                "enabled": True,
                "accent": "opaque",
                "color": "#222222FF",
                "rules": {"process_name": {"code.exe": {"accent": "clear"}}},
            },
            "desktop_appearance": {"accent": "normal", "color": "#00000000", "show_line": True, "show_peek": True},
            "maximized_window_appearance": {
                "enabled": False,
                "accent": "normal",
                "color": "#00000000",
                "show_line": True,
                "rules": {"window_class": {"Chrome_WidgetWin_1": {"accent": "opaque"}}},
            },
        }
        merged, diff = hosts.merge_ttb_settings(existing, "tinted-acrylic", canvas="#10141F", accent="#C47A2C")
        self.assertEqual(merged["custom_unknown_key"], {"nested": [1, 2, 3]})
        self.assertTrue(merged["hide_tray"])
        self.assertEqual(merged["language"], "fr-FR")
        self.assertEqual(merged["verbosity"], "warn")
        self.assertEqual(merged["ignored_windows"], {"process_name": ["obs64.exe"]})
        self.assertEqual(merged["visible_window_appearance"]["rules"]["process_name"]["code.exe"]["accent"], "clear")
        self.assertEqual(merged["maximized_window_appearance"]["rules"]["window_class"]["Chrome_WidgetWin_1"]["accent"], "opaque")
        self.assertTrue(merged["desktop_appearance"]["show_peek"])
        self.assertEqual(merged["desktop_appearance"]["accent"], "acrylic")
        self.assertEqual(merged["desktop_appearance"]["color"], "#10141F40")
        self.assertFalse(merged["desktop_appearance"]["show_line"])
        self.assertTrue(merged["maximized_window_appearance"]["enabled"])
        self.assertEqual(merged["maximized_window_appearance"]["accent"], "opaque")
        self.assertEqual(merged["maximized_window_appearance"]["color"], "#10141FFF")
        self.assertFalse(merged["maximized_window_appearance"]["show_line"])
        self.assertTrue(any(item["field"] == "desktop_appearance.color" for item in diff))

        # windows-default leaves existing show_line intact
        reset, _ = hosts.merge_ttb_settings(existing, "windows-default")
        self.assertEqual(reset["desktop_appearance"]["accent"], "normal")
        self.assertTrue(reset["desktop_appearance"]["show_line"])
        self.assertFalse(reset["maximized_window_appearance"]["enabled"])
        self.assertTrue(reset["maximized_window_appearance"]["show_line"])

    def test_recommended_preset_follows_profile_text(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for material, win_text, expected in (
                ("frosted acrylic", "clean frame", "tinted-acrylic"),
                ("smoked glass", "soft panes", "tinted-acrylic"),
                ("clear lacquer", "clean desktop", "clear-desktop"),
                ("matte stone", "transparent floating bar", "clear-desktop"),
                ("brushed aluminum", "quiet surfaces", "tinted-acrylic"),
            ):
                theme = write_theme(root, material=material, windows_text=win_text)
                self.assertEqual(hosts.recommend_ttb_preset(str(theme)), expected, f"failed for {material} / {win_text}")

    def test_windhawk_theme_enum_parsing(self):
        sample = """
// ==WindhawkModSettings==
/*
- theme: ""
  $name: Theme
  $options:
  - "": None
  - TranslucentTaskbar: TranslucentTaskbar
  - DockLike: DockLike
  - OS26_Liquid_Glass_variant_ClearMacDockCompact: >-
      OS26 Liquid Glass (Clear MacDock Compact)
- styleConstants: [""]
*/
// ==/WindhawkModSettings==
"""
        parsed = hosts.parse_windhawk_theme_options(sample)
        ids = [item["id"] for item in parsed]
        self.assertEqual(ids, ["TranslucentTaskbar", "DockLike", "OS26_Liquid_Glass_variant_ClearMacDockCompact"])
        self.assertEqual(parsed[-1]["label"], "OS26 Liquid Glass (Clear MacDock Compact)")


if __name__ == "__main__":
    unittest.main()
