"""Unit and Windows shortcut integration tests for skills/icon-applier."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/icon-applier/scripts"))
import apply_app_icons as mod


def write_fake_ico(path: Path, marker: bytes = b"ICO") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Minimal valid-looking header bytes for catalog and base64 preview tests.
    path.write_bytes(b"\x00\x00\x01\x00\x01\x00" + marker)


class FakeRunner:
    """In-memory shortcut backend for deterministic unit tests."""

    def __init__(self, items: list[dict], *, is_admin: bool = False):
        self.is_admin = is_admin
        self.items = [dict(item) for item in items]
        self.icons: dict[str, str] = {
            item["path"].casefold(): str(item.get("icon") or "") for item in self.items
        }
        self.exists: set[str] = {item["path"].casefold() for item in self.items}
        self.refresh_calls = 0

    def scan(self) -> dict:
        out = []
        for item in self.items:
            key = item["path"].casefold()
            if key not in self.exists:
                continue
            row = dict(item)
            row["icon"] = self.icons.get(key, "")
            row["requiresAdmin"] = bool(row.get("shared")) and not self.is_admin
            out.append(row)
        return {"isAdmin": self.is_admin, "roots": {}, "items": out}

    def inspect(self, items: list[dict]) -> dict:
        results = []
        for req in items:
            key = req["path"].casefold()
            exists = key in self.exists
            results.append({
                "path": req["path"],
                "exists": exists,
                "current": self.icons.get(key) if exists else None,
                "error": None,
            })
        return {"results": results}

    def apply(self, items: list[dict], *, what_if: bool = False) -> dict:
        results = []
        for req in items:
            key = req["path"].casefold()
            desired = f"{req['iconPath']},0"
            current = self.icons.get(key, "")
            if current == desired:
                results.append({
                    "path": req["path"],
                    "iconPath": req["iconPath"],
                    "data": desired,
                    "previous": current,
                    "status": "unchanged",
                })
                continue
            if what_if:
                results.append({
                    "path": req["path"],
                    "iconPath": req["iconPath"],
                    "data": desired,
                    "previous": current,
                    "status": "planned",
                })
                continue
            self.icons[key] = desired
            results.append({
                "path": req["path"],
                "iconPath": req["iconPath"],
                "data": desired,
                "previous": current,
                "status": "applied",
            })
        return {"results": results}

    def restore(self, items: list[dict], *, what_if: bool = False) -> dict:
        results = []
        for req in items:
            key = req["path"].casefold()
            if key not in self.exists:
                results.append({"path": req["path"], "status": "gone"})
                continue
            current = self.icons.get(key, "")
            if req.get("expected") and current != req["expected"]:
                results.append({"path": req["path"], "status": "left", "detail": "changed since apply"})
                continue
            fmt = req.get("format") or ("url" if req["path"].endswith(".url") else "lnk")
            target_val = ("" if fmt == "url" else ",0") if (req.get("adopted") or not req.get("previous")) else req["previous"]
            if what_if:
                results.append({"path": req["path"], "from": current, "to": target_val, "status": "planned"})
                continue
            self.icons[key] = target_val
            results.append({"path": req["path"], "from": current, "to": target_val, "status": "restored"})
        return {"results": results}

    def refresh(self, *, what_if: bool = False, restart_explorer: bool = False) -> dict:
        if not what_if:
            self.refresh_calls += 1
        return {"steps": [{"step": "SHChangeNotify", "status": "planned" if what_if else "done"}]}


class IconApplierUnitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "Icons"
        (self.root / "_source").mkdir(parents=True)
        series = {
            "style": "flat",
            "styles": ["flat", "glass"],
            "icons": {
                "Chrome": {"shape": "tile"},
                "VSCode": {"shape": "tile"},
                "Steam": {"shape": "tile"},
                "Music": {"shape": "folder"},
            },
        }
        (self.root / "_source/series.json").write_text(json.dumps(series), encoding="utf-8")
        for style in ("flat", "glass"):
            for name in ("Chrome", "VSCode", "Steam", "Music"):
                write_fake_ico(self.root / style / f"{name}.ico", f"{style}-{name}".encode("ascii"))

        self.shortcuts = [
            {
                "name": "Google Chrome",
                "path": r"C:\Fake\Desktop\Google Chrome.lnk",
                "place": "Desktop",
                "scope": "desktop",
                "format": "lnk",
                "target": r"C:\Apps\chrome.exe",
                "arguments": "",
                "exe": "chrome",
                "icon": r"C:\Apps\chrome.exe,0",
                "shared": False,
                "packaged": False,
                "readable": True,
            },
            {
                "name": "Visual Studio Code",
                "path": r"C:\Fake\StartMenu\Visual Studio Code.lnk",
                "place": "StartMenu",
                "scope": "start-menu",
                "format": "lnk",
                "target": r"C:\Apps\Code.exe",
                "arguments": "",
                "exe": "Code",
                "icon": ",0",
                "shared": False,
                "packaged": False,
                "readable": True,
            },
            {
                "name": "Steam",
                "path": r"C:\Fake\PublicDesktop\Steam.lnk",
                "place": "PublicDesktop",
                "scope": "desktop",
                "format": "lnk",
                "target": r"C:\Apps\steam.exe",
                "arguments": "",
                "exe": "steam",
                "icon": ",0",
                "shared": True,
                "packaged": False,
                "readable": True,
            },
            {
                "name": "Music",
                "path": r"C:\Fake\Desktop\Music.lnk",
                "place": "Desktop",
                "scope": "desktop",
                "format": "lnk",
                "target": r"C:\Apps\musicplayer.exe",
                "arguments": "",
                "exe": "musicplayer",
                "icon": ",0",
                "shared": False,
                "packaged": False,
                "readable": True,
            },
        ]
        self.runner = FakeRunner(self.shortcuts, is_admin=False)

    def test_propose_returns_combinable_questions_and_preview(self):
        preview = self.root.parent / "preview.html"
        code, doc = mod.dispatch(
            ["propose", "--root", str(self.root), "--preview", str(preview)],
            runner=self.runner,
        )
        self.assertEqual(code, 0)
        self.assertEqual(doc["style"], "flat")
        # Folder-shaped Music icon must not auto-match an app shortcut.
        matched_names = {item["name"]: item["matchedIcon"] for item in doc["matched"]}
        self.assertEqual(matched_names, {
            "Google Chrome": "Chrome",
            "Visual Studio Code": "VSCode",
            "Steam": "Steam",
        })
        questions = {q["id"]: q for q in doc["questions"]}
        self.assertIn("style", questions)
        self.assertFalse(questions["style"]["multiSelect"])
        self.assertIn("targets", questions)
        self.assertTrue(questions["targets"]["multiSelect"])
        option_ids = [opt["id"] for opt in questions["targets"]["options"]]
        self.assertEqual(option_ids, ["desktop", "start-menu"])
        self.assertTrue(preview.is_file())
        self.assertIn("Google Chrome", preview.read_text(encoding="utf-8"))

    def test_plan_filters_scopes_and_reports_elevated_command(self):
        code, doc = mod.dispatch(
            ["plan", "--root", str(self.root), "--style", "flat", "--targets", "desktop"],
            runner=self.runner,
        )
        self.assertEqual(code, 0)
        self.assertEqual([item["name"] for item in doc["planned"]], ["Google Chrome"])
        self.assertEqual([item["name"] for item in doc["skippedAdmin"]], ["Steam"])
        self.assertIn("Start-Process", doc["elevatedCommand"])
        self.assertFalse((self.root / "_source/assignments.json").exists())

    def test_apply_requires_yes_and_preserves_original_across_style_switch(self):
        with self.assertRaises(ValueError):
            mod.dispatch(
                ["apply", "--root", str(self.root), "--style", "flat", "--targets", "desktop,start-menu"],
                runner=self.runner,
            )

        # Seed an unrelated assignment from icon-creator to verify it is preserved.
        existing = {
            "version": 1,
            "createdKeys": [],
            "assignments": [{"kind": "filetype", "target": ".pdf", "icon": "FilePdf", "changes": []}],
        }
        mod.write_json_atomic(self.root / "_source/assignments.json", existing)

        code, doc = mod.dispatch(
            ["apply", "--root", str(self.root), "--style", "flat", "--targets", "desktop,start-menu", "--yes"],
            runner=self.runner,
        )
        self.assertEqual(code, 0)
        self.assertEqual(doc["applied"], 2)
        self.assertEqual(doc["skippedAdminCount"], 1)
        self.assertEqual(self.runner.refresh_calls, 1)

        # Switch to glass style and confirm the original previous icon is preserved.
        code2, doc2 = mod.dispatch(
            ["apply", "--root", str(self.root), "--style", "glass", "--targets", "desktop", "--yes"],
            runner=self.runner,
        )
        self.assertEqual(code2, 0)
        self.assertEqual(doc2["applied"], 1)

        state = mod.load_assignments(self.root)
        self.assertTrue(any(a["kind"] == "filetype" and a["target"] == ".pdf" for a in state["assignments"]))
        chrome_entry = next(a for a in state["assignments"] if a["target"].endswith("Google Chrome.lnk"))
        self.assertEqual(chrome_entry["changes"][0]["previous"], r"C:\Apps\chrome.exe,0")
        self.assertIn("glass", chrome_entry["iconPath"])

        # Status reports applied.
        _, st_doc = mod.dispatch(["status", "--root", str(self.root)], runner=self.runner)
        self.assertEqual(st_doc["count"], 2)
        self.assertTrue(all(item["status"] == "applied" for item in st_doc["items"]))

        # Dry-run restore without --yes changes nothing.
        _, dry_restore = mod.dispatch(["restore", "--root", str(self.root), "--targets", "desktop"], runner=self.runner)
        self.assertTrue(dry_restore["dryRun"])
        self.assertEqual(dry_restore["planned"], 1)

        # Restore only desktop; Start Menu stays applied.
        _, res_desktop = mod.dispatch(
            ["restore", "--root", str(self.root), "--targets", "desktop", "--yes"],
            runner=self.runner,
        )
        self.assertEqual(res_desktop["restored"], 1)
        self.assertEqual(self.runner.icons[r"c:\fake\desktop\google chrome.lnk"], r"C:\Apps\chrome.exe,0")
        self.assertIn("VSCode.ico", self.runner.icons[r"c:\fake\startmenu\visual studio code.lnk"])

    def test_plain_folder_without_series_json_and_override(self):
        plain = self.root.parent / "PlainIcons"
        write_fake_ico(plain / "Chrome.ico")
        write_fake_ico(plain / "Music.ico")
        code, doc = mod.dispatch(
            ["plan", "--root", str(plain), "--targets", "desktop", "--match", "Google Chrome=skip", "--match", "Music=Music"],
            runner=self.runner,
        )
        self.assertEqual(code, 0)
        self.assertEqual([item["name"] for item in doc["planned"]], ["Music"])


class WindowsShortcutIntegrationTests(unittest.TestCase):
    @unittest.skipUnless(
        sys.platform == "win32" and (shutil.which("pwsh") or shutil.which("powershell")),
        "Windows with PowerShell required",
    )
    def test_real_lnk_and_url_apply_status_restore(self):
        shell = shutil.which("pwsh") or shutil.which("powershell")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            icons = base / "Icons"
            desktop = base / "Desktop"
            start_menu = base / "StartMenu"
            desktop.mkdir()
            start_menu.mkdir()

            (icons / "_source").mkdir(parents=True)
            (icons / "_source/series.json").write_text(
                json.dumps({
                    "style": "flat",
                    "styles": ["flat", "glass"],
                    "icons": {
                        "Notepad": {"shape": "tile"},
                        "Steam": {"shape": "tile"},
                    },
                }),
                encoding="utf-8",
            )
            for style in ("flat", "glass"):
                write_fake_ico(icons / style / "Notepad.ico", f"{style}-notepad".encode("ascii"))
                write_fake_ico(icons / style / "Steam.ico", f"{style}-steam".encode("ascii"))

            lnk_path = desktop / "Notepad.lnk"
            create_ps = base / "mk.ps1"
            create_ps.write_text(
                """
param($path)
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($path)
$s.TargetPath = "$env:WINDIR\\notepad.exe"
$s.IconLocation = "$env:WINDIR\\system32\\shell32.dll,3"
$s.Save()
""",
                encoding="utf-8",
            )
            subprocess.run(
                [shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(create_ps), str(lnk_path)],
                check=True,
                capture_output=True,
            )

            url_path = start_menu / "Steam.url"
            url_path.write_text(
                "[InternetShortcut]\r\nURL=steam://rungameid/10\r\nIconFile=C:\\Old\\steam.ico\r\nIconIndex=1\r\n",
                encoding="utf-8",
            )

            roots_file = base / "roots.json"
            roots_file.write_text(
                json.dumps({"Desktop": str(desktop), "StartMenu": str(start_menu)}),
                encoding="utf-8",
            )

            code, prop = mod.dispatch(
                ["propose", "--root", str(icons), "--roots-file", str(roots_file)],
            )
            self.assertEqual(code, 0)
            self.assertEqual(prop["summary"]["desktop"]["matched"], 1)
            self.assertEqual(prop["summary"]["start-menu"]["matched"], 1)

            code, applied = mod.dispatch(
                [
                    "apply",
                    "--root", str(icons),
                    "--roots-file", str(roots_file),
                    "--style", "flat",
                    "--targets", "desktop,start-menu",
                    "--yes",
                    "--no-refresh",
                ],
            )
            self.assertEqual(code, 0)
            self.assertEqual(applied["applied"], 2)
            self.assertIn("flat", url_path.read_text(encoding="utf-8"))

            code, st = mod.dispatch(["status", "--root", str(icons), "--roots-file", str(roots_file)])
            self.assertEqual(code, 0)
            self.assertEqual([item["status"] for item in st["items"]], ["applied", "applied"])

            # Restore desktop only first.
            code, res_desk = mod.dispatch(
                [
                    "restore",
                    "--root", str(icons),
                    "--roots-file", str(roots_file),
                    "--targets", "desktop",
                    "--yes",
                    "--no-refresh",
                ],
            )
            self.assertEqual(code, 0)
            self.assertEqual(res_desk["restored"], 1)
            self.assertIn("flat", url_path.read_text(encoding="utf-8"))

            # Restore start-menu.
            code, res_start = mod.dispatch(
                [
                    "restore",
                    "--root", str(icons),
                    "--roots-file", str(roots_file),
                    "--targets", "start-menu",
                    "--yes",
                    "--no-refresh",
                ],
            )
            self.assertEqual(code, 0)
            self.assertEqual(res_start["restored"], 1)
            restored_url = url_path.read_text(encoding="utf-8")
            self.assertIn("IconFile=C:\\Old\\steam.ico", restored_url)
            self.assertIn("IconIndex=1", restored_url)
            self.assertEqual(mod.load_assignments(icons)["assignments"], [])


if __name__ == "__main__":
    unittest.main()
