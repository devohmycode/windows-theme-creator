"""Offline tests for allocation, tracking, previews and comparison."""
import argparse
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/icon-wallpaper/scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    import session
    import wallpaper

    # Other skills expose their own gallery.py in the same test process.
    spec = importlib.util.spec_from_file_location("wallpaper_gallery", SCRIPTS / "gallery.py")
    gallery = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gallery)
finally:
    sys.path.pop(0)


def route(provider="A", model="X", price="2.50"):
    return dict(provider=provider, model=model, price=price, unit="credits", resolution="2K")


def make(**options):
    brief = dict(mode="express", routes=[route()], size="448x360", subject="Heron", prompt="Glass bird")
    brief.update(options)
    return session.plan(brief)


class WallpaperTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.icons = self.folder / "icons"
        self.icons.mkdir()
        Image.new("RGB", (48, 48), "red").save(self.icons / "Test.png")
        Image.new("RGB", (448, 360), "white").save(self.folder / "clean.png")

    def change(self, state, action, id="01", **kwargs):
        args = argparse.Namespace(action=action, id=id, **kwargs)
        session.update(state, self.folder, args)

    def test_express_guided_and_comparative(self):
        self.assertEqual(len(make()["jobs"]), 1)
        guided = make(mode="guided", total=2, vary="mood", prompts=["Day", "Dusk"])
        self.assertEqual([j["prompt"] for j in guided["jobs"]], ["Day", "Dusk"])
        self.assertEqual(len(make(mode="comparative")["jobs"]), 2)
        with self.assertRaises(ValueError):
            make(mode="comparative", total=1)
        with self.assertRaises(ValueError):
            make(mode="comparative", prompts=["Day", "Dusk"])

    def test_even_and_uneven_allocations(self):
        state = make(mode="comparative", total=5, routes=[route(), route("B")])
        self.assertEqual([j["route"] for j in state["jobs"]], [0, 1, 0, 1, 0])
        self.assertEqual([t["known"] for t in state["totals"]], ["7.50", "5.00"])
        custom = [dict(route(), count=1), dict(route(model="Y"), count=3)]
        state = make(mode="guided", total=4, routes=custom)
        self.assertEqual([j["route"] for j in state["jobs"]], [0, 1, 1, 1])
        self.assertEqual(state["totals"][0]["known"], "10.00")
        with self.assertRaises(ValueError):
            make(total=3, routes=custom)
        with self.assertRaises(ValueError):
            make(total=1, routes=[route(), route("B")])
        with self.assertRaises(ValueError):
            make(total=2, routes=[route(), route()])

    def test_caps_and_unknown_costs(self):
        caps = [dict(provider="A", unit="credits", limit="5")]
        make(strategy="capped", caps=caps, total=2)
        for kwargs in (dict(total=3), dict(routes=[route(price=None)]),
                       dict(routes=[route("B")]), dict(caps=[])):
            with self.assertRaises(ValueError):
                make(strategy="capped", **dict({"caps": caps}, **kwargs))
        self.assertTrue(make(routes=[route(price=None)])["totals"][0]["incomplete"])
        with self.assertRaises(ValueError):
            make(strategy="included", routes=[route(price=0)])
        make(strategy="included", routes=[dict(route(price=0), included=True)])

    def test_stale_approval_and_overrun(self):
        state = make(total=2)
        with self.assertRaises(ValueError):
            self.change(state, "start")
        self.change(state, "approve", code=session.token(state))
        state["brief"]["routes"][0]["model"] = "New"
        with self.assertRaises(ValueError):
            self.change(state, "start")
        state["brief"]["routes"][0]["model"] = "X"
        self.change(state, "start")
        self.change(state, "failed", cost="3")
        with self.assertRaises(ValueError):
            self.change(state, "start", "02")

    def test_partial_session_and_favorites(self):
        state = make(total=2, subject="</script><script>bad()</script>")
        self.change(state, "approve", code=session.token(state))
        self.change(state, "start")
        self.change(state, "job", job_id="private-id")
        self.change(state, "uncertain")
        session.write(self.folder, state)
        state = session.read(self.folder / "session.json")
        with self.assertRaises(ValueError):
            self.change(state, "start")
        with self.assertRaises(ValueError):
            self.change(state, "job", job_id="other")
        with self.assertRaises(ValueError):
            self.change(state, "done", image="icons/Test.png", original_size=None)
        self.change(state, "done", image="clean.png", original_size="1024x768", cost="2.4")
        session.write(self.folder, state)
        output = self.folder / "review"
        html = gallery.build(self.folder, self.icons, output).read_text("utf-8")
        self.assertNotIn("private-id", html)
        self.assertNotIn("</script><script>bad", html)
        data = json.loads(html.split("const data=")[1].split(";\n")[0])
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["cost"], "2.4 credits actual")
        self.assertTrue((output / "icons.png").is_file())
        with self.assertRaises(FileExistsError):
            gallery.build(self.folder, self.icons, output)
        selection = dict(session=state["session"], favorites=["01"])
        self.assertEqual(session.selected(state, selection)[0]["image"], "clean.png")
        for bad in (dict(session="other"), dict(favorites=["02"])):
            with self.assertRaises(ValueError):
                session.selected(state, dict(selection, **bad))

    def test_placements_and_threshold(self):
        samples = wallpaper.select(self.icons, None) * 4
        clean = Image.new("RGB", (448, 360), "white")
        for side in wallpaper.SIDES:
            preview = wallpaper.preview(Image.new("RGBA", clean.size), samples, side)
            mask = gallery.warnings(clean, side)
            adjusted = wallpaper.shade(clean, side)
            if side == "none":
                self.assertIsNone(preview.getbbox())
                self.assertIsNone(mask.getbbox())
                self.assertIsNone(wallpaper.contrast(clean, side))
            else:
                self.assertIsNotNone(preview.getbbox())
                self.assertIsNotNone(mask.getbbox())
                self.assertGreaterEqual(wallpaper.contrast(adjusted, side), 4.5)
                self.assertIsNone(gallery.warnings(adjusted, side).getbbox())
        for gray in (118, 119):
            image = Image.new("RGB", clean.size, (gray,)*3)
            self.assertEqual(bool(gallery.warnings(image, "left").getbbox()), gray == 119)


if __name__ == "__main__":
    unittest.main()
