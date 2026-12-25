"""sysmon-menu's sensor reads, against a fake /sys."""
import importlib.machinery
import importlib.util
from collections import Counter
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "bin/.local/bin/sysmon-menu"


def load():
    loader = importlib.machinery.SourceFileLoader("sysmon_menu", str(SCRIPT))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


class SensorTests(unittest.TestCase):
    def setUp(self):
        self.menu = load()
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for number, name in enumerate(("acpitz", "nvme", "thinkpad", "coretemp")):
            self.write(f"/sys/class/hwmon/hwmon{number}/name", name)
        self.write("/sys/class/hwmon/hwmon1/temp1_input", "41850")
        self.write("/sys/class/hwmon/hwmon2/fan1_input", "2100")
        self.write("/proc/acpi/ibm/fan", "status:\t\tenabled\nlevel:\t\tauto")
        for number, (label, value) in enumerate((("Package id 0", 61000), ("Core 0", 59000), ("Core 1", 60000)), 1):
            self.write(f"/sys/class/hwmon/hwmon3/temp{number}_label", label)
            self.write(f"/sys/class/hwmon/hwmon3/temp{number}_input", value)
        for cpu, khz in enumerate((1800000, 2200000)):
            self.write(f"/sys/devices/system/cpu/cpu{cpu}/cpufreq/scaling_cur_freq", khz)

        self.reads = Counter()
        real_read, real_glob = self.menu.read, self.menu.glob.glob

        def read(path, default=""):
            self.reads[path] += 1
            return real_read(self.path(path), default)

        def fake_glob(pattern):
            return ["/" + Path(p).relative_to(self.root).as_posix() for p in real_glob(str(self.path(pattern)))]

        self.enterContext(patch.object(self.menu, "read", read))
        self.enterContext(patch.object(self.menu.glob, "glob", fake_glob))

    def path(self, name):
        return self.root / str(name).lstrip("/")

    def write(self, name, text):
        self.path(name).parent.mkdir(parents=True, exist_ok=True)
        self.path(name).write_text(f"{text}\n", encoding="utf-8")

    def test_popup_gets_every_temperature(self):
        self.assertEqual(self.menu.temps(), {"cpu": 61, "cores": [59, 60], "ssd": 41})

    def test_bar_leaves_the_ssd_and_the_cores_alone(self):
        self.assertEqual(self.menu.temps(details=False)["cpu"], 61)
        asked = {path for path in self.reads if path.endswith("_input")}
        self.assertEqual(asked, {"/sys/class/hwmon/hwmon3/temp1_input"})

    def test_each_value_is_read_once(self):
        self.menu.temps()
        self.assertEqual(self.menu.freq_ghz(), 2.0)
        self.assertEqual({path: n for path, n in self.reads.items()
                          if n > 1 and path.endswith(("_input", "_freq"))}, {})

    def test_sensors_are_searched_for_once(self):
        self.menu.temps(), self.menu.fan()
        self.reads.clear()
        self.menu.temps(), self.menu.fan()
        self.assertEqual(self.reads["/sys/class/hwmon/hwmon0/name"], 0)

    def test_sensor_that_moves_is_found_again(self):
        self.menu.temps()
        self.write("/sys/class/hwmon/hwmon3/name", "iwlwifi_1")
        self.write("/sys/class/hwmon/hwmon7/name", "coretemp")
        self.write("/sys/class/hwmon/hwmon7/temp1_label", "Package id 0")
        self.write("/sys/class/hwmon/hwmon7/temp1_input", "70000")
        self.assertEqual(self.menu.temps(details=False)["cpu"], 70)


if __name__ == "__main__":
    unittest.main()
