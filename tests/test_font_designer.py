import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[1]/"skills"/"font-designer"/"scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    import fonts as api
    import font_catalog as catalog
    import font_install as install
    import font_settings as settings
finally:
    sys.path.pop(0)


class FontTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root/"settings.json"
        self.backup = self.root/"backup"

    def test_terminal_roundtrip(self):
        raw = (b'\xef\xbb\xbf{\r\n// pinned\r\n"profiles":{"defaults":{"font":{"face":"Old"}},'
               b'"list":[{"name":"Other"},{"name":"PS","guid":"77","font":'
               b'{"size":12,"face":/* keep */"Orig",},},]}, "url":"https://example.org",}')
        self.path.write_bytes(raw)
        for write in (False, True):
            settings.change(self.path, self.backup, write, "terminal", "Mono", "77")
            self.assertEqual(self.backup.exists(), write)
            self.assertEqual(self.path.read_bytes(), raw.replace(b'"Orig"', b'"Mono"') if write else raw)
        settings.change(self.path, self.backup, True)
        self.assertEqual(self.path.read_bytes(), raw)

    def test_duplicate_and_ambiguous(self):
        for raw in (b'{"x":0,"x":1}', b'{"x":true false}', b'{"x":/*broken}'):
            with self.assertRaises(ValueError):
                settings.Document(raw.decode())
        with self.assertRaises(ValueError):
            settings.candidate(b'{"profiles":{"list":[{"name":"X"},{"name":"X"}]}}',"terminal","Mono","X")

    def test_insertion_and_comments(self):
        raw = b'{"profiles":{"list":[{"name":"A", // file\n"hidden":true}]}}'
        after = settings.candidate(raw, "terminal", "My Font", "A")
        self.assertIn(b"// file", after)
        self.assertEqual(settings.Document(after.decode()).data["profiles"]["list"][0]["font"]["face"],"My Font")

    def test_vscode_reverse_order_and_drift(self):
        raw = b'{ /* empty */ }'
        self.path.write_bytes(raw)
        second = self.root/"second"
        settings.change(self.path, self.backup, True, "vscode-editor", "My Mono")
        settings.change(self.path, second, True, "vscode-terminal", "Other")
        both = self.path.read_bytes()
        doc = settings.Document(both.decode()).data
        self.assertEqual(doc["editor.fontFamily"], '"My Mono", monospace')
        self.assertIn("Other", doc["terminal.integrated.fontFamily"])
        with self.assertRaises(ValueError):
            settings.change(self.path, self.backup, True)
        self.path.write_bytes(both+b"// new")
        with self.assertRaises(ValueError):
            settings.change(self.path, second, True)
        self.assertEqual(self.path.read_bytes(), both+b"// new")
        self.path.write_bytes(both)
        settings.change(self.path, second, True)
        settings.change(self.path, self.backup, True)
        self.assertEqual(self.path.read_bytes(), raw)

    def test_damaged_backup(self):
        self.path.write_bytes(b"{}")
        settings.change(self.path,self.backup,True,"vscode-editor","Mono")
        (self.backup/"original.bin").write_bytes(b"forged")
        with self.assertRaises(ValueError):
            settings.change(self.path,self.backup,True)

    @patch.object(install, "broadcast")
    def test_registration(self, notify):
        registry = {}
        path = self.root/"font.ttf"
        def update(remove, write):
            install.update(registry, path, "Test", b"font", remove, write)
        update(False, False)
        self.assertFalse(path.exists())
        update(False, True)
        self.assertEqual(registry["Test"], str(path))
        with self.assertRaises(ValueError):
            update(False, True)
        path.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            update(True, True)
        path.write_bytes(b"font")
        registry["Test"] = "elsewhere"
        with self.assertRaises(ValueError):
            update(True, True)
        registry["Test"] = str(path)
        update(True, True)
        self.assertFalse(path.exists())
        self.assertFalse(registry)
        self.assertEqual(notify.call_count, 2)

    @patch.object(install, "broadcast")
    def test_registration_failure(self, notify):
        class Readonly(dict):
            def __setitem__(self, k, v):
                raise PermissionError()
        file = self.root/"test.ttf"
        with self.assertRaises(PermissionError):
            install.update(Readonly(), file, "Test", b"font", False, True)
        self.assertFalse(file.exists())
        notify.assert_not_called()

    @patch.object(catalog, "fetch")
    def test_public_sources_and_license_gate(self, fetch):
        fetch.return_value = b'{"familyMetadataList":[{"family":"Cloud","category":"Display"}]}'
        self.assertEqual(list(catalog.google())[0]["family"], "Cloud")
        fetch.return_value = b'{"tag_name":"v1","assets":[{"name":"Mine.zip"},{"name":"Mine.tar"}]}'
        self.assertEqual(list(catalog.nerd())[0]["family"], "Mine")
        fetch.return_value = b'license: "unknown"\nfilename: "free.ttf"'
        with self.assertRaises(ValueError):
            catalog.specimen("Cloud", self.root)
        self.assertFalse((self.root/"Fonts").exists())

    @patch.object(catalog, "local")
    def test_build_offline(self, local):
        local.return_value = ([dict(family="Test", source="installed", category="monospace",
                                    face="Test", french=True, prompt=False, weight=400)], 0)
        image = self.root/"logo.png"
        Image.new("RGB",(300,300),"red").save(image)
        folder = self.root/"gallery"
        args = ["fonts.py","build","--name","</script><script>","--icons",str(self.root),
                "--set","Test","Test","Test","Test","--output",str(folder)]
        with patch.object(sys, "argv", args), patch.object(catalog, "fetch") as web:
            api.main()
            web.assert_not_called()
        self.assertEqual(api.check(folder)["icons"][0]["name"], "logo")
        self.assertNotIn("</script><script>", (folder/"index.html").read_text(encoding="utf-8"))
        (folder/"icon-0.png").write_bytes(b"modified")
        with self.assertRaises(ValueError):
            api.check(folder)


if __name__ == "__main__":
    unittest.main()
