import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), str(ROOT / "bin/.local/bin" / name))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


power_mode = load("power-mode")
modes_menu = load("modes-menu")
DEFAULTS = power_mode.DEFAULTS
TLP_HELPER = ROOT / "system/usr/local/bin/power-mode-tlp"


class FakeSys:
    """a /sys with an AC supply, the laptop panel and one external connector"""

    def __init__(self, root):
        self.root = Path(root)
        self.write("class/power_supply/AC/type", "Mains")
        self.write("class/power_supply/BAT0/type", "Battery")
        self.write("class/drm/card1-eDP-1/status", "connected")
        self.write("class/drm/card1-Writeback-1/status", "connected")
        self.write("class/backlight/intel_backlight/brightness", "")
        self.set(ac=True, screen=False)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n")

    def set(self, ac, screen):
        self.write("class/power_supply/AC/online", "1" if ac else "0")
        self.write("class/drm/card1-DP-5/status", "connected" if screen else "disconnected")


class ModeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.sys = FakeSys(temp.name)
        p = patch.object(power_mode, "SYS", temp.name)
        p.start()
        self.addCleanup(p.stop)

    def test_modes(self):
        for ac, screen, want in ((False, False, "battery"), (False, True, "battery"),
                                 (True, False, "plugged"), (True, True, "docked")):
            with self.subTest(ac=ac, screen=screen):
                self.sys.set(ac, screen)
                self.assertEqual(power_mode.mode(), want)

    def test_no_mains_supply_counts_as_plugged_in(self):
        shutil.rmtree(self.sys.root / "class/power_supply/AC")
        self.assertEqual(power_mode.mode(), "plugged")

    def test_is(self):
        self.sys.set(ac=True, screen=True)
        for args, code in ((["docked"], 0), (["plugged", "battery"], 1), (["bogus"], 2), ([], 2)):
            with self.subTest(args=args), patch("sys.argv", ["power-mode", "is", *args]), \
                    patch("sys.stderr"), self.assertRaises(SystemExit) as raised:
                power_mode.main()
            self.assertEqual(raised.exception.code, code)


class ApplyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.sys = FakeSys(Path(temp.name) / "sys")
        self.brightness = 900
        self.effects = True
        self.calls = []
        for p in (patch.object(power_mode, "SYS", str(self.sys.root)),
                  patch.object(power_mode, "run", self.fake_run),
                  patch.dict(os.environ, {"XDG_RUNTIME_DIR": temp.name})):
            p.start()
            self.addCleanup(p.stop)

    def fake_run(self, *cmd):
        self.calls.append(list(cmd))
        out = ""
        if cmd[0] == "brightnessctl":
            if cmd[-1] == "get":
                out = str(self.brightness)
            elif cmd[-1] == "max":
                out = "1000"
            elif cmd[-2] == "set":
                self.brightness = int(cmd[-1])
        elif cmd[:2] == ("hyprctl", "getoption"):
            out = f"bool: {str(self.effects).lower()}\nset: true\n"
        elif cmd[:2] == ("hyprctl", "eval"):
            self.effects = cmd[2] == "power_effects(false)"
        return subprocess.CompletedProcess(cmd, 0, out, "")

    def evals(self):
        return [c[2] for c in self.calls if c[:2] == ["hyprctl", "eval"]]

    def apply(self, mode, **changes):
        power_mode.apply({**DEFAULTS[mode], **changes})

    def test_nothing_to_change(self):
        self.apply("plugged")
        self.assertEqual(self.evals(), [])   # eval would empty hyprctl configerrors
        self.assertEqual(self.brightness, 900)

    def test_battery_turns_effects_off_and_limits_brightness(self):
        self.apply("battery")
        self.assertEqual(self.evals(), ["power_effects(true)"])
        self.assertEqual(self.brightness, 500)
        noted = Path(os.environ["XDG_RUNTIME_DIR"]) / "power-mode-effects"
        self.assertEqual(noted.read_text(), "off\n")

        self.apply("plugged")
        self.assertEqual(self.evals(), ["power_effects(true)", "power_effects(false)"])
        self.assertEqual(self.brightness, 900)
        self.assertEqual(noted.read_text(), "on\n")

    def test_changing_the_limit_starts_from_the_original_level(self):
        for limit, want in ((50, 500), (30, 300), (70, 700), (100, 900)):
            with self.subTest(limit=limit):
                self.apply("battery", brightness=limit)
                self.assertEqual(self.brightness, want)

    def test_dim_screen_stays_as_it_is(self):
        self.brightness = 300
        self.apply("battery")
        self.assertEqual(self.brightness, 300)
        self.apply("plugged")
        self.assertEqual(self.brightness, 300)

    def test_a_level_picked_on_battery_is_kept(self):
        self.apply("battery")
        self.brightness = 700
        self.apply("plugged")
        self.assertEqual(self.brightness, 700)


class SettingsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.local = self.tmp / "power-modes.local.json"
        for p in (patch.multiple(power_mode, LOCAL=str(self.local), IDLE_OUT=str(self.tmp / "cache/hypridle.conf"),
                                 IDLE_CONF=str(ROOT / "hypr/.config/hypr/hypridle.conf")),
                  patch.dict(os.environ, {"XDG_RUNTIME_DIR": temp.name})):
            p.start()
            self.addCleanup(p.stop)

    def test_saves_only_what_differs_and_reset_removes_it(self):
        self.assertTrue(power_mode.change(["docked", "lock", "45"]))
        self.assertTrue(power_mode.change(["battery", "effects", "on"]))
        self.assertEqual(json.loads(self.local.read_text()),
                         {"docked": {"lock": 45}, "battery": {"effects": True}})
        self.assertEqual(power_mode.settings()["docked"], {**DEFAULTS["docked"], "lock": 45})
        self.assertTrue(power_mode.change(["battery", "effects", "off"]))   # the default again
        self.assertEqual(json.loads(self.local.read_text()), {"docked": {"lock": 45}})
        self.assertTrue(power_mode.change(["docked"]))
        self.assertFalse(self.local.exists())

    def test_rejects_bad_arguments(self):
        for args in (["docked", "lock", "-5"], ["docked", "lock", "1; reboot"], ["docked", "effects", "1"],
                     ["docked", "brightness", "0"], ["docked", "brightness", "101"], ["docked", "lock", "99999"],
                     ["docked", "bogus", "1"], ["bogus", "lock", "1"], ["bogus"], ["docked", "lock"], []):
            with self.subTest(args=args):
                self.assertFalse(power_mode.change(args))
        self.assertFalse(self.local.exists())

    def test_ignores_what_it_cannot_use_in_the_file(self):
        for text in ("not json", "[]", '{"docked": 3}',
                     '{"docked": {"lock": "x; reboot", "effects": 1, "brightness": 0, "suspend": true, "new": 1}}'):
            with self.subTest(text=text):
                self.local.write_text(text)
                self.assertEqual(power_mode.settings(), DEFAULTS)

    def listeners_in(self, text):
        blocks = re.findall(r"^listener \{\n(.*?)^\}", text, flags=re.M | re.S)
        return [{k.strip(): v.strip() for k, v in (line.split("=", 1) for line in block.splitlines())}
                for block in blocks]

    def test_hypridle_conf_matches_the_defaults(self):
        base = Path(power_mode.IDLE_CONF).read_text()
        generated = power_mode.idle_config(DEFAULTS, base)
        self.assertEqual(self.listeners_in(generated), self.listeners_in(base))
        self.assertIn("lock_cmd = pidof hyprlock || hyprlock", generated)

    def test_default_times_run_plain_hypridle(self):
        power_mode.change(["docked", "brightness", "80"])   # not an idle time
        self.assertEqual(power_mode.idle_command(), ["hypridle"])
        self.assertFalse(Path(power_mode.IDLE_OUT).exists())

    def test_changed_times_run_a_generated_config(self):
        power_mode.change(["docked", "lock", "0"])
        power_mode.change(["plugged", "lock", "10"])
        self.assertEqual(power_mode.idle_command(), ["hypridle", "-c", power_mode.IDLE_OUT])
        locks = [(x["timeout"], x["condition_cmd"]) for x in
                 self.listeners_in(Path(power_mode.IDLE_OUT).read_text()) if "hyprlock" in x["on-timeout"]]
        self.assertEqual(locks, [("600", "~/.local/bin/power-mode is plugged"),
                                 ("900", "~/.local/bin/power-mode is plugged battery")])

    def test_falls_back_to_plain_hypridle(self):
        power_mode.change(["docked", "lock", "10"])
        with patch.object(power_mode, "IDLE_CONF", str(self.tmp / "missing")), patch("sys.stderr"):
            self.assertEqual(power_mode.idle_command(), ["hypridle"])


class PopupTests(unittest.TestCase):
    def test_steps(self):
        for key, value, up, want in (
                ("lock", 15, True, 20), ("lock", 15, False, 10), ("lock", 17, True, 20), ("lock", 17, False, 15),
                ("lock", 240, True, 0), ("lock", 0, False, 240), ("lock", 0, True, 0), ("lock", 1, False, 1),
                ("brightness", 50, True, 60), ("brightness", 100, True, 100), ("brightness", 10, False, 10)):
            with self.subTest(key=key, value=value, up=up):
                self.assertEqual(modes_menu.step(key, value, up), want)

    def test_every_step_is_a_valid_setting(self):
        self.assertTrue(all(power_mode.valid("lock", m) for m in modes_menu.MINUTES))
        self.assertTrue(all(power_mode.valid("brightness", p) for p in modes_menu.PERCENTS))

    def test_time_labels(self):
        for minutes, want in ((0, "Never"), (5, "5 min"), (60, "1 h"), (90, "1.5 h"), (100, "1 h 40")):
            self.assertEqual(modes_menu.time_label(minutes), want)

    def test_state_without_a_helper_shows_the_default_profiles(self):
        conf = {"mode": "battery", "modes": DEFAULTS, "changed": ["docked"]}
        with patch.object(modes_menu, "settings", return_value=conf), \
                patch.object(modes_menu, "profiles", return_value=None):
            state = modes_menu.state()
        self.assertFalse(state["profiles_ok"])
        self.assertIn("system-setup.sh", state["note"])
        self.assertEqual(state["modes"]["battery"], {
            "dim": "5 min", "lock": "15 min", "screen_off": "1 h", "suspend": "2 h", "effects": False,
            "profile": "power-saver", "brightness": "50%", "changed": False})
        self.assertTrue(state["modes"]["docked"]["changed"])

    def test_popup_is_registered_with_its_width(self):
        bar_popup = (ROOT / "bin/.local/bin/bar-popup").read_text()
        yuck = (ROOT / "eww/.config/eww/eww.yuck").read_text()
        width = re.search(r'\(defwindow popup-modes\s+:geometry \(geometry :width "(\d+)px"', yuck)[1]
        self.assertIn(f"[modes]={width}", bar_popup)
        self.assertRegex(bar_popup, r"POPUPS=\([^)]*\bmodes\b")


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class DimTests(unittest.TestCase):
    def test_dims_once_and_restores_the_first_level(self):
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            level = tmp / "level"
            level.write_text("900\n")
            tool = tmp / "brightnessctl"
            tool.write_text(f'#!/bin/sh\ncase "$2" in g) cat "{level}" ;; m) echo 1000 ;; set) echo "$3" > "{level}" ;; esac\n')
            tool.chmod(0o755)
            env = {**os.environ, "PATH": f"{tmp}{os.pathsep}{os.environ['PATH']}", "XDG_RUNTIME_DIR": temp}

            def dim(action):
                subprocess.run(["bash", str(ROOT / "bin/.local/bin/hypr-dim.sh"), action], env=env, check=True)
                return level.read_text()

            self.assertEqual(dim("dim"), "200\n")
            self.assertEqual(dim("dim"), "200\n")   # another mode's timer
            self.assertEqual(dim("restore"), "900\n")
            level.write_text("100\n")
            self.assertEqual(dim("dim"), "100\n")   # never brighter
            self.assertEqual(dim("restore"), "100\n")


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class TlpHelperTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.sys = FakeSys(self.tmp / "sys")
        self.run_dir = self.tmp / "run"
        (self.run_dir / "tlp").mkdir(parents=True)
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        self.log = self.tmp / "tlp.log"
        tlp = bin_dir / "tlp"
        tlp.write_text(f'#!/bin/sh\necho "$*" >> "{self.log}"\n')
        tlp.chmod(0o755)
        self.env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                    "POWER_MODE_SYS": str(self.sys.root), "POWER_MODE_RUN": str(self.run_dir),
                    "POWER_MODE_ETC": str(self.tmp),
                    "POWER_MODE_SETTLE": "0"}

    def helper(self, *args):
        return subprocess.run(["bash", str(TLP_HELPER), *args], env=self.env,
                              capture_output=True, text=True)

    def tlp_calls(self):
        return self.log.read_text().split("\n")[:-1] if self.log.exists() else []

    def tlp_applied(self, code):
        (self.run_dir / "tlp/manual_mode").write_text("")
        (self.run_dir / "tlp/last_pwr").write_text(f"{code} 0\n")

    def test_each_mode_gets_its_profile(self):
        for ac, screen, profile in ((True, True, "performance"), (True, False, "balanced"),
                                    (False, True, "power-saver")):
            with self.subTest(profile=profile):
                self.sys.set(ac, screen)
                self.log.unlink(missing_ok=True)
                result = self.helper("apply")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.tlp_calls(), [profile])

    def test_profile_already_applied_is_not_applied_again(self):
        self.sys.set(ac=True, screen=True)
        self.tlp_applied(0)
        self.helper("apply")
        self.assertEqual(self.tlp_calls(), [])

    def test_tlp_auto_mode_is_always_replaced(self):
        self.sys.set(ac=True, screen=True)
        (self.run_dir / "tlp/last_pwr").write_text("0 0\n")   # same profile, but no manual_mode
        self.helper("apply")
        self.assertEqual(self.tlp_calls(), ["performance"])

    def test_pin_wins_until_auto(self):
        self.sys.set(ac=False, screen=False)
        self.assertEqual(self.helper("pin", "performance").returncode, 0)
        self.assertEqual((self.run_dir / "power-mode-tlp.pin").read_text(), "performance\n")
        self.helper("apply")
        self.assertEqual(self.tlp_calls(), ["performance", "performance"])
        self.helper("auto")
        self.assertFalse((self.run_dir / "power-mode-tlp.pin").exists())
        self.assertEqual(self.tlp_calls()[-1], "power-saver")

    def test_set_changes_one_mode_and_applies_it(self):
        self.sys.set(ac=True, screen=True)
        self.assertEqual(self.helper("set", "docked", "balanced").returncode, 0)
        self.assertEqual(self.helper("set", "battery", "balanced").returncode, 0)
        self.assertEqual(self.helper("profiles").stdout, "docked=balanced\nplugged=balanced\nbattery=balanced\n")
        self.assertEqual(self.tlp_calls(), ["balanced", "balanced"])
        conf = self.tmp / "power-mode-tlp.conf"
        self.assertEqual(conf.stat().st_mode & 0o777, 0o644)
        self.assertEqual(list(self.tmp.glob("power-mode-tlp.conf.*")), [])
        self.helper("set", "docked", "performance")
        self.assertEqual(self.helper("profiles").stdout.splitlines()[0], "docked=performance")

    def test_set_rejects_bad_arguments(self):
        for args in (("docked", "turbo"), ("bogus", "balanced"), ("docked",), (), (".*", "balanced")):
            with self.subTest(args=args):
                self.assertEqual(self.helper("set", *args).returncode, 2)
        self.assertFalse((self.tmp / "power-mode-tlp.conf").exists())

    def test_ignores_bad_lines_in_the_conf(self):
        (self.tmp / "power-mode-tlp.conf").write_text("docked=$(reboot)\nplugged\n# x\nbattery=balanced")
        self.assertEqual(self.helper("profiles").stdout, "docked=performance\nplugged=balanced\nbattery=balanced\n")

    def test_rejects_unknown_profiles(self):
        result = self.helper("pin", "turbo; reboot")
        self.assertEqual(result.returncode, 2)
        self.assertFalse((self.run_dir / "power-mode-tlp.pin").exists())
        self.assertEqual(self.tlp_calls(), [])

    def test_mode(self):
        self.sys.set(ac=True, screen=True)
        self.assertEqual(self.helper("mode").stdout, "docked\n")


if __name__ == "__main__":
    unittest.main()
