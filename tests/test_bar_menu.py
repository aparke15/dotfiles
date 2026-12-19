import importlib.machinery
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
WAYBAR = ROOT / "waybar/.config/waybar"
loader = importlib.machinery.SourceFileLoader("bar_menu", str(ROOT / "bin/.local/bin/bar-menu"))
spec = importlib.util.spec_from_loader(loader.name, loader)
bar_menu = importlib.util.module_from_spec(spec)
loader.exec_module(bar_menu)


class StripJsoncTests(unittest.TestCase):
    def test_unterminated_block_comment(self):
        for source in ("/* comment", '{"a": 1} /*/', "/* comment\n// still inside"):
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, "block comment"):
                bar_menu.strip_jsonc(source)

    def test_preserves_strings_and_removes_actual_trailing_commas(self):
        command = r'printf ",} ,] , ] /* keep */ // keep" \\end'
        source = '{"items": [' + json.dumps(command) + ', /* comment */ ], // comment\n}'
        self.assertEqual(json.loads(bar_menu.strip_jsonc(source)), {"items": [command]})

    def test_dangling_escape_is_left_for_the_json_decoder(self):
        with self.assertRaises(json.JSONDecodeError):
            json.loads(bar_menu.strip_jsonc('"first\\'))

    def test_repo_module_definitions(self):
        definitions = json.loads(bar_menu.strip_jsonc((WAYBAR / "modules.jsonc").read_text()))
        self.assertIn("tray", definitions)
        self.assertEqual(definitions["custom/quick"]["on-click"],
                         "~/.local/bin/bar-popup toggle quick")


class BuildTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        directory = Path(temp.name)
        real = directory / "layouts.json"
        shutil.copyfile(WAYBAR / "layouts.json", real)
        self.layout = directory / "linked-layouts.json"
        self.layout.symlink_to(real)
        self.local = directory / "layouts.local.json"
        self.out = directory / "cache" / "config.jsonc"
        self.modules = str(WAYBAR / "modules.jsonc")
        settings = patch.multiple(bar_menu, LAYOUTS=str(self.layout), LOCAL=str(self.local),
                                  OUT=str(self.out), MODULES=self.modules)
        settings.start()
        self.addCleanup(settings.stop)

    def read_config(self):
        return json.loads(bar_menu.strip_jsonc(self.out.read_text()))

    def test_generates_small_and_large_bars(self):
        monitors = [
            {"name": "eDP-1", "width": 2560, "scale": 1.25},
            {"name": "DP-1", "width": 2560, "scale": 1},
            {"name": "DP-2", "width": 2200, "scale": 1},
        ]
        with patch.object(bar_menu, "monitors", return_value=monitors):
            bar_menu.build()

        small, large = self.read_config()
        layout = json.loads(self.layout.read_text())
        self.assertEqual(small["output"], ["eDP-1"])
        self.assertEqual(large["output"], ["!eDP-1", "*"])
        for profile, bar in (("small", small), ("large", large)):
            hidden = set(layout["hidden"].get(profile, []))
            for sec, mods in layout["sections"].items():
                self.assertEqual(bar[f"modules-{sec}"], [m for m in mods if m not in hidden])
            self.assertEqual(bar["include"], [self.modules])
            self.assertNotIn("tray", bar["modules-right"])

    def test_generates_large_fallback_and_can_enable_tray(self):
        with patch.object(bar_menu, "monitors", return_value=[]), patch.object(bar_menu, "reload"):
            bar_menu.build()
            large, = self.read_config()
            self.assertEqual(large["output"], ["*"])
            self.assertNotIn("tray", large["modules-right"])
            bar_menu.set_shown("large", "tray", True)

        large, = self.read_config()
        self.assertIn("tray", large["modules-right"])
        self.assertTrue(self.layout.is_symlink())

    def test_small_screen_alone_copies_small_until_edited(self):
        laptop = [{"name": "eDP-1", "width": 2560, "scale": 1.25}]
        layout = json.loads(self.layout.read_text())
        layout["hidden"].pop("small_alone", None)
        layout["hidden"]["small"] = ["tray", "clock"]
        self.layout.write_text(json.dumps(layout))

        with patch.object(bar_menu, "monitors", return_value=laptop), \
                patch.object(bar_menu, "reload"):
            bar_menu.build()
            alone, large = self.read_config()
            self.assertEqual(alone["output"], ["eDP-1"])
            self.assertNotIn("clock", alone["modules-right"])

            bar_menu.set_shown("small_alone", "clock", True)
            alone, _ = self.read_config()
            self.assertIn("clock", alone["modules-right"])
            self.assertNotIn("tray", alone["modules-right"])

        hidden = json.loads(self.local.read_text())["hidden"]
        self.assertEqual(hidden["small"], ["tray", "clock"])   # the other column is untouched
        self.assertEqual(hidden["small_alone"], ["tray"])

    def test_small_screen_with_others_uses_small(self):
        layout = json.loads(self.layout.read_text())
        layout["hidden"]["small"] = ["clock"]
        layout["hidden"]["small_alone"] = []
        self.layout.write_text(json.dumps(layout))
        monitors = [{"name": "eDP-1", "width": 2560, "scale": 1.25},
                    {"name": "DP-1", "width": 2560, "scale": 1}]
        with patch.object(bar_menu, "monitors", return_value=monitors):
            bar_menu.build()
        small, _ = self.read_config()
        self.assertNotIn("clock", small["modules-right"])

    def test_changes_go_to_the_local_file_and_leave_the_defaults(self):
        defaults = self.layout.read_text()
        self.assertFalse(self.local.exists())
        with patch.object(bar_menu, "monitors", return_value=[]), \
                patch.object(bar_menu, "reload"):
            bar_menu.set_shown("large", "clock", False)
            bar_menu.move("clock", "@left")
        self.assertEqual(self.layout.read_text(), defaults)
        mine = json.loads(self.local.read_text())
        self.assertEqual(set(mine), {"sections", "hidden"})
        self.assertIn("clock", mine["hidden"]["large"])
        self.assertEqual(bar_menu.layouts()["sections"]["left"][-1], "clock")
        self.assertEqual(bar_menu.layouts()["bar"], json.loads(defaults)["bar"])

    def test_merge_adds_new_default_items_and_drops_removed_ones(self):
        default = {
            "bar": {}, "small_max_width": 2200,
            "sections": {"left": ["a", "new", "b"], "right": ["c", "added-hidden"]},
            "hidden": {"small": ["added-hidden"], "large": []},
        }
        mine = {
            "sections": {"left": ["b", "a", "gone"], "right": ["c"]},
            "hidden": {"small": ["b", "gone"], "large": ["c"]},
        }
        lay = bar_menu.merge(default, mine)
        self.assertEqual(lay["sections"], {"left": ["b", "a", "new"], "right": ["c", "added-hidden"]})
        self.assertEqual(lay["hidden"], {"small": ["b", "added-hidden"], "large": ["c"]})

    def test_failed_replace_preserves_config_and_removes_temporary_file(self):
        self.out.parent.mkdir()
        self.out.write_text("existing config")
        with patch.object(bar_menu, "monitors", return_value=[]), \
                patch.object(bar_menu.os, "replace", side_effect=OSError("replace failed")):
            with self.assertRaisesRegex(OSError, "replace failed"):
                bar_menu.build()

        self.assertEqual(self.out.read_text(), "existing config")
        self.assertEqual(list(self.out.parent.iterdir()), [self.out])


if __name__ == "__main__":
    unittest.main()
