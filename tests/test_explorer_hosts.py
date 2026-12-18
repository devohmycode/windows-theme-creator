import hashlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "explorer-styler" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import explorer_style as style
import hosts


def tiny_dll() -> bytes:
    data = bytearray(160)
    data[0:2] = b"MZ"
    data[0x3C:0x40] = (128).to_bytes(4, "little")
    data[128:132] = b"PE\0\0"
    data[132:134] = (0x8664).to_bytes(2, "little")
    data[150:152] = (0x2000).to_bytes(2, "little")
    return bytes(data)


def option_ids(document, question_id):
    question = next(item for item in document["questions"] if item["id"] == question_id)
    return [item["id"] for item in question["options"]]


class HostTests(unittest.TestCase):
    def test_official_urls_and_assets_are_pinned(self):
        with self.assertRaises(ValueError):
            hosts.validate_url("http://github.com/Maplespe/ExplorerBlurMica/releases/download/2.1.0/Release_x64.zip")
        with self.assertRaises(ValueError):
            hosts.validate_url("https://example.com/Release_x64.zip")
        with self.assertRaises(ValueError):
            hosts.validate_url(
                "https://github.com/other/ExplorerBlurMica/releases/download/2.1.0/Release_x64.zip",
                "Maplespe",
                "ExplorerBlurMica",
            )
        asset = hosts.select_asset("explorer-blur-mica", [{
            "name": "Release_x64.zip",
            "browser_download_url": "https://github.com/Maplespe/ExplorerBlurMica/releases/download/2.1.0/Release_x64.zip",
            "digest": "sha256:" + ("ab" * 32),
            "size": 10,
            "tag": "2.1.0",
        }, {
            "name": "notes.txt",
            "browser_download_url": "https://github.com/Maplespe/ExplorerBlurMica/releases/download/2.1.0/notes.txt",
            "digest": "sha256:" + ("cd" * 32),
        }])
        self.assertEqual(asset["name"], "Release_x64.zip")
        with self.assertRaises(ValueError):
            hosts.select_asset("windhawk", [{
                "name": "windhawk_setup.exe",
                "browser_download_url": "https://github.com/ramensoftware/windhawk/releases/download/v1.7.3/windhawk_setup.exe",
            }])

    def test_archive_rejects_extra_programs_and_path_escape(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            good = root / "good.zip"
            with zipfile.ZipFile(good, "w") as package:
                package.writestr("Release/ExplorerBlurMica.dll", tiny_dll())
                package.writestr("Release/register.cmd", "@echo off\n")
                package.writestr("Release/config.ini", "[config]\neffect=2\n")
            members = hosts._zip_members(good)
            self.assertEqual(set(members), {"ExplorerBlurMica.dll", "config.ini"})
            bad = root / "bad.zip"
            with zipfile.ZipFile(bad, "w") as package:
                package.writestr("Release/ExplorerBlurMica.dll", tiny_dll())
                package.writestr("Release/evil.dll", b"MZ")
            with self.assertRaises(ValueError):
                hosts._zip_members(bad)
            escaped = root / "escaped.zip"
            with zipfile.ZipFile(escaped, "w") as package:
                package.writestr("../ExplorerBlurMica.dll", tiny_dll())
            with self.assertRaises(ValueError):
                hosts._zip_members(escaped)

    def test_install_uses_the_recorded_digest_and_does_not_run_without_yes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive = root / "Release_x64.zip"
            with zipfile.ZipFile(archive, "w") as package:
                package.writestr("Release/ExplorerBlurMica.dll", tiny_dll())
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            source = {
                "product": "explorer-blur-mica",
                "name": "Release_x64.zip",
                "url": "https://github.com/Maplespe/ExplorerBlurMica/releases/download/2.1.0/Release_x64.zip",
                "digest": digest,
                "tag": "2.1.0",
            }
            archive.with_suffix(".zip.source.json").write_text(json.dumps(source), encoding="utf-8")
            calls = []
            dest = root / "installed"
            result = hosts.install_explorer(archive, dest, lambda path: calls.append(path.name) or 0)
            self.assertEqual(calls, ["ExplorerBlurMica.dll"])
            self.assertTrue((dest / "ExplorerBlurMica.dll").is_file())
            self.assertEqual(result["digest"], digest)
            with self.assertRaises(ValueError):
                hosts._require_yes(False)

    def test_detection_finds_a_copy_outside_the_default_folders(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            dll = root / "custom" / "ExplorerBlurMica.dll"
            dll.parent.mkdir()
            dll.write_bytes(tiny_dll())
            (dll.parent / "config.ini").write_text("[config]\neffect=1\n", encoding="utf-8")
            exe = root / "apps" / "windhawk.exe"
            exe.parent.mkdir()
            exe.write_bytes(b"")
            reg = style.MemoryRegistry({
                ("HKLM", style.EBM_SERVER_KEY): {"": str(dll)},
                ("HKLM", style.EBM_FOLDER_KEY): {"DriveMask": 255},
                ("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Windhawk"): {
                    "DisplayName": "Windhawk",
                    "InstallLocation": str(exe.parent),
                },
            })
            found = hosts.detect(reg, roots=[], path_dirs=[])
            self.assertTrue(found["explorerBlurMica"]["registered"])
            self.assertEqual(found["explorerBlurMica"]["files"][0]["effect"], "acrylic")
            self.assertEqual(found["windhawk"]["files"], [str(exe.resolve())])
            document = hosts.proposal(found)
            self.assertFalse(any(item["id"] == "install" for item in document["questions"]))
            self.assertTrue(next(item for item in document["questions"] if item["id"] == "preset")["ask"])

    def test_missing_programs_offer_official_install_choices(self):
        document = hosts.proposal(hosts.detect(style.MemoryRegistry(), roots=[], path_dirs=[]))
        self.assertEqual(option_ids(document, "install")[:4], [
            "install-both",
            "install-explorer-blur-mica",
            "install-windhawk",
            "already-installed",
        ])
        preset = next(item for item in document["questions"] if item["id"] == "preset")
        self.assertFalse(preset["ask"])
        self.assertEqual(preset["options"][0]["id"], "mica-clear")

    def test_preset_writes_config_and_only_existing_windhawk_mods(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            dll = root / "ExplorerBlurMica.dll"
            dll.write_bytes(tiny_dll())
            config = root / "config.ini"
            config.write_text("[config]\neffect=0\n", encoding="utf-8")
            mods = style.WINDHAWK_MODS_KEY
            reg = style.MemoryRegistry({
                ("HKLM", style.EBM_FOLDER_KEY): {},
                ("HKLM", style.EBM_SERVER_KEY): {"": str(dll)},
                ("HKLM", mods + r"\invisible-borders"): {"Disabled": 1},
                ("HKLM", mods + r"\invisible-borders\Settings"): {"SpecialWindows": 1},
            })
            found = hosts.detect(reg, roots=[root], path_dirs=[])
            state = root / "state.json"
            code, document = hosts.apply_preset(found, "quiet-borders", reg, state, None)
            self.assertEqual(code, 0)
            self.assertIn("effect=2", config.read_text(encoding="utf-8"))
            self.assertEqual(document["appliedMods"], ["invisible-borders"])
            self.assertIn("windows-11-file-explorer-styler", hosts.apply_preset(found, "translucent-explorer", reg, state, None)[1]["skippedMods"])
            self.assertEqual(reg.read_value("HKLM", mods + r"\invisible-borders", "Disabled"), 0)
            code, restored = style.perform_restore(reg, [], lambda: style.LogBackend(), state, "hosts")
            self.assertEqual(code, 0)
            self.assertEqual(config.read_text(encoding="utf-8"), "[config]\neffect=0\n")
            self.assertEqual(reg.read_value("HKLM", mods + r"\invisible-borders", "Disabled"), 1)
            self.assertTrue(restored["restored"]["hosts"]["configs"])

    def test_apply_preset_confirms_effect_read_from_disk(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            dll = root / "ExplorerBlurMica.dll"
            dll.write_bytes(tiny_dll())
            config = root / "config.ini"
            config.write_text("[config]\neffect=0\n", encoding="utf-8")
            reg = style.MemoryRegistry({
                ("HKLM", style.EBM_SERVER_KEY): {"": str(dll)},
                ("HKLM", style.EBM_FOLDER_KEY): {},
            })
            found = hosts.detect(reg, roots=[root], path_dirs=[])
            state = root / "state.json"
            code, document = hosts.apply_preset(found, "acrylic-glass", reg, state, None)
            self.assertEqual(code, 0)
            self.assertTrue(document["ok"])
            self.assertTrue(document["applied"])
            self.assertEqual(document["confirmedEffect"], "acrylic")
            self.assertIn("effect=1", config.read_text(encoding="utf-8"))

            original = hosts._write_config

            def write_other_effect(path, _text):
                path.write_text("[config]\neffect=0\n", encoding="utf-8")

            hosts._write_config = write_other_effect
            rejected_state = root / "rejected-state.json"
            try:
                code, rejected = hosts.apply_preset(found, "mica-clear", reg, rejected_state, None)
            finally:
                hosts._write_config = original
            self.assertEqual(code, 2)
            self.assertFalse(rejected["ok"])
            self.assertFalse(rejected["applied"])
            self.assertEqual(rejected["confirmedEffect"], "blur")
            self.assertFalse(rejected_state.exists())
            self.assertIn("effect=1", config.read_text(encoding="utf-8"))

    def test_plan_preset_uses_theme_colors_without_writing(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            dll = root / "ExplorerBlurMica.dll"
            dll.write_bytes(tiny_dll())
            config = root / "config.ini"
            config.write_text("[config]\neffect=0\nclearAddress=false\n", encoding="utf-8")
            theme = root / "theme.json"
            theme.write_text(json.dumps({
                "preferred": "dark",
                "variants": {
                    "dark": {"canvas": "#112233"},
                    "light": {"canvas": "#AABBCC"},
                },
            }), encoding="utf-8")
            found = hosts.detect(style.MemoryRegistry({
                ("HKLM", style.EBM_SERVER_KEY): {"": str(dll)},
                ("HKLM", style.EBM_FOLDER_KEY): {},
                ("HKLM", style.WINDHAWK_MODS_KEY + r"\invisible-borders"): {"Disabled": 1},
            }), roots=[root], path_dirs=[])
            before = config.read_text(encoding="utf-8")
            planned = hosts.plan_preset(found, "quiet-borders", None, str(theme), "preferred")
            self.assertFalse(planned["applied"])
            self.assertEqual(config.read_text(encoding="utf-8"), before)
            self.assertEqual(planned["look"], {
                "effect": "mica",
                "addressBar": "clear",
                "commandBar": "clear",
                "scrollbar": "clear",
                "splitLine": False,
            })
            self.assertEqual(planned["reach"], "all-windows")
            self.assertIn("b=51", planned["ini"])
            self.assertIn("a=120", planned["ini"])
            self.assertIn({"field": "effect", "from": "blur", "to": "mica"}, planned["changes"])
            skipped = hosts.plan_preset(found, "translucent-explorer", None, None, "dark")
            self.assertEqual(skipped["reach"], "explorer")
            self.assertEqual(skipped["windhawk"][0]["status"], "skip")
            config.write_text("[config]\neffect=3\nclearAddress=true\n", encoding="utf-8")
            incomplete = hosts.gallery_html(found, str(theme), "dark", None)
            self.assertNotIn("Matches the installed configuration", incomplete)
            self.assertIn('id="installed"', incomplete)
            config.write_text(
                "[config]\neffect=1\nclearAddress=true\nclearBarBg=true\nclearWinUIBg=true\nshowLine=false\n",
                encoding="utf-8",
            )
            themed = root / "glass.json"
            themed.write_text(json.dumps({"style": {"material": "acrylic glass"}}), encoding="utf-8")
            self.assertEqual(hosts.recommend_preset(str(themed)), "acrylic-glass")
            stained = root / "stained.json"
            stained.write_text(json.dumps({"style": {"material": "stained glass"}}), encoding="utf-8")
            self.assertEqual(hosts.recommend_preset(str(stained)), "mica-clear")
            self.assertIn("Changes: acrylic to mica", hosts.gallery_html(found, None, "dark", None))
            questions = hosts.proposal(found, str(themed))["questions"]
            preset_question = next(item for item in questions if item["id"] == "preset")
            self.assertEqual(preset_question["options"][0]["id"], "acrylic-glass")
            page = hosts.gallery_html(found, str(theme), "dark", None)
            self.assertIn('id="mica-clear"', page)
            self.assertIn('id="acrylic-glass"', page)
            self.assertIn("Matches the installed configuration", page)
            self.assertIn('class="command clear"', page)
            self.assertIn('class="command solid"', page)
            self.assertIn("rgba(17,34,51,", page)

            original = hosts._write_config

            def denied(_path, _text):
                raise PermissionError("denied")

            hosts._write_config = denied
            try:
                code, blocked = hosts.apply_preset(found, "mica-clear", style.MemoryRegistry(), root / "state.json", None)
            finally:
                hosts._write_config = original
            self.assertEqual(code, 2)
            self.assertFalse(blocked["applied"])
            self.assertIn("elevated", blocked["reason"])
            self.assertIn("effect=1", config.read_text(encoding="utf-8"))
            self.assertFalse((root / "state.json").exists())

    def test_presets_command_prints_json(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = style.main(["presets"])
        self.assertEqual(code, 0)
        self.assertIn("mica-clear", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
