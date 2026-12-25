"""bluetooth-menu against a fake BlueZ on a private bus, with stand-ins for the desktop commands."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "bin/.local/bin/bluetooth-menu"
HCI = "/org/bluez/hci0"
ADAPTER, DEVICE = "org.bluez.Adapter1", "org.bluez.Device1"
HAVE_BUS = bool(importlib.util.find_spec("gi") and shutil.which("dbus-daemon"))


def device_path(number):
    return f"{HCI}/dev_00_00_00_00_00_{number:02X}"


@unittest.skipUnless(HAVE_BUS, "needs python-gobject and dbus-daemon")
class BluetoothMenuTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.log, self.popup = self.tmp / "log", self.tmp / "popup-is-open"
        self.log.touch()
        self.popup.touch()
        commands, home = self.tmp / "bin", self.tmp / "home"
        commands.mkdir()
        (home / ".local/bin").mkdir(parents=True)
        for path, body in {
            commands / "eww": '[ "$1" != active-windows ] || { [ ! -e "$POPUP" ] || echo "popup-bluetooth: x"; exit; }\n'
                              'shift; printf "eww %s\\n" "$@" >> "$LOG"',
            commands / "notify-send": 'printf "%s|" notify "$@" >> "$LOG"; echo >> "$LOG"; echo 7',
            commands / "rfkill": 'echo "rfkill $*" >> "$LOG"; echo 0 > "$RFKILL/rfkill0/soft"',
            commands / "wofi": 'printf "%s|" wofi "$@" >> "$LOG"; cat | tr "\\n" "|" >> "$LOG"; echo >> "$LOG"\n'
                               '[ "$ANSWER" != wait ] || exec sleep 30\n'
                               '[ -n "$ANSWER" ] || exit 1\nprintf "%s\\n" "$ANSWER"',
            home / ".local/bin/bar-popup": 'echo "bar-popup $*" >> "$LOG"; rm -f "$POPUP"',
        }.items():
            path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
            path.chmod(0o700)
        # an abstract socket: the checkout's path can be too long for a socket file
        address = f"unix:abstract=dotfiles-test-{uuid.uuid4()}"
        self.env = {
            "PATH": f"{commands}:{os.environ['PATH']}", "HOME": str(home), "XDG_RUNTIME_DIR": str(self.tmp),
            "DBUS_SYSTEM_BUS_ADDRESS": address, "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent",
            "LOG": str(self.log), "POPUP": str(self.popup), "RFKILL": str(self.tmp / "rfkill"),
            "LC_ALL": "C.UTF-8",
        }
        self.controllers = self.tmp / "controllers/hci0"
        self.controllers.mkdir(parents=True)
        # the real script, looking at these folders instead of /sys
        self.script = self.tmp / "bluetooth-menu"
        source = SCRIPT.read_text(encoding="utf-8")
        for real, fake in (("/sys/class/rfkill", "rfkill"), ("/sys/class/bluetooth", "controllers")):
            self.assertEqual(source.count(f'"{real}"'), 1)
            source = source.replace(f'"{real}"', json.dumps(str(self.tmp / fake)))
        # and checking the popup, and grouping updates, ten times as often, so the tests wait less
        for real, fake in (("timeout_add(1000, self.check_popup)", "timeout_add(100, self.check_popup)"),
                           ("timeout_add(500, self.update)", "timeout_add(50, self.update)")):
            self.assertEqual(source.count(real), 1)
            source = source.replace(real, fake)
        self.script.write_text(source, encoding="utf-8")
        self.spawn("dbus-daemon", "--session", "--nofork", "--nopidfile", f"--address={address}")
        self.wait(lambda: self.gdbus("org.freedesktop.DBus", "/", "org.freedesktop.DBus.GetId").returncode == 0)
        self.objects = {HCI: {ADAPTER: {"Powered": True}}}
        self.pairing, self.errors = {}, {}

    def spawn(self, *command, **env):
        process = subprocess.Popen(command, env={**self.env, **env}, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.PIPE, text=True)

        def stop():
            process.kill()
            process.communicate()
        self.addCleanup(stop)
        return process

    def wait(self, condition, seconds=10):
        deadline = time.monotonic() + seconds
        while not condition():
            self.assertLess(time.monotonic(), deadline, f"timed out. Log:\n{self.log.read_text()}")
            time.sleep(0.02)

    def gdbus(self, *args):
        destination, path, method, *rest = args
        return subprocess.run(["gdbus", "call", "--system", "-d", destination, "-o", path, "-m", method, *rest],
                              env=self.env, capture_output=True, text=True)

    def device(self, number, name="", battery=None, **properties):
        path = device_path(number)
        address = path.rpartition("dev_")[2].replace("_", ":")
        self.objects[path] = {DEVICE: {
            "Adapter": HCI, "Address": address, "Alias": name or address.replace(":", "-"),
            "Paired": False, "Trusted": False, "Connected": False, **properties}}
        if battery is not None:
            self.objects[path]["org.bluez.Battery1"] = {"Percentage": battery}
        return path

    def rfkill(self, soft=0, hard=0, kind="bluetooth"):
        switch = self.tmp / "rfkill/rfkill0"
        switch.mkdir(parents=True)
        for name, value in {"type": kind, "soft": soft, "hard": hard}.items():
            (switch / name).write_text(f"{value}\n")

    def bluez(self):
        scenario = self.tmp / "scenario.json"
        scenario.write_text(json.dumps({"objects": self.objects, "pairing": self.pairing, "errors": self.errors}))
        process = self.spawn(sys.executable, "-I", str(ROOT / "tests/fake_bluez.py"), str(scenario), str(self.log))
        self.wait(lambda: process.poll() is not None or self.gdbus(
            "org.freedesktop.DBus", "/", "org.freedesktop.DBus.GetNameOwner", "org.bluez").returncode == 0)
        return process

    def change(self, **request):
        result = self.gdbus("org.bluez", "/", "test.Control.Change", json.dumps(request))
        self.assertEqual(result.returncode, 0, result.stderr)

    def run_menu(self, *args, answer="", code=0):
        result = subprocess.run([sys.executable, "-I", str(self.script), *args],
                                env={**self.env, "ANSWER": answer}, capture_output=True, text=True, timeout=30)
        self.assertEqual((result.returncode, result.stderr), (code, ""))
        return self.lines()

    def start(self, *args, answer=""):
        return self.spawn(sys.executable, "-I", str(self.script), *args, ANSWER=answer)

    def lines(self):
        return self.log.read_text(encoding="utf-8").splitlines()

    def shown(self):
        """the state eww was last given."""
        found = [line.removeprefix("eww bluetooth=") for line in self.lines() if line.startswith("eww bluetooth=")]
        return json.loads(found[-1]) if found else None

    def state(self):
        self.run_menu("refresh")
        return self.shown()

    def row_id(self, name):
        state = self.state()
        return next(row["id"] for row in state["paired"] + state["nearby"] if row["name"] == name)

    def statuses(self):
        return [line.removeprefix("eww bt_status=") for line in self.lines() if line.startswith("eww bt_status=")]

    def asked(self):
        return [line for line in self.lines() if line.startswith("wofi|")]

    def assertNeverLogged(self, *texts):
        for line in self.lines():
            for text in texts:
                self.assertNotIn(text, line)

    # ---------------------------------------------------------------- what the popup shows

    def test_states_without_devices(self):
        with self.subTest("service not running"):
            state = self.state()
            self.assertEqual((state["status"], state["on"], state["switch"]), ("stopped", False, False))
        with self.subTest("no adapter: the service doesn't run either"):
            self.controllers.rmdir()
            self.assertEqual(self.state()["status"], "no-adapter")
        with self.subTest("running without an adapter"):
            self.objects = {}
            fake = self.bluez()
            self.assertEqual(self.state()["status"], "no-adapter")
            fake.kill()
            fake.wait()
        with self.subTest("off"):
            self.objects = {HCI: {ADAPTER: {"Powered": False}}}
            self.device(1, "Fixture", Paired=True)
            self.bluez()
            state = self.state()
            self.assertEqual((state["status"], state["switch"], state["paired"]), ("off", True, []))
        with self.subTest("blocked"):
            self.rfkill(soft=1)
            state = self.state()
            self.assertEqual((state["status"], state["switch"]), ("blocked", True))
            (self.tmp / "rfkill/rfkill0/hard").write_text("1\n")
            self.assertFalse(self.state()["switch"])

    def test_wifi_rfkill_is_not_ours(self):
        self.rfkill(soft=1, kind="wlan")
        self.objects[HCI][ADAPTER]["Powered"] = False
        self.bluez()
        self.assertEqual(self.state()["status"], "off")

    def test_device_lists(self):
        self.device(1, "Headphones", Paired=True, Connected=True, battery=80, Icon="audio-headphones")
        self.device(2, "Keyboard", Paired=True)
        self.device(3, "zebra", Icon="phone")
        self.device(4, "Apple")
        self.device(5)          # no name: the alias is the address
        self.device(6, Paired=True)
        self.objects["/org/bluez/hci1/dev_x"] = {DEVICE: {"Adapter": "/org/bluez/hci1", "Alias": "other adapter"}}
        self.bluez()
        state = self.state()
        self.assertEqual([(row["name"], row["connected"], row["battery"]) for row in state["paired"]],
                         [("00:00:00:00:00:06", False, -1), ("Headphones", True, 80), ("Keyboard", False, -1)])
        self.assertEqual([row["name"] for row in state["nearby"]], ["zebra", "Apple"])
        self.assertEqual(state["unnamed"], 1)

    def test_names_are_untrusted(self):
        hostile = "$(touch x)`y`'\";&|\n‮<b>{}\x1b[31m " + "long " * 60
        self.device(1, hostile)
        self.device(2, "‮\n\t")
        self.errors = {"Pair": ["org.bluez.Error.AuthenticationFailed", "x"]}
        self.bluez()
        state = self.state()
        self.assertEqual(state["unnamed"], 1)
        (row,) = state["nearby"]
        self.assertTrue(row["name"].startswith("$(touch x)`y`'\";&| <b>{} [31m long"), row["name"])
        self.assertTrue(row["name"].isprintable())
        self.assertLessEqual(len(row["name"]), 40)
        self.assertRegex(row["id"], r"\A[0-9a-f]{16}\Z")
        self.run_menu("pick", row["id"])
        (note,) = [line for line in self.lines() if line.startswith("notify|")]
        self.assertIn("&lt;b&gt;", note)
        self.assertNotIn("<b>", note)

    def test_backslashes_cannot_bring_markup_back(self):
        self.device(1, r"\074b\076 \x3cb", Paired=True)     # notify-send expands these in the body
        self.bluez()
        self.run_menu("pick", self.row_id(r"\074b\076 \x3cb"))
        self.assertIn(r"|--|Bluetooth connected|\\074b\\076 \\x3cb|", "\n".join(self.lines()))

    # ---------------------------------------------------------------- actions

    def test_power(self):
        self.bluez()
        self.run_menu("power", "off")
        self.run_menu("power", "off")     # a double click doesn't turn it back on
        self.assertFalse(self.shown()["on"])
        self.run_menu("power", "on")
        self.assertTrue(self.shown()["on"])
        self.assertEqual([line for line in self.lines() if line.startswith("Set")],
                         [f"Set {HCI} Powered False", f"Set {HCI} Powered True"])
        self.assertNeverLogged("rfkill")

    def test_turning_on_lifts_a_soft_block(self):
        self.rfkill(soft=1)
        self.objects[HCI][ADAPTER]["Powered"] = False
        self.bluez()
        self.run_menu("power", "on")
        self.assertIn("rfkill unblock bluetooth", self.lines())
        self.assertTrue(self.shown()["on"])

    def test_power_failure_is_explained(self):
        self.objects[HCI][ADAPTER]["Powered"] = False
        self.errors = {"Set": ["org.bluez.Error.Failed", "Blocked through rfkill"]}
        self.script.write_text(self.script.read_text().replace("POWER_SECONDS = 5", "POWER_SECONDS = 0.5"))
        self.bluez()
        self.run_menu("power", "on")
        self.assertEqual(self.statuses()[-1], "Couldn't turn Bluetooth on: it's blocked (rfkill)")

    def test_connect_and_disconnect(self):
        path = self.device(1, "Fixture", Paired=True)
        self.bluez()
        first = self.row_id("Fixture")
        self.run_menu("pick", first)
        self.assertIn(f"Connect {path}", self.lines())
        self.run_menu("pick", first)     # the second click of a double click: the row changed
        self.assertNeverLogged("Disconnect ", "Pair ", "Trusted", "RegisterAgent")
        self.run_menu("pick", self.row_id("Fixture"))
        self.assertIn(f"Disconnect {path}", self.lines())

    def test_connect_failure_is_explained(self):
        self.device(1, "Fixture", Paired=True)
        self.errors = {"Connect": ["org.bluez.Error.Failed", "br-connection-page-timeout"]}
        self.bluez()
        self.run_menu("pick", self.row_id("Fixture"))
        self.assertEqual(self.statuses()[-1], "Couldn't connect to Fixture: no answer. Is it on and nearby?")

    def test_forget(self):
        path = self.device(1, "Fixture", Paired=True)
        self.device(2, "Stranger")
        self.bluez()
        self.run_menu("forget", self.row_id("Stranger"))
        self.run_menu("forget", "0" * 16)
        self.assertNeverLogged("RemoveDevice")
        self.run_menu("forget", self.row_id("Fixture"))
        self.assertIn(f"RemoveDevice {HCI} {path}", self.lines())
        self.assertEqual(self.shown()["paired"], [])

    def test_unknown_ids_do_nothing(self):
        self.device(1, "Fixture", Paired=True)
        self.bluez()
        self.run_menu("pick", "0" * 16)
        self.assertNeverLogged("Connect ", "Pair ")
        result = subprocess.run([sys.executable, "-I", str(self.script), "pick"], env=self.env, capture_output=True)
        self.assertEqual(result.returncode, 2)

    # ---------------------------------------------------------------- pairing

    def pair(self, *steps, answer="", name="Fixture"):
        self.path = self.device(1, name)
        self.pairing = {self.path: steps}
        self.bluez()
        self.run_menu("pick", self.row_id(name), answer=answer)
        # never the default agent, and never discoverable
        self.assertNeverLogged("RequestDefaultAgent", "Discoverable", "Pairable")
        self.assertTrue([line for line in self.lines() if line.startswith("UnregisterAgent")])

    def assertPaired(self):
        lines = self.lines()
        order = [lines.index(f"{step}") for step in (
            f"Pair {self.path}", f"Set {self.path} Trusted True", f"Connect {self.path}")]
        self.assertEqual(order, sorted(order))
        self.assertTrue(self.shown()["paired"][0]["connected"])

    def assertNotPaired(self):
        self.assertNeverLogged("Trusted", "Connect ")
        self.assertEqual(self.shown()["paired"], [])

    def test_pairing_without_a_prompt(self):
        self.pair()
        self.assertPaired()
        self.assertEqual(self.asked(), [])

    def test_confirmation_needs_a_clear_yes(self):
        self.pair(["RequestConfirmation", device_path(1), 1234], answer="Yes, pair")
        self.assertPaired()
        (question,) = self.asked()
        self.assertIn("|Code 001234: does “Fixture” show the same?|No, cancel|Yes, pair|", question)
        self.assertIn("bar-popup close", self.lines())

    def test_anything_else_refuses(self):
        for number, answer in enumerate(("", "No, cancel", "yes", "1234")):
            with self.subTest(answer=answer):
                if number:
                    self.doCleanups()
                    self.setUp()
                self.pair(["RequestConfirmation", device_path(1), 1234], answer=answer)
                self.assertNotPaired()
                self.assertIn(f"answer RequestConfirmation {self.path} org.bluez.Error.Rejected", self.lines())
                self.assertEqual(self.statuses()[-1], "Didn't pair with Fixture")

    def test_authorization_is_asked_too(self):
        self.pair(["RequestAuthorization", device_path(1)], answer="")
        self.assertEqual(len(self.asked()), 1)
        self.assertNotPaired()

    def test_keyboard_code_is_shown_once(self):
        self.pair(*(["DisplayPasskey", device_path(1), 4321, typed] for typed in range(4)))
        self.assertPaired()
        notes = [line for line in self.lines() if line.startswith("notify|")]
        self.assertEqual(len(notes), 2)
        self.assertIn("Type 004321, then Enter", notes[0])
        self.assertIn("|-r|7|", notes[1])     # the result replaces it
        self.assertIn("Type 004321 on Fixture, then Enter", self.statuses())

    def test_typed_codes(self):
        for number, (method, answer, reply) in enumerate((
                ("RequestPinCode", "0000", "ok 0000"), ("RequestPasskey", "001234", "ok 1234"),
                ("RequestPinCode", "", "org.bluez.Error.Rejected"),
                ("RequestPinCode", "x" * 17, "org.bluez.Error.Rejected"),
                ("RequestPasskey", "1234567", "org.bluez.Error.Rejected"),
                ("RequestPasskey", "²", "org.bluez.Error.Rejected"))):
            with self.subTest(method=method, answer=answer):
                if number:
                    self.doCleanups()
                    self.setUp()
                self.pair([method, device_path(1)], answer=answer)
                self.assertIn(f"answer {method} {self.path} {reply}", self.lines())

    def test_requests_from_other_devices_are_refused_without_asking(self):
        stranger = device_path(9)
        methods = (["RequestConfirmation", stranger, 1], ["RequestAuthorization", stranger],
                   ["RequestPinCode", stranger], ["RequestPasskey", stranger], ["DisplayPinCode", stranger, "1"],
                   ["DisplayPasskey", stranger, 1, 0], ["AuthorizeService", stranger, "uuid"])
        self.pair(*methods, answer="Yes, pair")
        answers = [line for line in self.lines() if line.startswith("answer")]
        self.assertEqual(answers, [f"answer {m[0]} {stranger} org.bluez.Error.Rejected" for m in methods])
        self.assertEqual(self.asked(), [])
        self.assertPaired()

    def test_services_are_allowed_only_once_paired(self):
        self.pair(["paired"], ["AuthorizeService", device_path(1), "uuid"])
        self.assertPaired()
        self.doCleanups()
        self.setUp()
        self.pair(["AuthorizeService", device_path(1), "uuid"])
        self.assertNotPaired()

    def test_failed_pairing_is_explained_and_not_trusted(self):
        self.pair(["fail", "ConnectionAttemptFailed"])
        self.assertNotPaired()
        self.assertEqual(self.statuses()[-1],
                         "Couldn't pair with Fixture: no answer. Is it nearby and in pairing mode?")

    def test_paired_but_not_connected(self):
        self.errors = {"Connect": ["org.bluez.Error.NotAvailable", "x"]}
        self.pair()
        self.assertTrue(self.statuses()[-1].startswith("Paired with Fixture, but it isn't connected: "))
        self.assertIn(f"Set {self.path} Trusted True", self.lines())

    def test_killed_while_asking_closes_the_prompt(self):
        path = self.device(1, "Fixture")
        self.pairing = {path: [["RequestConfirmation", path, 1]]}
        self.bluez()
        menu = self.start("pick", self.row_id("Fixture"), answer="wait")
        self.wait(self.asked)
        self.run_menu("pick", self.row_id("Fixture"))     # one at a time
        self.assertEqual(len([line for line in self.lines() if line.startswith("Pair ")]), 1)
        menu.send_signal(signal.SIGTERM)
        _, errors = menu.communicate(timeout=10)
        self.assertEqual((menu.returncode, errors), (1, ""))
        self.assertTrue([line for line in self.lines() if line.startswith("UnregisterAgent")])
        self.assertNeverLogged("Trusted")

    # ---------------------------------------------------------------- live updates and scanning

    def scanning(self):
        self.start("open")
        self.wait(self.shown)
        self.run_menu("scan")
        self.wait(lambda: "eww bt_scanning=true" in self.lines())

    def test_popup_follows_changes_and_keeps_rows_in_place(self):
        self.device(1, "bbb")
        self.bluez()
        self.start("open")
        self.wait(self.shown)
        self.device(2, "aaa")
        self.change(add={device_path(2): self.objects[device_path(2)]})
        self.wait(lambda: len(self.shown()["nearby"]) == 2)
        self.assertEqual([row["name"] for row in self.shown()["nearby"]], ["bbb", "aaa"])
        self.change(path=HCI, interface=ADAPTER, values={"Powered": False})
        self.wait(lambda: not self.shown()["on"])

    def test_popup_notices_the_service_starting_and_stopping(self):
        self.start("open")
        self.wait(self.shown)
        self.assertEqual(self.shown()["status"], "stopped")
        fake = self.bluez()
        self.wait(lambda: self.shown()["on"])
        fake.kill()
        self.wait(lambda: self.shown()["status"] == "stopped")

    def test_opening_does_not_scan(self):
        self.bluez()
        self.start("open")
        self.wait(self.shown)
        self.assertNeverLogged("StartDiscovery")

    def test_second_click_stops_the_scan(self):
        self.bluez()
        self.scanning()
        self.run_menu("scan")
        self.wait(lambda: f"StopDiscovery {HCI}" in self.lines())
        self.wait(lambda: self.lines()[-1] == "eww bt_scanning=false")

    def test_scan_stops_when_the_popup_closes(self):
        self.bluez()
        self.scanning()
        self.popup.unlink()
        self.wait(lambda: f"StopDiscovery {HCI}" in self.lines())

    def test_scan_stops_when_killed(self):
        for number, sig in enumerate((signal.SIGTERM, signal.SIGKILL)):
            with self.subTest(signal=sig):
                if number:
                    self.doCleanups()
                    self.setUp()
                self.bluez()
                self.scanning()
                os.kill(int((self.tmp / "bluetooth-menu.pid").read_text()), sig)
                ended = f"StopDiscovery {HCI}" if sig == signal.SIGTERM else "scan ended: client gone"
                self.wait(lambda ended=ended: ended in self.lines())

    def test_scan_stops_after_a_while_and_before_pairing(self):
        self.script.write_text(self.script.read_text().replace("SCAN_SECONDS = 30", "SCAN_SECONDS = 1"))
        self.device(1, "Fixture")
        self.bluez()
        self.scanning()
        self.wait(lambda: f"StopDiscovery {HCI}" in self.lines())
        self.script.write_text(self.script.read_text().replace("SCAN_SECONDS = 1", "SCAN_SECONDS = 30"))
        self.log.write_text("")
        self.scanning()     # `open` takes over from the one that's running
        self.run_menu("pick", self.row_id("Fixture"))
        self.wait(lambda: f"StopDiscovery {HCI}" in self.lines())

    def test_scan_without_a_popup_does_nothing(self):
        self.bluez()
        self.popup.unlink()
        self.run_menu("scan")
        self.assertNeverLogged("StartDiscovery")


class PopupTests(unittest.TestCase):
    def test_parentheses_match(self):
        yuck = (ROOT / "eww/.config/eww/eww.yuck").read_text(encoding="utf-8")
        code = re.sub(r""""(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|;.*""", "", yuck)
        depth = 0
        for line in code.splitlines():
            if line.startswith("("):     # a definition starts: the one before it has to be complete
                self.assertEqual(depth, 0, line)
            depth += line.count("(") - line.count(")")
        self.assertEqual(depth, 0)

    def test_popup_is_wired_up(self):
        yuck = (ROOT / "eww/.config/eww/eww.yuck").read_text(encoding="utf-8")
        popup = yuck[yuck.index("(defwindow popup-bluetooth"):yuck.index("(defvar audio ")]
        self.assertIn(':width "360px"', popup)
        bar_popup = (ROOT / "bin/.local/bin/bar-popup").read_text(encoding="utf-8")
        self.assertRegex(bar_popup, r"POPUPS=\([^)]*\bbluetooth\b")
        self.assertIn("[bluetooth]=360", bar_popup)
        clicks = re.findall(r':onclick "([^"]*)"', popup)
        self.assertEqual(len(clicks), popup.count(":onclick"))
        for click in clicks:
            with self.subTest(click=click):
                self.assertTrue(click.endswith(" &"))
                # only ids and on/off reach the shell: never a name
                self.assertLessEqual(set(re.findall(r"\$\{([^}]*)\}", click)),
                                     {"d.id", "bluetooth.on ? 'off' : 'on'"})


if __name__ == "__main__":
    unittest.main()
