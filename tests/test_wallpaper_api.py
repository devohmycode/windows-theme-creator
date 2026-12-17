"""Exercise all direct API contracts offline with test credentials and tiny images."""
import argparse
import base64
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

SKILL = Path(__file__).resolve().parents[1] / "skills/icon-wallpaper"
sys.path.insert(0, str(SKILL / "scripts"))
import api  # noqa: E402
import api_models  # noqa: E402
import session  # noqa: E402


class DirectApiTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.shared = self.root / ".config" / "icon-wallpaper" / ".env"
        shared = patch.object(api, "DEFAULT_ENV", self.shared)
        shared.start()
        self.addCleanup(shared.stop)
        self.env = self.root / ".env"
        self.secret = "testing-only"
        self.env.write_text("".join(f"{p[1]}={self.secret}\n" for p in api_models.PROVIDERS.values()))
        env = patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        stream = io.BytesIO()
        Image.new("RGB", (192, 144), "navy").save(stream, "PNG")
        self.image = stream.getvalue()
        self.encoded = base64.b64encode(self.image).decode()
        guard = patch("api.build_opener", side_effect=AssertionError("Unexpected network access"))
        guard.start()
        self.addCleanup(guard.stop)

    def prepare(self, name, approved=True):
        provider, _, _, models = api_models.PROVIDERS[name]
        model = next(iter(models))
        route = dict(provider=provider, api=name, model=model, resolution=models[model][0],
                     price="1.25", unit="credits")
        if name in ("gemini", "higgsfield", "elevenlabs"):
            route["ratio"] = "16:9"
        self.state = session.plan(dict(mode="express", subject="Dusk", prompt="Glass sunset",
                                       size="192x144", routes=[route]))
        folder = self.root / name
        folder.mkdir()
        scope = session.token(self.state)
        if approved:
            self.state["approved"] = scope
        session.write(folder, self.state)
        return argparse.Namespace(action="submit", folder=folder, id="01", scope=scope,
                                  env_file=self.env, wait=0)

    def job(self, args):
        saved = (args.folder / "session.json").read_text()
        self.assertNotIn(self.secret, saved)
        self.assertNotIn("signature=", saved)
        return json.loads(saved)["jobs"][0]

    def test_shared_config_created_once_and_never_printed(self):
        out = io.StringIO()
        with contextlib.redirect_stderr(out), contextlib.redirect_stdout(out):
            self.assertFalse(any(api.credentials().values()))
            self.assertEqual(self.shared.read_text(), api.TEMPLATE.read_text())
            if os.name != "nt":
                self.assertEqual(self.shared.stat().st_mode & 0o777, 0o600)
            self.shared.write_text(f"OPENAI_API_KEY={self.secret}\n")
            with patch.object(api, "TEMPLATE", self.root / "missing"):
                keys = api.credentials()
                api.inventory(keys)
            self.assertEqual(keys["OPENAI_API_KEY"], self.secret)
            self.assertFalse(keys["GEMINI_API_KEY"])
            self.assertEqual(self.shared.read_text(), f"OPENAI_API_KEY={self.secret}\n")
        self.assertIn(str(self.shared), out.getvalue())
        self.assertNotIn(self.secret, out.getvalue())

    def test_explicit_config_does_not_create_or_merge_shared_file(self):
        self.assertEqual(api.credentials(self.env)["OPENAI_API_KEY"], self.secret)
        self.assertFalse(self.shared.exists())
        self.shared.parent.mkdir(parents=True)
        self.shared.write_text("GEMINI_API_KEY=shared\n")
        self.env.write_text("OPENAI_API_KEY=alternate\n")
        self.assertEqual(api.credentials()["GEMINI_API_KEY"], "shared")
        self.assertFalse(api.credentials()["OPENAI_API_KEY"])
        self.assertFalse(api.credentials(self.env)["GEMINI_API_KEY"])
        os.environ["GEMINI_API_KEY"] = ""
        self.assertFalse(api.credentials()["GEMINI_API_KEY"])

    def test_nonempty_template_refused(self):
        with patch.object(api, "TEMPLATE", self.env), self.assertRaises(api.ApiError):
            api.credentials()
        self.assertFalse(self.shared.exists())

    def test_read_only_home_keeps_process_keys(self):
        os.environ["OPENAI_API_KEY"] = "process-only"
        err = io.StringIO()
        with patch.object(Path, "mkdir", side_effect=PermissionError), contextlib.redirect_stderr(err):
            self.assertEqual(api.credentials()["OPENAI_API_KEY"], "process-only")
        self.assertIn("--env-file", err.getvalue())
        self.assertFalse(self.shared.exists())

    def test_inventory_and_precedence(self):
        names = {p[1] for p in api_models.PROVIDERS.values()}
        self.assertEqual(api.credentials(SKILL / ".env.example"), dict.fromkeys(names, ""))
        os.environ["OPENAI_API_KEY"] = "priority"
        keys = api.credentials(self.env)
        self.assertEqual(keys["OPENAI_API_KEY"], "priority")
        self.assertEqual(keys["GEMINI_API_KEY"], self.secret)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            api.inventory(keys)
        self.assertNotIn(self.secret, out.getvalue())
        self.assertNotIn("priority", out.getvalue())

    def test_preview_offline_and_approval_required(self):
        args = self.prepare("runway", approved=False)
        args.action = "preview"
        args.env_file = self.root / "missing"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            api.execute(args)
        self.assertEqual(json.loads(out.getvalue())["body"]["ratio"], "1360:768")
        args.action = "submit"
        with self.assertRaises(api.ApiError):
            api.execute(args)
        self.assertEqual(self.job(args)["status"], "pending")

    def test_missing_key_and_invalid_model(self):
        args = self.prepare("runway")
        self.env.write_text("")
        with self.assertRaises(api.ApiError):
            api.execute(args)
        self.assertEqual(self.job(args)["status"], "pending")
        route = self.state["brief"]["routes"][0]
        for changes in ({"provider": "Runway"}, {"model": "bad"}, {"resolution": "4K"},
                        {"ratio": "1:1"}, {"references": ["private"]}, {"api": "unknown"}):
            with self.assertRaises(ValueError):
                api_models.request(dict(route, **changes), "test")

    def test_inline_providers(self):
        results = {
            "openai": {"data": [{"b64_json": self.encoded}]},
            "gemini": {"steps": [{"type": "model_output", "content": [
                {"type": "image", "data": self.encoded}]}]},
        }
        for name, result in results.items():
            args = self.prepare(name)
            with patch("api.transfer", return_value=json.dumps(result)) as transfer:
                api.execute(args)
                url, headers, body = transfer.call_args.args
                if name == "gemini":
                    self.assertTrue(url.endswith("/v1beta/interactions"))
                    self.assertEqual(headers["x-goog-api-key"], self.secret)
                    self.assertEqual(body["response_format"]["aspect_ratio"], "16:9")
                else:
                    self.assertEqual(body["n"], 1)
                    self.assertEqual(headers["Authorization"], "Bearer " + self.secret)
                job = self.job(args)
                self.assertEqual(job["original_size"], "192x144")
                self.assertEqual((args.folder / job["original"]).read_bytes(), self.image)
                with self.assertRaises(api.ApiError):
                    api.execute(args)
                self.assertEqual(transfer.call_count, 1)
                session.update(self.state_from(args), args.folder, argparse.Namespace(
                    action="done", id="01", image=job["original"], original_size=None, cost=None))

    @staticmethod
    def state_from(args):
        return session.read(args.folder / "session.json")

    def test_async_submit_poll_and_retrieve_without_auth(self):
        link = "https://cdn.example.org/file?signature=temporary"
        cases = {
            "runway": {"status": "SUCCEEDED", "output": [link]},
            "higgsfield": {"status": "completed", "images": [{"url": link}]},
            "elevenlabs": {"status": "completed", "content_url": link},
        }
        for name, response in cases.items():
            args = self.prepare(name)
            submit = {"request_id" if name == "higgsfield" else "id": "test-123"}
            returns = [json.dumps(submit), '{"status":"pending"}', json.dumps(response), self.image]
            with patch("api.transfer", side_effect=returns) as send, patch(
                    "socket.getaddrinfo", return_value=[(0, 0, 0, "", ("8.8.8.8", 443))]):
                api.execute(args)
                self.assertEqual(self.job(args)["job_id"], "test-123")
                args.action = "fetch"
                api.execute(args)
                self.assertNotIn("original", self.job(args))
                api.execute(args)
                self.assertIn("original", self.job(args))
                self.assertEqual(send.call_count, 4)
                self.assertEqual(send.call_args.args, (link, {}))
                url, headers, body = send.call_args_list[0].args
                if name == "runway":
                    self.assertEqual(headers["X-Runway-Version"], "2024-11-06")
                    self.assertEqual(body["promptText"], "Glass sunset")
                elif name == "higgsfield":
                    self.assertEqual(headers["Authorization"], "Key " + self.secret)
                    self.assertTrue(url.endswith(api_models.SEEDREAM))
                    self.assertEqual(body["resolution"], "1k")
                else:
                    self.assertEqual(headers["xi-api-key"], self.secret)
                    self.assertEqual(body["model_id"], "gemini-3-pro-image")

    def test_timeout_cannot_replay_or_leak(self):
        args = self.prepare("runway")
        argv = ["api.py", "submit", str(args.folder), "01", "--scope", args.scope,
                "--env-file", str(self.env)]
        err = io.StringIO()
        with patch.object(sys, "argv", argv), patch("api.transfer", side_effect=TimeoutError(
                self.secret)) as send, contextlib.redirect_stderr(err):
            for _ in range(2):
                with self.assertRaises(SystemExit):
                    api.main()
            self.assertEqual(send.call_count, 1)
        self.assertNotIn(self.secret, err.getvalue())
        self.assertEqual(self.job(args)["status"], "uncertain")

    def test_media_restrictions_and_lock(self):
        for url in ("file:///x", "http://cdn.example.org/x", "https://127.0.0.1/x",
                    "https://a:b@localhost/"):
            with self.assertRaises(api.ApiError):
                api.download(url)
        with api.exclusive(self.root):
            with self.assertRaises(api.ApiError), api.exclusive(self.root):
                pass
        self.assertIsNone(api.NoRedirect().redirect_request())


if __name__ == "__main__":
    unittest.main()
