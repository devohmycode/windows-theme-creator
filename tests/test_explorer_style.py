import io
import json
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "explorer-styler" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import explorer_style as api


def theme():
    return {
        "preferred": "dark",
        "variants": {
            "dark": {"canvas": "#1A1A1A", "surface": "#222222", "border": "#886644"},
            "light": {"canvas": "#F4F1EA", "surface": "#FFFFFF", "border": "#C8B89A"},
        },
    }


def window(hwnd, class_name, style=api.WS_CAPTION | api.WS_THICKFRAME, visible=True):
    return api.Window(hwnd, class_name, class_name, style, visible, 100 + hwnd)


def namespace(**kwargs):
    values = dict(
        command="plan",
        effect="mica",
        scope="explorer",
        theme=None,
        mode="preferred",
        tint="auto",
        border="keep",
        caption="keep",
        dark_mode="keep",
        corners="keep",
        state=None,
        force=False,
        interval=0.75,
        part="all",
        settings_command=None,
        output=None,
        install_dir=None,
        clear_address=False,
        clear_bar=False,
        clear_winui=False,
        show_line=False,
        hidden=None,
        extensions=None,
        checkboxes=None,
        compact=None,
        separate_process=None,
        transparency=None,
        classic_menu=None,
    )
    values.update(kwargs)
    return Namespace(**values)


class ExplorerStyleTests(unittest.TestCase):
    def test_colors_and_window_selection(self):
        self.assertEqual(api.parse_argb("#C8F4F1EA", 1), 0xC8F4F1EA)
        self.assertEqual(api.parse_argb("#F4F1EA", 200), 0xC8F4F1EA)
        self.assertEqual(api.pack_colorref("#886644"), 0x00446688)
        windows = [
            window(1, "CabinetWClass"),
            window(2, "ExploreWClass", visible=False),
            window(3, "Notepad"),
            window(4, "Shell_TrayWnd"),
            window(5, "Progman", style=api.WS_CAPTION),
        ]
        explorer = api.select_windows(windows, "explorer")
        toplevel = api.select_windows(windows, "toplevel")
        self.assertEqual([item.hwnd for item in explorer], [1])
        self.assertEqual([item.hwnd for item in toplevel], [1, 3])

    def test_effect_order_follows_the_build(self):
        mica, _notes = api.build_operations("mica", 22621, 0x3C000000, None, None, None, None)
        self.assertEqual(mica, [
            ("accent", 0, 0, 0),
            ("attr", api.ATTR_BACKDROP, api.BACKDROP_MICA),
            ("attr", api.ATTR_HOST, 1),
        ])
        blur, _notes = api.build_operations("blur", 22621, 0xC8FFFFFF, api.COLOR_NONE, None, 1, None)
        self.assertEqual(blur[0], ("attr", api.ATTR_BACKDROP, api.BACKDROP_NONE))
        self.assertEqual(blur[1], ("accent", api.ACCENT_BLUR, 2, 0xC8FFFFFF))
        self.assertIn(("attr", api.ATTR_BORDER, api.COLOR_NONE), blur)
        self.assertIn(("attr", api.ATTR_DARK, 1), blur)
        self.assertIn("backdrop:mica", api.describe(mica))
        self.assertIn("border:none", api.describe(blur))
        self.assertIn("dark:on", api.describe(blur))
        legacy, notes = api.build_operations("acrylic", 19041, 0x64FFFFFF, None, None, None, None)
        self.assertEqual(legacy, [("accent", api.ACCENT_ACRYLIC, 2, 0x64FFFFFF)])
        self.assertTrue(any("Windows 10" in note for note in notes))
        with self.assertRaises(api.Unsupported):
            api.build_operations("mica", 19041, 0, None, None, None, None)

    def test_theme_tint_uses_canvas_and_keeps_mica_off_the_compositor(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "theme.json"
            path.write_text(json.dumps(theme()), encoding="utf-8")
            reg = api.MemoryRegistry()
            args = namespace(command="plan", effect="blur", theme=str(path), mode="dark", tint="auto")
            code, document = api.dispatch(args, reg=reg, windows=[window(7, "CabinetWClass")])
        self.assertEqual(code, 0)
        self.assertEqual(document["tint"], "#3C1A1A1A")
        self.assertIn("accent:blur:#3C1A1A1A", document["operations"])
        self.assertTrue(any("address bar" in note for note in document["notes"]))

    def test_apply_stops_for_an_in_process_owner(self):
        reg = api.MemoryRegistry({("HKLM", api.EBM_FOLDER_KEY): {"DriveMask": 255}})
        args = namespace(command="apply", effect="blur")

        def boom():
            raise AssertionError("backend should not run")

        with tempfile.TemporaryDirectory() as folder:
            args.state = str(Path(folder) / "state.json")
            code, document = api.dispatch(args, reg=reg, windows=[window(1, "CabinetWClass")], backend_factory=boom)
        self.assertEqual(code, 2)
        self.assertFalse(document["applied"])
        self.assertIn("ExplorerBlurMica", document["conflicts"][0])
        self.assertFalse(Path(args.state).exists())

    def test_force_apply_records_state_and_restore_resets_only_what_changed(self):
        reg = api.MemoryRegistry({
            ("HKLM", api.EBM_FOLDER_KEY): {},
            ("HKCU", api.PERSONALIZE): {"AppsUseLightTheme": 0, "EnableTransparency": 1},
        })
        backend = api.LogBackend()
        folder_window = window(4, "CabinetWClass")
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / "state.json"
            args = namespace(
                command="apply",
                effect="blur",
                border="none",
                dark_mode="on",
                force=True,
                state=str(state),
            )
            code, document = api.dispatch(args, reg=reg, windows=[folder_window], backend_factory=lambda: backend)
            self.assertEqual(code, 0)
            self.assertTrue(document["applied"])
            self.assertEqual(backend.calls[0][0], "attr")
            self.assertEqual(backend.calls[0][2], api.ATTR_BACKDROP)
            saved = json.loads(state.read_text(encoding="utf-8"))
            self.assertEqual(saved["effects"]["border"], "none")
            self.assertIsNone(saved["effects"]["caption"])
            restore = namespace(command="restore", state=str(state))
            code, restored = api.dispatch(restore, reg=reg, windows=[folder_window], backend_factory=lambda: backend)
        self.assertEqual(code, 0)
        self.assertTrue(restored["restored"]["effects"])
        self.assertFalse(state.exists())
        border_calls = [call for call in backend.calls if call[0] == "attr" and call[2] == api.ATTR_BORDER]
        self.assertEqual(border_calls[-1][3], api.COLOR_DEFAULT)

    def test_border_conflict_is_separate_from_a_disabled_mod(self):
        mods = api.WINDHAWK_MODS_KEY
        reg = api.MemoryRegistry({
            ( "HKLM", mods + r"\invisible-borders"): {"Disabled": 0},
            ( "HKLM", mods + r"\translucent-windows"): {"Disabled": 1},
        })
        self.assertEqual(api.enabled_windhawk_mods(reg), {"invisible-borders"})
        self.assertEqual(api.conflicts_for("explorer", "mica", False, False, api.enabled_windhawk_mods(reg)), [])
        bordered = api.conflicts_for("explorer", "mica", True, False, api.enabled_windhawk_mods(reg))
        self.assertEqual(len(bordered), 1)
        self.assertIn("border", bordered[0])

    def test_settings_round_trip_and_classic_menu(self):
        reg = api.MemoryRegistry({
            ("HKCU", api.VIEW_SETTINGS["hidden"][0]): {"Hidden": 2},
        })
        with tempfile.TemporaryDirectory() as folder:
            state = str(Path(folder) / "state.json")
            first = namespace(command="settings", settings_command="apply", state=state, hidden="show", classic_menu="on")
            code, document = api.dispatch(first, reg=reg, notify=lambda: None)
            self.assertEqual(code, 0)
            self.assertEqual(reg.read_value("HKCU", api.VIEW_SETTINGS["hidden"][0], "Hidden"), 1)
            self.assertEqual(reg.read_value("HKCU", api.CLASSIC_INPROC, ""), "")
            second = namespace(command="settings", settings_command="apply", state=state, hidden="hide")
            api.dispatch(second, reg=reg, notify=lambda: None)
            api.dispatch(namespace(command="settings", settings_command="restore", state=state), reg=reg, notify=lambda: None)
        self.assertEqual(reg.read_value("HKCU", api.VIEW_SETTINGS["hidden"][0], "Hidden"), 2)
        self.assertFalse(reg.exists("HKCU", api.CLASSIC_INPROC))

    def test_draft_ini_does_not_require_a_dll_unless_install_dir_is_used(self):
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder) / "config.ini"
            code, document = api.dispatch(namespace(
                command="draft-ini",
                effect="mica",
                output=str(destination),
                clear_address=True,
            ))
            self.assertEqual(code, 0)
            self.assertIn("effect=2", destination.read_text(encoding="utf-8"))
            self.assertIn("clearAddress=true", document["ini"])
            with self.assertRaises(ValueError):
                api.dispatch(namespace(command="draft-ini", effect="acrylic", install_dir=folder))
            (Path(folder) / "ExplorerBlurMica.dll").write_bytes(b"")
            code, written = api.dispatch(namespace(command="draft-ini", effect="acrylic", install_dir=folder))
        self.assertEqual(code, 0)
        self.assertTrue(written["path"].endswith("config.ini"))

    def test_catalog_and_status_shapes(self):
        code, document = api.dispatch(namespace(command="catalog"))
        self.assertEqual(code, 0)
        self.assertIn("mica", document["effects"])
        self.assertIn("address bar background", document["insideProcessOnly"])
        with tempfile.TemporaryDirectory() as folder:
            ini = Path(folder) / "config.ini"
            ini.write_text("[config]\neffect=1\nclearAddress=true\n", encoding="utf-8")
            reg = api.MemoryRegistry({
                ("HKLM", api.EBM_FOLDER_KEY): {},
                ("HKLM", api.EBM_SERVER_KEY): {"": str(Path(folder) / "ExplorerBlurMica.dll")},
                ("HKLM", r"SOFTWARE\Windhawk"): {},
            })
            code, status = api.dispatch(namespace(command="status"), reg=reg)
        self.assertEqual(code, 0)
        self.assertEqual(status["explorerBlurMica"]["effect"], "acrylic")
        self.assertTrue(status["windhawk"]["installed"])

    def test_main_catalog_prints_json(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = api.main(["catalog"])
        self.assertEqual(code, 0)
        self.assertIn("\"mica\"", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
