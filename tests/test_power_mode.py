import importlib.machinery
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("power_mode", str(ROOT / "bin/.local/bin/power-mode"))
spec = importlib.util.spec_from_loader(loader.name, loader)
power_mode = importlib.util.module_from_spec(spec)
loader.exec_module(power_mode)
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
        return subprocess.CompletedProcess(cmd, 0, out, "")

    def evals(self):
        return [c[2] for c in self.calls if c[:2] == ["hyprctl", "eval"]]

    def test_first_check_leaves_effects_to_the_config(self):
        power_mode.apply("plugged", None)
        self.assertEqual(self.evals(), [])
        self.assertEqual(self.brightness, 900)
        self.assertTrue(any(c[0].endswith("battery-menu") for c in self.calls))

    def test_unplugging_turns_effects_off_and_caps_brightness(self):
        power_mode.apply("battery", "docked")
        self.assertEqual(self.evals(), ["power_effects(true)"])
        self.assertEqual(self.brightness, 500)

        power_mode.apply("plugged", "battery")
        self.assertEqual(self.evals(), ["power_effects(true)", "power_effects(false)"])
        self.assertEqual(self.brightness, 900)

    def test_docking_from_plugged_in_changes_no_effects(self):
        power_mode.apply("docked", "plugged")
        self.assertEqual(self.evals(), [])
        self.assertFalse([c for c in self.calls if c[0] == "brightnessctl"])

    def test_dim_screen_stays_as_it_is(self):
        self.brightness = 300
        power_mode.apply("battery", "plugged")
        self.assertEqual(self.brightness, 300)
        power_mode.apply("plugged", "battery")
        self.assertEqual(self.brightness, 300)

    def test_a_level_picked_on_battery_is_kept(self):
        power_mode.apply("battery", "plugged")
        self.brightness = 700
        power_mode.apply("plugged", "battery")
        self.assertEqual(self.brightness, 700)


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
