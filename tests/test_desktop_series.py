"""Exercise the desktop workflow without using the Windows desktop."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/icon-creator/scripts"))
import desktop_series as ds
from desktop_window import render


def shortcut(path, **kw):
    return dict(target=str(path), kind="program", blocked=False, **kw)


class DesktopTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "_source").mkdir()
        ds.save(self.root / "_source/series.json", {"style": "blue", "icons": {"Music": {}}})
        for style in ["blue", "red", "_archive"]:
            (self.root / style).mkdir()
            Image.new("RGB", (64, 64), "red" if style == "red" else "blue").save(
                self.root / style / "Music.ico")
        self.row = shortcut(self.root / "Music.lnk")

    def test_exact_or_conflicting(self):
        self.assertEqual(ds.suggest(self.row, ["Music"]), "Music")
        self.assertIsNone(ds.suggest(self.row, ["MusicBox"]))
        self.assertIsNone(ds.suggest(dict(self.row, exe="Games"), ["Games", "Music"]))
        self.assertIsNone(ds.suggest(dict(self.row, blocked=True), ["Music"]))
        self.assertEqual(ds.suggest(dict(kind="folder", target="Musique", blocked=False), ["Music"]), "Music")
        self.assertEqual(ds.suggest(self.row, ["Games"], {"icon": "Games"}), "Games")

    def test_new_stable_only(self):
        self.assertEqual(ds.additions({"old"}, {"old": 1, "new": 2, "busy": 1},
                                     {"old": 2, "new": 2, "busy": 3}), {"new"})

    def test_preview(self):
        self.assertEqual(ds.styles(self.root), ["blue", "red"])
        image = render(Image.new("RGB", (320, 180)), [self.row], {Path(self.row["target"]): "Music"},
                       ds.catalog(self.root, "blue"), 48)
        self.assertEqual(image.getpixel((40, 40)), (0, 0, 255))
        self.assertFalse((self.root / "_source/assignments.json").exists())

    def test_stop_before_write(self):
        with patch.object(ds, "ps", return_value=[self.row]), patch.object(
                ds, "batch", return_value=[{"status": "planned"}]) as batch:
            ds.sync_once(self.root, "blue", self.root, {"music.lnk"}, lambda: False)
            self.assertEqual(batch.call_count, 1)

    def test_watch_session(self):
        config = self.root / "_source/desktop_sync.json"
        ds.save(config, dict(token="session", style="blue", seen=["old.lnk"]))
        snapshots = [{"old.lnk": 1}, {"old.lnk": 1, "music.lnk": 2},
                     {"old.lnk": 1, "music.lnk": 2}, {"old.lnk": 1, "music.lnk": 3}]
        def wait(seconds):
            if not snapshots:
                ds.save(config, {})
        with patch.object(ds, "known_folder", return_value=self.root), patch.object(
                ds, "links", side_effect=lambda _: snapshots.pop(0)), patch.object(
                ds.time, "sleep", wait), patch.object(ds, "sync_once", return_value=[]) as sync:
            ds.watch(self.root, "session")
        self.assertEqual(sync.call_count, 1)
        self.assertEqual(sync.call_args.args[3], {"music.lnk"})

    @unittest.skipUnless(sys.platform == "win32" and shutil.which("pwsh"), "Windows + PowerShell 7")
    def test_folder_scope(self):
        folder = self.root / "Personal"
        folder.mkdir()
        item = ds.request(dict(kind="folder", target=str(folder)), self.root / "blue/Music.ico")
        other = dict(item, desktopSeries=False)
        result, = ds.batch(self.root, [other], dry=False)
        self.assertEqual(result["status"], "applied", result)
        refused, = ds.batch(self.root, [item], remove=True, dry=False)
        self.assertEqual(refused["status"], "failed")
        self.assertTrue((folder / "desktop.ini").exists())
        ds.batch(self.root, [other], remove=True, dry=False)
        ds.batch(self.root, [item], dry=False)
        self.assertTrue(ds.assignments(self.root)[folder]["desktopSeries"])
        ds.batch(self.root, [item], remove=True, dry=False)
        self.assertFalse((folder / "desktop.ini").exists())

    @unittest.skipUnless(sys.platform == "win32" and shutil.which("pwsh"), "Windows + PowerShell 7")
    def test_shortcut_sync_change_restore(self):
        target = Path(self.row["target"])
        script = self.root / "shortcut.ps1"
        script.write_text("""
param($path, [switch]$Create)
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($path)
if ($Create) {
    $s.TargetPath = "$env:WINDIR\\notepad.exe"
    $s.IconLocation = "$env:WINDIR\\system32\\shell32.dll,3"
    $s.Save()
}
ConvertTo-Json -InputObject $s.IconLocation
""", encoding="utf-8")
        original = ds.ps(script, target, "-Create")
        item = ds.request(self.row, self.root / "red/Music.ico")
        self.assertEqual(ds.batch(self.root, [item])[0]["status"], "planned")
        self.assertEqual(ds.ps(script, target), original)
        real = ds.ps
        def fake_scan(name, *args):
            if name == "desktop_scan.ps1":
                return [self.row, shortcut(self.root.parent / "Music.lnk")]
            return real(name, *args)
        with patch.object(ds, "ps", fake_scan):
            result, = ds.sync_once(self.root, "blue", self.root, {"music.lnk"})
        self.assertEqual(result["status"], "applied", result)
        self.assertTrue(ds.assignments(self.root)[target]["desktopSeries"])
        self.assertIn(str(self.root / "blue/Music.ico"), ds.ps(script, target))
        ds.batch(self.root, [item], dry=False)
        self.assertIn(str(self.root / "red/Music.ico"), ds.ps(script, target))
        ds.batch(self.root, [ds.request(self.row)], remove=True, dry=False)
        self.assertEqual(ds.ps(script, target), original)
        self.assertEqual(ds.assignments(self.root), {})


if __name__ == "__main__":
    unittest.main()
