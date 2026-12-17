import copy
import json
import os
import shutil
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "terminal-creator" / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    import terminal as api
finally:
    sys.path.pop(0)



class TerminalTests(unittest.TestCase):
    def setUp(self):
        self.pair, self.preferred = api.profile(None, "Studio", "#D5D5D5")
        self.s = self.pair["dark"]
        self.input = {"profiles": {"defaults": {"font": {"size": 11}}, "list": [
            {"guid": "a", "name": "PowerShell", "commandline": "pwsh", "hidden": False},
            {"guid": "b", "name": "Shell", "colorScheme": "Original"}]},
            "schemes": [{"name": "Original", "red": "#FC2912"}], "actions": [{"command": "copy"}]}

    def test_preview_and_colors(self):
        page = api.preview(self.pair,self.preferred)
        for label in ("Selected text", "Cursor", "Normal", "Bright"):
            self.assertIn(label, page)
        for item in self.pair.values():
            self.assertGreaterEqual(api.ratio(item["foreground"], item["selectionBackground"]), 4.5)
            self.assertGreaterEqual(api.ratio(item["cursorColor"], item["background"]), 4.5)
            for k in api.NAMES:
                self.assertNotEqual(item[k], item[api.key(k, True)])
                self.assertGreaterEqual(api.ratio(item[k], item["background"]), 3)

    def test_only_selected_profile_changes(self):
        original = copy.deepcopy(self.input)
        changed = api.merge(self.input, self.s, "a")
        self.assertEqual(self.input, original)
        self.assertEqual(api.merge(changed,self.s,"PowerShell"), changed)
        self.assertEqual(changed["schemes"].pop(), self.s)
        self.assertEqual(changed["profiles"]["list"][0].pop("colorScheme"), self.s["name"])
        self.assertEqual(changed, original)

    def test_no_collisions(self):
        with self.assertRaises(ValueError):
            api.merge(self.input, self.s, "missing")
        with self.assertRaises(ValueError):
            api.merge(self.input, dict(self.s,name="original"), "a")
        self.input["profiles"]["list"][1]["name"] = "PowerShell"
        with self.assertRaises(ValueError):
            api.merge(self.input, self.s, "PowerShell")
        with self.assertRaises(ValueError):
            json.loads('{"x":1,"x":2}',object_pairs_hook=api.strict_object)

    def test_untrusted_names(self):
        schemes, preferred = api.profile(None, "<b>command</b>", None)
        self.assertIn("&lt;b&gt;", api.preview(schemes, preferred))
        self.assertNotIn("command", api.prompt(schemes["dark"]))
        with self.assertRaises(ValueError):
            api.profile(None,"test","#FFFFFF;Write-Host")

    def test_paired_override_or_defaults(self):
        for owner in (self.input["profiles"]["defaults"], self.input["profiles"]["list"][0]):
            pair = {"dark": "Old", "light": "Day"}
            owner["colorScheme"] = pair.copy()
            updated = api.merge(self.input, self.s, "a", "dark")["profiles"]
            self.assertEqual(updated["list"][0]["colorScheme"], dict(pair, dark="Studio Dark"))
            self.assertEqual(updated["defaults"], self.input["profiles"]["defaults"])
            self.assertEqual(owner["colorScheme"], pair)

    def test_midtones(self):
        for mode in api.MODES:
            for canvas in ("#707070", "#808080", "#878787"):
                item = api.scheme("Gray", mode, dict(canvas=canvas, text=canvas, accent=canvas))
                self.assertGreaterEqual(api.ratio(item["foreground"], item["background"]), 7)
                self.assertGreaterEqual(api.ratio(item["foreground"], item["selectionBackground"]), 4.5)

    def build(self, root, *args):
        folder = root/"study"
        subprocess.run([sys.executable, "-B", SCRIPTS/"terminal.py", "build", "--output",
                        folder, *args], check=True, capture_output=True)
        return folder

    def test_posh_variants_and_tampering(self):
        for layout in ("frame", "compact"):
            for glyphs in ("portable", "nerd"):
                with tempfile.TemporaryDirectory() as d:
                    prompts = "both" if glyphs == "nerd" else "oh-my-posh"
                    folder = self.build(Path(d), "--prompt", prompts, "--layout", layout,
                                        "--glyphs", glyphs, "--name", "<script>unsafe</script>")
                    api.check(folder)
                    for mode in api.MODES:
                        self.assertEqual((folder/f"prompt-{mode}.ps1").exists(), prompts == "both")
                        file = folder/f"{mode}.omp.json"
                        data = json.loads(file.read_text())
                        self.assertNotIn("unsafe", str(data))
                        self.assertEqual(len(data["blocks"]), 3 if layout == "frame" else 1)
                        path = next(x for x in data["blocks"][0]["segments"] if x["type"] == "path")
                        self.assertEqual("\uf07c" in path["template"], glyphs == "nerd")
                    self.assertNotIn("<script>unsafe", (folder/"index.html").read_text(encoding="utf-8"))
                    data["blocks"][0]["segments"][0]["type"] = "command"
                    file.write_text(json.dumps(data))
                    with self.assertRaises(ValueError):
                        api.check(folder)

    @unittest.skipUnless(os.environ.get("TEST_OH_MY_POSH") == "1", "requires local Oh My Posh")
    def test_disposable_profiles(self):
        shell = os.environ.get("TEST_POSH_SHELL", "pwsh")
        self.assertTrue(shutil.which(shell))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            bundle = self.build(root, "--prompt", "oh-my-posh", "--glyphs", "nerd")
            profile = root/"Microsoft.PowerShell_profile.ps1"
            def manage(action, mode=None, write=True, success=True):
                cmd = [shell, "-NoProfile", "-NonInteractive", "-File", SCRIPTS/"manage_prompt.ps1",
                       "-Action", action, "-ProfilePath", profile]
                if mode:
                    cmd += ["-Mode", mode, "-Bundle", bundle]
                result = subprocess.run(cmd + (["-Write"] if write else []), capture_output=True)
                self.assertEqual(result.returncode == 0, success, result.stderr)

            manage("Apply", "dark", write=False)
            self.assertFalse(profile.exists())
            self.assertFalse((root/"terminal-creator").exists())
            manage("Apply", "dark")
            self.assertIn(b"oh-my-posh init pwsh", profile.read_bytes())
            manage("Restore")
            self.assertFalse(profile.exists())
            init = 'oh-my-posh init pwsh --config "old" | Invoke-Expression\r\n'
            profile.write_text(init*2)
            manage("Apply", "light", success=False)
            original = ("# "+init+"$x = 'caf\u00e9'\r\n"+init).encode("utf-8-sig")
            profile.write_bytes(original)
            manage("Apply", "dark")
            dark = profile.read_bytes()
            manage("Apply", "light")
            active = profile.read_bytes()
            self.assertNotEqual(active, dark)
            self.assertTrue(active.startswith(original.split(b"\r\n")[0]))
            manage("Apply", "light")
            self.assertEqual(profile.read_bytes(), active)
            profile.write_bytes(active+b"# edited")
            manage("Restore", success=False)
            self.assertEqual(profile.read_bytes(), active+b"# edited")
            profile.write_bytes(active)
            manage("Restore")
            self.assertEqual(profile.read_bytes(), original)
            profile.write_bytes(active)
            for backup in (root/"terminal-creator").glob("*.backup"):
                backup.write_bytes(b"corrupted")
            manage("Restore", success=False)
            self.assertEqual(profile.read_bytes(), active)

    def test_candidate_cli_never_replaces_source(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root/"settings.json"
            source.write_text(json.dumps(self.input),encoding="utf-8")
            cmd = [sys.executable, "-B", str(SCRIPTS/"terminal.py")]
            folder = root/"study"
            subprocess.run(cmd+["build","--output",folder],check=True,capture_output=True)
            candidate = cmd+["candidate",folder,"--settings",source,"--profile","a","--mode","light","--output"]
            self.assertNotEqual(subprocess.run(candidate+[source],capture_output=True).returncode,0)
            subprocess.run(candidate+[root/"new.json"],check=True,capture_output=True)
            self.assertEqual(json.loads(source.read_text()),self.input)
            new = json.loads((root/"new.json").read_text())
            self.assertEqual(new["profiles"]["list"][1],self.input["profiles"]["list"][1])
            self.assertEqual(new["profiles"]["list"][0]["colorScheme"],"Studio Light")
