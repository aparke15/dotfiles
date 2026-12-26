"""Offline regression fixtures for the desktop scripts and config checker."""

import http.server
import json
import os
import pty
import re
import runpy
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import check

BIN = check.ROOT / "bin/.local/bin"


class IsolatedTest(unittest.TestCase):
    def setUp(self):
        scratch = self.enterContext(tempfile.TemporaryDirectory(prefix=".dotfiles-test-", dir=check.ROOT))
        self.tmp = Path(scratch)
        self.env = {
            "HOME": str(self.tmp / "home"),
            "XDG_CACHE_HOME": str(self.tmp / "cache"),
            "XDG_STATE_HOME": str(self.tmp / "state"),
            "HYPRLAND_INSTANCE_SIGNATURE": "fixture-instance",
        }
        Path(self.env["HOME"]).mkdir()

    def load(self, name):
        with patch.dict(os.environ, self.env, clear=True):
            script = runpy.run_path(str(BIN / name))
        # runpy returns a copy. Patch the namespace the functions actually use.
        return script["main"].__globals__


class BarMenuTest(IsolatedTest):
    def setUp(self):
        super().setUp()
        self.bar_menu = self.load("bar-menu")
        conf = Path(self.env["HOME"]) / ".config/waybar"
        conf.mkdir(parents=True)
        self.layout = {
            "bar": {"position": "top", "height": 34},
            "small_max_width": 2200,
            "sections": {"left": ["workspaces", "media"], "center": ["title"], "right": ["clock"]},
            "hidden": {"small": ["media"], "large": ["title"]},
        }
        (conf / "layouts.json").write_text(json.dumps(self.layout), encoding="utf-8")
        (conf / "modules.jsonc").write_text("{}", encoding="utf-8")

    def build(self, monitors):
        result = subprocess.CompletedProcess([], 0, stdout=json.dumps(monitors))
        with patch.dict(self.bar_menu, run=Mock(return_value=result)):
            self.bar_menu["build"]()
            self.bar_menu["run"].assert_called_once_with("hyprctl", "monitors", "-j")
        return check.read_json(Path(self.bar_menu["OUT"]))

    def test_small_and_large_bars_use_logical_width_and_profile_visibility(self):
        small, large = self.build([
            {"name": "eDP-1", "width": 2560, "scale": 1.25},
            {"name": "DP-5", "width": 2560, "scale": 1},
            {"name": "DP-6", "width": 2200, "scale": 1},
        ])
        self.assertEqual(small, {
            **self.layout["bar"], "output": ["eDP-1"], "include": [self.bar_menu["MODULES"]],
            "modules-left": ["workspaces"], "modules-center": ["title"], "modules-right": ["clock"],
        })
        self.assertEqual(large, {
            **self.layout["bar"], "output": ["!eDP-1", "*"], "include": [self.bar_menu["MODULES"]],
            "modules-left": ["workspaces", "media"], "modules-center": [], "modules-right": ["clock"],
        })

    def test_large_fallback_without_small_outputs(self):
        (large,) = self.build([])
        self.assertEqual(large["output"], ["*"])
        self.assertEqual(large["modules-left"], ["workspaces", "media"])

    def test_strip_jsonc_comments_and_trailing_commas(self):
        source = r'''
        // line comment
        {"links": ["https://example.com", "escaped \"/* literal */",], /* block */ }
        '''
        self.assertEqual(json.loads(self.bar_menu["strip_jsonc"](source)), {
            "links": ["https://example.com", 'escaped "/* literal */'],
        })

    def test_strip_jsonc_keeps_commas_inside_strings(self):
        source = '{"on-click": "echo ,} ,]",}'
        self.assertEqual(json.loads(self.bar_menu["strip_jsonc"](source)), {"on-click": "echo ,} ,]"})

    def test_strip_jsonc_rejects_unterminated_block_comment(self):
        command = """
import runpy, sys
strip_jsonc = runpy.run_path(sys.argv[1])["strip_jsonc"]
try:
    strip_jsonc('{"a": 1 /* unfinished')
except ValueError:
    sys.exit(0)
sys.exit(1)
"""
        try:
            result = subprocess.run([sys.executable, "-IB", "-c", command, BIN / "bar-menu"],
                                    env=self.env, timeout=2, capture_output=True, check=False)
        except subprocess.TimeoutExpired:
            raise self.failureException("strip_jsonc did not return for an unterminated block comment") from None
        self.assertEqual(result.returncode, 0, result.stderr.decode())


class ConfigTest(unittest.TestCase):
    def test_jsonc_preserves_string_contents_and_line_positions(self):
        source = '{"on-click": "echo ,} ,] /* literal */ // literal", /* comment\n */ "rows": [1,],}'
        cleaned = check.strip_jsonc(source)
        self.assertEqual(len(cleaned), len(source))
        self.assertEqual(cleaned.index("\n"), source.index("\n"))
        self.assertEqual(json.loads(cleaned), {
            "on-click": "echo ,} ,] /* literal */ // literal", "rows": [1],
        })

    def test_jsonc_does_not_repair_invalid_tokens(self):
        for source in ('{"a": 1 /* unfinished', '[1/* comment */2]', '[,]', '[1,,]', '{"a":,}'):
            with self.subTest(source=source), self.assertRaises(json.JSONDecodeError):
                json.loads(check.strip_jsonc(source))


class SessionTest(IsolatedTest):
    def setUp(self):
        super().setUp()
        self.session = self.load("session")
        self.snapshot = Path(self.env["XDG_STATE_HOME"]) / "session/fixture-instance.json"

    def client(self, pid, app, **data):
        return {"pid": pid, "class": app, "mapped": True, "workspace": {"name": "2"}, **data}

    def save(self, clients, commands):
        replies = {
            "clients": clients,
            "monitors": [{"activeWorkspace": {"name": "2"}, "focused": True},
                         {"activeWorkspace": {"name": "1"}, "focused": False}],
            "workspaces": [{"name": "2", "monitor": "eDP-1"}, {"name": "1", "monitor": "DP-5"}],
        }
        with patch.dict(os.environ, self.env, clear=True), patch.dict(
            self.session, hypr=replies.__getitem__, cmdline=commands.__getitem__,
            child_cwd=lambda _pid: self.env["HOME"],
        ), patch("shutil.which", side_effect=lambda exe: f"/mock/{exe}"):
            return self.session["save"](quiet=True)

    def test_save_keeps_regular_windows_and_excludes_one_off_windows(self):
        clients = [
            self.client(1, "", initialClass="brave-browser", title="Browser"),
            self.client(2, "kitty", title="Terminal", floating=True, at=[4, 8], size=[300, 200]),
            self.client(3, "sys-update"),
            self.client(4, "kitty"),
            self.client(5, "brave-browser", mapped=False),
        ]
        commands = {1: ["/usr/bin/brave-browser", "https://example.com"],
                    2: ["/usr/bin/kitty"], 4: ["/usr/bin/kitty", "--class=work-once"]}
        self.assertEqual(Path(self.save(clients, commands)), self.snapshot)
        data = check.read_json(self.snapshot)
        self.assertEqual(data["active"], ["1", "2"])
        self.assertEqual(data["monitors"], {"1": "DP-5", "2": "eDP-1"})
        self.assertEqual(data["windows"], [
            {"pid": 1, "class": "brave-browser", "cmd": ["brave-browser"], "title": "Browser",
             "workspace": "2", "floating": False, "at": None, "size": None},
            {"pid": 2, "class": "kitty", "cmd": ["kitty", "--directory", self.env["HOME"]],
             "title": "Terminal", "workspace": "2", "floating": True, "at": [4, 8], "size": [300, 200]},
        ])

    def test_no_restorable_windows_preserves_existing_snapshot(self):
        self.snapshot.parent.mkdir(parents=True)
        self.snapshot.write_text("previous snapshot", encoding="utf-8")
        self.assertIsNone(self.save([self.client(3, "sys-update")], {}))
        self.assertEqual(self.snapshot.read_text(encoding="utf-8"), "previous snapshot")

    def test_excludes_taskbar_options_window(self):
        self.save([self.client(1, "dev.dotfiles.TaskbarOptions")],
                  {1: ["/usr/bin/python3", "bar-menu", "settings"]})
        self.assertFalse(self.snapshot.exists(), "Taskbar Options must not be restored as bare python3")


class SysUpdateCase(IsolatedTest):
    def setUp(self):
        super().setUp()
        self.bash = shutil.which("bash")
        self.commands = self.tmp / "bin"
        self.commands.mkdir()
        self.env["PATH"] = str(self.commands)
        for name in ("date", "env", "grep", "mkdir", "sed", "tail"):
            (self.commands / name).symlink_to(shutil.which(name))
        self.mock_command("Hyprland", '''
if [[ "$1" == --version-json ]]; then
    printf '%s\n' '{"version":"fixture"}'
else
    printf '%s\n' "$VERIFIER_OUTPUT" >&2
    exit "$VERIFIER_STATUS"
fi
''')
        self.mock_command("jq", "printf '%s\\n' fixture\n")
        self.mock_command("hypridle", 'printf \'%s\\n\' "$VERIFIER_OUTPUT" >&2\nexit "$VERIFIER_STATUS"\n')
        self.mock_command("timeout", '''
while [[ "${1:-}" == -* ]]; do
    [[ "$1" == -k ]] && shift
    shift
done
shift
exec "$@"
''')

    def mock_command(self, name, body):
        path = self.commands / name
        path.write_text(f"#!{self.bash}\n{body}", encoding="utf-8")
        path.chmod(0o700)


class SysUpdateTest(SysUpdateCase):
    def verify(self, function, output, status):
        # Load via watchlist so the real CLI never starts an update or system checks.
        script = 'source "$1" watchlist >/dev/null || exit\n"$2"\nexit "$((FAILS > 0))"'
        return subprocess.run(
            [self.bash, "--noprofile", "--norc", "-c", script, "fixture", BIN / "sys-update", function],
            env=dict(self.env, VERIFIER_OUTPUT=output, VERIFIER_STATUS=str(status)),
            capture_output=True, text=True, timeout=5, check=False,
        )

    def test_hyprland_success(self):
        result = self.verify("check_hypr_config", "Config parsing result:\nconfig ok", 0)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("is valid", result.stdout)

    def test_hyprland_nonzero_without_result_banner(self):
        result = self.verify("check_hypr_config", "could not initialize verifier", 1)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL", result.stdout)

    def test_hypridle_config_error(self):
        result = self.verify("check_idle_config", "Config error: bad option", 0)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("bad option", result.stdout)

    def test_hypridle_nonzero_without_config_error(self):
        result = self.verify("check_idle_config", "could not initialize verifier", 1)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL", result.stdout)

    def test_pacnew_hint_falls_back_to_vimdiff(self):
        self.mock_command("pacdiff", "printf '%s\\n' /etc/pacman.conf.pacnew\n")
        result = self.verify("check_pacnew", "", 0)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("sudo DIFFPROG=vimdiff pacdiff", result.stdout)

    def test_pacnew_hint_prefers_nvim_when_available(self):
        self.mock_command("pacdiff", "printf '%s\\n' /etc/pacman.conf.pacnew\n")
        self.mock_command("nvim", "exit 0\n")
        result = self.verify("check_pacnew", "", 0)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("sudo DIFFPROG='nvim -d' pacdiff", result.stdout)

    def check_audio(self, sink, volume="Volume: 0.90", status=0):
        self.mock_command("wpctl", f"""
[[ "$2" == @DEFAULT_AUDIO_SINK@ ]] || exit 9
case "$1" in
    inspect) echo '  * node.name = "{sink}"'; exit {status} ;;
    get-volume) echo '{volume}' ;;
esac
""")
        return self.verify("check_audio", "", 0)

    def test_audio_output_available(self):
        result = self.check_audio("alsa_output.fixture")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("audio output available", result.stdout)

    def test_muted_audio_output_only_warns(self):
        result = self.check_audio("alsa_output.fixture", "Volume: 0.90 [MUTED]")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("muted", result.stdout)
        self.assertNotIn("audio output available", result.stdout)

    def test_dummy_or_missing_audio_output_fails(self):
        for sink, status, message in (("auto_null", 0, "dummy sink"), ("", 1, "no default audio output")):
            with self.subTest(sink=sink):
                result = self.check_audio(sink, status=status)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(message, result.stdout)


class VolumeCtlTest(SysUpdateCase):
    """volume-ctl against a fake wpctl that keeps "<percent> <muted>" per device in a file."""

    def setUp(self):
        super().setUp()
        self.notified = self.tmp / "notified"
        self.env.update(STATE=str(self.tmp), NOTIFIED=str(self.notified))
        self.mock_command("wpctl", r"""
cmd=$1; shift
limit=999
[[ "$1" == -l ]] && { limit=100; shift 2; }
file="$STATE/$1"
[[ -f "$file" ]] || exit 1
read -r vol muted < "$file"
case "$cmd" in
    get-volume)
        printf 'Volume: %d.%02d' $((vol / 100)) $((vol % 100))
        ((muted)) && printf ' [MUTED]'
        echo; exit 0 ;;
    set-mute) [[ "$2" == toggle ]] && muted=$((1 - muted)) || muted=$2 ;;
    set-volume)
        [[ "$2" == *+ ]] && vol=$((vol + ${2%\%+})) || vol=$((vol - ${2%\%-}))
        ((vol > limit)) && vol=$limit
        ((vol < 0)) && vol=0 ;;
esac
echo "$vol $muted" > "$file"
""")
        self.mock_command("notify-send", 'printf \'%s\\n\' "$*" > "$NOTIFIED"\n')

    def volume_ctl(self, command, before, device="SINK"):
        state = self.tmp / f"@DEFAULT_AUDIO_{device}@"
        state.write_text(before + "\n", encoding="utf-8")
        result = subprocess.run([self.bash, "--noprofile", "--norc", BIN / "volume-ctl", command],
                                env=self.env, capture_output=True, text=True, timeout=5, check=False)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        notification = self.notified.read_text(encoding="utf-8")
        self.assertIn("string:x-canonical-private-synchronous:volume", notification)
        return state.read_text(encoding="utf-8").strip(), notification

    def test_output_changes_and_notification(self):
        for command, before, after, title, value in (
            ("up", "40 1", "45 0", "Volume 45%", 45),
            ("up", "98 0", "100 0", "Volume 100%", 100),
            ("down", "8 0", "3 0", "Volume 3%", 3),
            ("down", "50 1", "45 1", "Muted (45%)", 45),
            ("mute", "90 0", "90 1", "Muted (90%)", 90),
            ("mute", "90 1", "90 0", "Volume 90%", 90),
        ):
            with self.subTest(command=command, before=before):
                state, notification = self.volume_ctl(command, before)
                self.assertEqual(state, after)
                self.assertIn(title, notification)
                self.assertIn(f"int:value:{value} ", notification)

    def test_microphone_mute(self):
        for before, after, title in (("100 0", "100 1", "Microphone muted"), ("100 1", "100 0", "Microphone on")):
            with self.subTest(before=before):
                state, notification = self.volume_ctl("mic-mute", before, "SOURCE")
                self.assertEqual(state, after)
                self.assertIn(title, notification)

    def test_missing_device_is_reported(self):
        result = subprocess.run([self.bash, "--noprofile", "--norc", BIN / "volume-ctl", "up"],
                                env=self.env, capture_output=True, text=True, timeout=5, check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("no audio device", self.notified.read_text(encoding="utf-8"))

    def test_keys_and_bar_use_volume_ctl(self):
        hypr = (check.ROOT / "hypr/.config/hypr/hyprland.lua").read_text(encoding="utf-8")
        modules = (check.ROOT / "waybar/.config/waybar/modules.jsonc").read_text(encoding="utf-8")
        bar = json.loads(check.strip_jsonc(modules))["pulseaudio"]
        for key, event, command in (
            ("XF86AudioRaiseVolume", "on-scroll-up", "up"), ("XF86AudioLowerVolume", "on-scroll-down", "down"),
            ("XF86AudioMute", "on-click-right", "mute"), ("XF86AudioMicMute", "on-click-middle", "mic-mute"),
        ):
            with self.subTest(command=command):
                self.assertRegex(hypr, rf'"{key}", +exec\("~/.local/bin/volume-ctl {command}"\)')
                self.assertEqual(bar[event], f"~/.local/bin/volume-ctl {command}")


class SessionPathTest(SysUpdateCase):
    def check(self, tools):
        self.mock_command("mise", "exit 0\n")
        tool_dir = self.tmp / "shims"
        tool_dir.mkdir()
        for tool in tools:
            (tool_dir / tool).write_text("#!/bin/sh\n", encoding="utf-8")
            (tool_dir / tool).chmod(0o700)
        self.mock_command("systemctl", f"printf '%s\\n' LANG=C 'PATH={tool_dir}'\n")
        return subprocess.run(
            [self.bash, "--noprofile", "--norc", "-c",
             'source "$1" watchlist >/dev/null || exit\ncheck_session_path', "fixture", BIN / "sys-update"],
            env=self.env, capture_output=True, text=True, timeout=5, check=False).stdout

    def test_tools_on_the_session_path(self):
        self.assertIn("node and pnpm on the session PATH", self.check(["node", "pnpm"]))

    def test_names_the_missing_tool(self):
        self.assertIn("not on the session PATH: pnpm ", self.check(["node"]))


class GreetdConfigTest(SysUpdateCase):
    def check(self, text):
        config = self.tmp / "greetd.toml"
        config.write_text(text, encoding="utf-8")
        (self.commands / "python3").symlink_to(sys.executable)
        self.mock_command("tuigreet", "")
        self.mock_command("installed", "")
        script = 'source "$1" watchlist >/dev/null || exit\nGREETD_CONF="$2"\ncheck_greetd_config'
        return subprocess.run(
            [self.bash, "--noprofile", "--norc", "-c", script, "fixture", BIN / "sys-update", config],
            env=self.env, capture_output=True, text=True, timeout=5, check=False).stdout

    def test_installed_command(self):
        self.assertIn("its commands are installed",
                      self.check('[default_session]\ncommand = "tuigreet --time --cmd \'installed -x\'"'))

    def test_missing_command(self):
        self.assertIn("not installed: missing",
                      self.check('[default_session]\ncommand = "tuigreet --cmd missing"'))


class SnapshotTest(SysUpdateCase):
    """System snapshots, with every storage command mocked. sudo only runs its arguments."""

    GIB = 1024**3

    def setUp(self):
        super().setUp()
        for name in ("awk", "basename", "cat", "cmp", "diff", "flock", "mktemp", "rm", "sort", "tee", "ln"):
            (self.commands / name).symlink_to(shutil.which(name))
        self.state = Path(self.env["XDG_STATE_HOME"]) / "sys-update"
        self.notes = self.state / "last-snapshot.txt"
        self.mapper = self.tmp / "mapper"
        self.mapper.mkdir()
        self.calls = self.tmp / "calls"
        self.calls.touch()
        self.snapshots = self.tmp / "snapshots"
        self.snapshots.touch()
        self.free(20 * self.GIB)
        self.env.update(CALLS=str(self.calls), SNAPSHOTS=str(self.snapshots),
                        FREE=str(self.tmp / "free"), PACKAGES=str(self.tmp / "packages"))
        (self.tmp / "packages").write_text("mesa 1-1\n", encoding="utf-8")

        log = 'printf \'%s %s\\n\' "${0##*/}" "$*" >> "$CALLS"\n'
        self.mock_command("sudo", '[[ "$1" == -n ]] && shift\nexec "$@"\n')
        self.mock_command("findmnt", 'case "$*" in *" /boot") echo /dev/nvme0n1p2 ;; '
                                     '*) echo /dev/mapper/volgroup0-lv_root ;; esac\n')
        self.mock_command("lsblk", "echo '/dev/mapper/volgroup0 LVM2_member'\necho '/dev/nvme0n1p3 crypto_LUKS'\n")
        self.mock_command("lvs", 'if [[ "$*" == *snap_percent* ]]; then cat "$SNAPSHOTS"; '
                                 "else echo '  volgroup0|lv_root'; fi\n")
        self.mock_command("vgs", 'echo "  $(<"$FREE")"\n')
        self.mock_command("lvcreate", log)
        self.mock_command("lvremove", log)
        self.mock_command("boot-backup", log)
        self.mock_command("pacman", 'cat "$PACKAGES"\n')
        self.mock_command("pacman-conf", "echo /nonexistent\n")
        self.mock_command("paru", log + 'echo "mesa 2-1" > "$PACKAGES"\n')

    def free(self, size):
        (self.tmp / "free").write_text(str(size), encoding="utf-8")

    def existing(self, name, used="5.00", attr="swi-a-s---", created=1000):
        with self.snapshots.open("a", encoding="utf-8") as rows:
            rows.write(f"  volgroup0|{name}|lv_root|{used}|{attr}|{created}\n")
        (self.mapper / f"volgroup0-{name}-cow").touch()

    def sys_update(self, code, stdin=""):
        setup = ('source "$1" watchlist >/dev/null || exit\n'
                 'BOOT_BACKUP="$2/bin/boot-backup" DM_DIR="$2/mapper" TIMESHIFT_CONF="$2/timeshift.json"\n'
                 "boot_time() { echo 2000; }\n")
        result = subprocess.run(
            [self.bash, "--noprofile", "--norc", "-c", setup + code, "fixture", BIN / "sys-update", self.tmp],
            env=self.env, input=stdin, capture_output=True, text=True, timeout=5, check=False,
        )
        self.assertEqual(result.stderr.replace("[y/N]", "").strip(), "")
        return result

    def called(self):
        return self.calls.read_text(encoding="utf-8").splitlines()

    def test_update_backs_up_boot_then_snapshots_then_installs(self):
        result = self.sys_update("do_update")
        self.assertEqual(result.returncode, 0, result.stdout)
        boot, create, paru = self.called()
        self.assertEqual(boot.split(), ["boot-backup"])
        self.assertRegex(create, r"^lvcreate --yes --snapshot --size 10g --name snap_pre_\d{8}_\d{4} volgroup0/lv_root$")
        self.assertEqual(paru, "paru -Syu")

    def test_notes_restore_boot_from_inside_the_snapshot_before_merging(self):
        self.assertEqual(self.sys_update("take_snapshot").returncode, 0)
        name = self.called()[1].split()[6]
        notes = self.notes.read_text(encoding="utf-8")
        rsync = "rsync -aHAXx --delete --exclude=/lost+found"
        self.assertIn(f"""
  sudo mount -o ro /dev/volgroup0/{name} /mnt
  sudo {rsync} /mnt/var/backups/boot-pre-update/ /boot/
  sudo umount /mnt
  sudo lvconvert --merge volgroup0/{name}
  sudo reboot
""", notes)
        self.assertIn(f"""
  cryptsetup open /dev/nvme0n1p3 cryptlvm
  vgchange -ay volgroup0
  mkdir -p /mnt/snap /mnt/boot
  mount -o ro /dev/volgroup0/{name} /mnt/snap
  mount /dev/nvme0n1p2 /mnt/boot
  {rsync} /mnt/snap/var/backups/boot-pre-update/ /mnt/boot/
  umount /mnt/snap /mnt/boot
  lvconvert --merge volgroup0/{name} """, notes)

    def test_notes_say_when_boot_was_not_backed_up(self):
        self.mock_command("boot-backup", "echo 'boot-backup: /boot is not mounted' >&2\nexit 1\n")
        result = self.sys_update("take_snapshot")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("/boot is not mounted", result.stdout)
        notes = self.notes.read_text(encoding="utf-8")
        self.assertIn("/boot was NOT backed up", notes)
        self.assertNotIn("rsync", notes)
        self.assertIn("pacman -S $(cat /usr/lib/modules/*/pkgbase)", notes)

    def test_low_free_space_warns_and_still_updates(self):
        for size in (0, 15 * self.GIB - 1):
            with self.subTest(free=size):
                self.free(size)
                self.calls.write_text("", encoding="utf-8")
                result = self.sys_update("do_update")
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertIn("a snapshot needs 15G", result.stdout)
                self.assertIn("Making room for snapshots", result.stdout)
                self.assertEqual([call.split()[0] for call in self.called()], ["boot-backup", "paru"])
                notes = self.notes.read_text(encoding="utf-8")
                self.assertIn("No system snapshot was taken", notes)
                self.assertNotIn("lvconvert", notes)

    def test_exactly_enough_free_space_takes_a_snapshot(self):
        self.free(15 * self.GIB)
        self.assertEqual(self.sys_update("take_snapshot").returncode, 0)

    def test_failures_never_stop_the_update(self):
        for command in ("findmnt", "lvs", "vgs", "lvcreate", "sudo"):
            with self.subTest(command=command):
                original = (self.commands / command).read_text(encoding="utf-8")
                self.mock_command(command, "echo broken >&2\nexit 5\n")
                self.calls.write_text("", encoding="utf-8")
                result = self.sys_update("do_update")
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertIn("no system snapshot", result.stdout)
                self.assertIn("paru -Syu", self.called())
                (self.commands / command).write_text(original, encoding="utf-8")

    def test_falls_back_to_timeshift_only_when_configured_for_rsync(self):
        self.free(0)
        (self.commands / "jq").unlink()
        jq = shutil.which("jq")
        if not jq:
            self.skipTest("jq is unavailable")
        (self.commands / "jq").symlink_to(jq)
        self.mock_command("timeshift", 'echo timeshift >> "$CALLS"\n'
                                       "echo \"Tagged snapshot '2026-01-02_03-04-05': ondemand\"\n")
        for config, used in (({"backup_device_uuid": "", "btrfs_mode": "false"}, False),
                             ({"backup_device_uuid": "abc", "btrfs_mode": "true"}, False),
                             ({"backup_device_uuid": "abc", "btrfs_mode": "false"}, True)):
            with self.subTest(config=config):
                (self.tmp / "timeshift.json").write_text(json.dumps(config), encoding="utf-8")
                result = self.sys_update("take_snapshot")
                self.assertEqual(result.returncode, 0 if used else 1, result.stdout)
                self.assertEqual("timeshift" in self.called(), used)
        self.assertIn("timeshift --restore --snapshot '2026-01-02_03-04-05'",
                      self.notes.read_text(encoding="utf-8"))

    def test_keeps_existing_snapshots_at_the_limit(self):
        self.existing("snap_pre_20260101_0000")
        self.existing("snap_pre_20260102_0000")
        result = self.sys_update("take_snapshot")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("sys-update snapshot clean", result.stdout)
        self.assertEqual([call.split()[0] for call in self.called()], ["boot-backup"])

    def test_update_without_changes_drops_its_snapshot(self):
        self.mock_command("paru", "exit 0\n")
        self.assertEqual(self.sys_update("do_update").returncode, 0)
        create, remove = self.called()[1:]
        self.assertEqual(remove, f"lvremove --yes volgroup0/{create.split()[6]}")
        self.assertFalse(self.notes.exists())

    def test_failed_update_keeps_its_snapshot_and_prints_the_rollback(self):
        self.mock_command("paru", "exit 1\n")
        (self.mapper / "volgroup0-snap_pre_20260101_0000-cow").touch()
        result = self.sys_update("do_update")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("lvremove", self.calls.read_text(encoding="utf-8"))
        self.assertIn("sudo lvconvert --merge volgroup0/snap_pre_", result.stdout)

    def test_post_check_warns_when_a_snapshot_is_filling_up(self):
        # No hyprctl here: the snapshot check has to work outside a healthy session too.
        for used, attr, expected in (("69.99", "swi-a-s---", "ok    LVM snapshot"),
                                     ("70.01", "swi-a-s---", "70.01% full: at 100%"),
                                     ("100.00", "swi-I-s---", "no longer valid")):
            with self.subTest(used=used):
                self.snapshots.write_text("", encoding="utf-8")
                self.existing("snap_pre_20260101_0000", used, attr)
                result = self.sys_update("uname() { echo fixture; }\nhyprctl() { return 1; }\npost_check\n"
                                         'exit "$WARNS"')
                self.assertIn(expected, result.stdout)
                self.assertEqual(result.returncode, int(not expected.startswith("ok")), result.stdout)

    def test_check_without_snapshots_never_asks_for_root(self):
        self.mock_command("sudo", 'echo sudo >> "$CALLS"\n')
        self.assertEqual(self.sys_update("check_snapshots").stdout, "")
        self.assertEqual(self.called(), [])

    def test_healthy_boot_marks_older_snapshots_removable(self):
        self.existing("snap_pre_20260101_0000", created=1999)
        self.existing("snap_pre_20260102_0000", created=2001)
        healthy = self.sys_update("check_snapshots; note_verified_boot").stdout
        self.assertIn("snapshot snap_pre_20260101_0000 can go", healthy)
        self.assertNotIn("snapshot snap_pre_20260102_0000 can go", healthy)

        result = self.sys_update("clean_snapshots", stdin="n\n")
        self.assertEqual(self.called(), [], result.stdout)
        result = self.sys_update("clean_snapshots", stdin="y\n")
        self.assertEqual(self.called(), ["lvremove --yes volgroup0/snap_pre_20260101_0000"], result.stdout)
        self.assertIn("snap_pre_20260102_0000: keeping it", result.stdout)

    def test_unhealthy_check_withdraws_the_verification(self):
        self.existing("snap_pre_20260101_0000")
        self.sys_update("note_verified_boot")
        self.sys_update("FAILS=1; note_verified_boot")
        self.assertIn("nothing to remove", self.sys_update("clean_snapshots", stdin="y\n").stdout)
        self.assertEqual(self.called(), [])
        self.sys_update("clean_snapshots --force", stdin="y\n")
        self.assertEqual(self.called(), ["lvremove --yes volgroup0/snap_pre_20260101_0000"])

    def test_clean_only_touches_our_own_snapshots_of_root(self):
        self.existing("backup_by_hand")
        self.existing("snap_pre_20260101_0000", attr="Swi-a-s---")  # being merged back
        with self.snapshots.open("a", encoding="utf-8") as rows:
            rows.write("  volgroup0|snap_pre_20260102_0000|lv_home|5.00|swi-a-s---|1000\n")
            rows.write("  volgroup0|lv_root|||owi-aos---|1000\n")
        self.sys_update("clean_snapshots --force", stdin="y\n")
        self.assertEqual(self.called(), [])


class BootBackupTest(IsolatedTest):
    def setUp(self):
        super().setUp()
        commands = self.tmp / "bin"
        commands.mkdir()
        # rsync may not be installed, and the real one needs root for -X. Copy with cp instead.
        (commands / "rsync").write_text('#!/bin/sh\nwhile [ $# -gt 2 ]; do shift; done\n'
                                        '[ -z "$RSYNC_FAILS" ] || exit 23\nexec cp -a "$1." "$2"\n', encoding="utf-8")
        # the real one flushes the whole disk, which can take longer than the timeout in CI
        (commands / "sync").write_text("#!/bin/sh\n", encoding="utf-8")
        # --mountpoint asks if it's mounted, --tab-file if fstab has it.
        (commands / "findmnt").write_text('#!/bin/sh\ncase "$*" in *--mountpoint*) [ -z "$UNMOUNTED" ] ;; esac\n',
                                          encoding="utf-8")
        for command in commands.iterdir():
            command.chmod(0o700)
        self.env["PATH"] = f"{commands}:{os.environ['PATH']}"
        self.root = self.tmp / "root"
        self.boot = self.root / "boot"
        self.backup = self.root / "var/backups/boot-pre-update"
        modules = self.root / "usr/lib/modules/1.0"
        modules.mkdir(parents=True)
        (modules / "pkgbase").write_text("linux\n", encoding="utf-8")
        (modules / "vmlinuz").write_text("old", encoding="utf-8")
        self.boot.mkdir()
        self.write_boot("old")

    def write_boot(self, text):
        for name in ("vmlinuz-linux", "initramfs-linux.img"):
            (self.boot / name).write_text(text, encoding="utf-8")

    def run_backup(self, **env):
        return subprocess.run([check.ROOT / "system/usr/local/bin/boot-backup", self.root],
                              env={**self.env, **env}, capture_output=True, text=True, timeout=5, check=False)

    def test_replaces_the_previous_backup(self):
        (self.boot / "stale").touch()
        self.assertEqual(self.run_backup().returncode, 0)
        (self.boot / "stale").unlink()
        self.write_boot("new")
        result = self.run_backup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual({path.name: path.read_text(encoding="utf-8") for path in self.backup.iterdir()},
                         {"vmlinuz-linux": "new", "initramfs-linux.img": "new"})
        self.assertEqual([path.name for path in self.backup.parent.iterdir()], ["boot-pre-update"])

    def test_bad_source_keeps_the_previous_backup(self):
        self.assertEqual(self.run_backup().returncode, 0)
        self.write_boot("new")
        cases = {"isn't mounted": {"UNMOUNTED": "1"}, "rsync failed": {"RSYNC_FAILS": "1"},
                 "vmlinuz-linux is missing": {}}
        for message, env in cases.items():
            if not env:
                (self.boot / "vmlinuz-linux").unlink()  # what 60-mkinitcpio-remove.hook does
            with self.subTest(message=message):
                result = self.run_backup(**env)
                self.assertEqual(result.returncode, 1)
                self.assertIn(message, result.stderr)
                self.assertEqual((self.backup / "vmlinuz-linux").read_text(encoding="utf-8"), "old")
                self.assertEqual([path.name for path in self.backup.parent.iterdir()], ["boot-pre-update"])

    def test_hook_runs_before_mkinitcpio_deletes_the_old_kernel(self):
        hooks = [path.name for path in (check.ROOT / "system/etc/pacman.d/hooks").glob("*boot-backup.hook")]
        self.assertEqual(sorted([*hooks, "60-mkinitcpio-remove.hook"])[0], hooks[0])
        text = (check.ROOT / "system/etc/pacman.d/hooks" / hooks[0]).read_text(encoding="utf-8")
        self.assertIn("\nWhen = PreTransaction\n", text)
        self.assertNotIn("\nAbortOnFail", text)
        self.assertTrue(os.access(check.ROOT / "system/usr/local/bin/boot-backup", os.X_OK))


WPA2 = ("WPA2", "(none)", "pair_ccmp group_ccmp psk")
WPA3 = ("WPA3", "(none)", "pair_ccmp group_ccmp sae")
TRANSITION = ("WPA2 WPA3", "(none)", "pair_ccmp group_ccmp psk sae")
ENTERPRISE = ("WPA2 802.1X", "(none)", "pair_ccmp group_ccmp 802.1X")
OPEN = ("", "(none)", "(none)")
OWE = ("OWE", "(none)", "pair_ccmp group_ccmp owe")
OWE_TM = ("OWE-TM", "(none)", "owe")


class WifiMenuTest(IsolatedTest):
    """A stand-in nmcli answers with the same text as NetworkManager 1.58 and logs its calls."""

    def setUp(self):
        super().setUp()
        commands = self.tmp / "bin"
        commands.mkdir()
        self.calls = self.tmp / "calls"
        self.data = self.tmp / "nmcli.json"
        (commands / "nmcli").write_text(f"#!{sys.executable} -I\n" + '''
import json, os, sys
args = sys.argv[1:]
with open(os.environ["CALLS"], "a") as f:
    print(*args, file=f)
data = json.load(open(os.environ["NMCLI_DATA"]))
profiles = data["profiles"]
if args[:2] == ["radio", "wifi"]:
    print("enabled")
elif "list" in args:
    def escape(text):
        return text.replace("\\\\", "\\\\\\\\").replace(":", "\\\\:")
    for row in data["aps"]:
        values = {"SSID": escape(bytes.fromhex(row["SSID-HEX"]).decode()), **row}
        print(":".join(values[name] for name in args[args.index("-f") + 1].split(",")))
elif args[-2:] == ["connection", "show"]:
    print("11111111-1111-4111-8111-111111111111:802-3-ethernet")
    for uid in [*profiles, *data["deleted"]]:
        print(f"{uid}:802-11-wireless")
elif "show" in args:
    for uid in args[args.index("show") + 2::2]:
        if uid not in profiles:
            sys.exit(f"Error: {uid} - no such connection profile.")
        print("connection.uuid:" + uid, *(f"{k}:{v}" for k, v in profiles[uid].items()), "", sep="\\n")
elif "up" in args:
    sys.exit(0 if args[-1] in profiles else 10)
else:
    sys.exit(2)
''', encoding="utf-8")
        for name in ("eww", "notify-send"):
            (commands / name).write_text(f'#!/bin/sh\necho "{name} $*" >> "$CALLS"\n', encoding="utf-8")
        popup = Path(self.env["HOME"]) / ".local/bin/bar-popup"
        popup.parent.mkdir(parents=True)
        popup.write_text("#!/bin/sh\n", encoding="utf-8")
        for command in (popup, *commands.iterdir()):
            command.chmod(0o700)
        self.env.update(PATH=str(commands), CALLS=str(self.calls), NMCLI_DATA=str(self.data),
                        XDG_RUNTIME_DIR=str(self.tmp))
        self.wifi = self.load("wifi-menu")
        self.join_new = self.wifi["join_new"] = Mock(return_value=(True, ""))
        self.ask_password = self.wifi["ask_password"] = Mock(return_value="fixture-password")
        self.aps, self.profiles, self.deleted = [], {}, []
        self.enterContext(patch.dict(os.environ, self.env, clear=True))

    def ap(self, ssid, security, signal=50, in_use=" "):
        raw = ssid if isinstance(ssid, bytes) else ssid.encode()
        self.aps.append(dict(zip(("SECURITY", "WPA-FLAGS", "RSN-FLAGS"), security),
                             **{"IN-USE": in_use, "SSID-HEX": raw.hex().upper(), "SIGNAL": str(signal)}))

    def profile(self, number, ssid, key_mgmt, used=1, mode="infrastructure"):
        uid = f"00000000-0000-4000-8000-{number:012}"
        self.profiles[uid] = {"connection.timestamp": used, "802-11-wireless.mode": mode,
                              **({"802-11-wireless-security.key-mgmt": key_mgmt} if key_mgmt else {}),
                              "802-11-wireless.ssid": ssid}
        return uid

    def rows(self):
        self.data.write_text(json.dumps({"aps": self.aps, "profiles": self.profiles,
                                         "deleted": self.deleted}), encoding="utf-8")
        return self.wifi["refresh"]()["networks"]

    def click(self, row):
        self.calls.write_text("", encoding="utf-8")
        self.wifi["pick"](row["id"])
        return self.calls.read_text(encoding="utf-8").splitlines()

    def summary(self):
        return [(row["ssid"], row["secure"], row["saved"]) for row in self.rows()]

    def test_open_lookalike_gets_its_own_unsaved_row(self):
        uid = self.profile(1, "fixture", "wpa-psk")
        # Listed first and stronger: the cases that used to decide the merged row.
        self.ap("fixture", OPEN, 99)
        self.ap("fixture", WPA2, 40)
        self.ap("fixture", WPA2, 60)
        self.assertEqual(self.summary(), [("fixture", True, True), ("fixture", False, False)])
        saved, lookalike = self.rows()
        self.assertEqual((saved["signal"], saved["uuid"], lookalike["signal"]), (60, uid, 99))

        calls = self.click(saved)
        self.assertIn(f"connection up uuid {uid}", calls)
        self.assertFalse([call for call in calls if "wifi connect" in call or "add" in call])
        self.join_new.assert_not_called()
        self.ask_password.assert_not_called()

        self.click(lookalike)
        self.join_new.assert_called_once_with("fixture", None)

    def test_saved_row_never_creates_a_profile_even_if_its_own_is_gone(self):
        self.profile(1, "fixture", "wpa-psk")
        self.ap("fixture", WPA2)
        self.ap("fixture", OPEN)
        saved, _ = self.rows()
        # Deleted after the popup was drawn, first unnoticed and then noticed by another refresh.
        self.profiles.clear()
        self.data.write_text(json.dumps({"aps": self.aps, "profiles": {}, "deleted": []}), encoding="utf-8")
        self.assertTrue([call for call in self.click(saved) if call.startswith("notify-send -u critical")])
        self.rows()
        self.assertFalse([call for call in self.click(saved) if " up " in call])
        self.join_new.assert_not_called()
        self.ask_password.assert_not_called()

    def test_saved_only_when_key_management_fits(self):
        fits = {
            WPA2: {"wpa-psk"}, WPA3: {"wpa-psk", "sae"}, TRANSITION: {"wpa-psk", "sae"},
            ENTERPRISE: {"wpa-eap", "ieee8021x"}, OPEN: {None}, OWE: {"owe"}, OWE_TM: {None, "owe"},
            ("WEP", "(none)", "(none)"): {"none", "ieee8021x"},
            ("WPA1", "pair_tkip group_tkip psk", "(none)"): {"wpa-psk"},
            ("SOMETHING-NEW", "(none)", "pair_x group_x new"): set(),
        }
        for security in fits:
            self.ap(f"fixture {security[0]}", security)
        for key_mgmt in (None, "none", "ieee8021x", "wpa-psk", "sae", "owe", "wpa-eap"):
            for number, security in enumerate(fits):
                self.profile(number, f"fixture {security[0]}", key_mgmt)
            rows = {row["ssid"]: row for row in self.rows()}
            for security, expected in fits.items():
                with self.subTest(security=security[0], key_mgmt=key_mgmt):
                    row = rows[f"fixture {security[0]}"]
                    self.assertEqual(row["saved"], key_mgmt in expected)
                    self.assertEqual(row["secure"], security not in (OPEN, OWE, OWE_TM))

    def test_last_used_fitting_profile_wins(self):
        self.profile(1, "fixture", "wpa-psk", used=5)
        newest = self.profile(2, "fixture", "wpa-psk", used=20)
        self.profile(3, "fixture", None, used=30)
        self.profile(4, "fixture", "wpa-psk", used=40, mode="ap")  # this laptop's own hotspot
        self.ap("fixture", TRANSITION)
        (row,) = self.rows()
        self.assertEqual(row["uuid"], newest)

    def test_unusual_ssids(self):
        for number, ssid in enumerate(("a:b\\c", "back\\:slash\\", "802-11-wireless.ssid:x"), 1):
            self.profile(number, ssid, "wpa-psk")
            self.ap(ssid, WPA2, 90 - number)
        self.ap("", WPA2, 99)            # hidden
        self.ap(b"\0\0\0", WPA2, 99)     # hidden too
        self.ap("evil\n*:686F6D65:99:WPA2:(none):psk", OPEN, 10)
        self.assertEqual(self.summary(), [
            ("a:b\\c", True, True), ("back\\:slash\\", True, True), ("802-11-wireless.ssid:x", True, True),
            ("evil\n*:686F6D65:99:WPA2:(none):psk", False, False),
        ])

    def test_active_marker_stays_on_the_connected_kind(self):
        self.profile(1, "fixture", "wpa-psk")
        self.ap("fixture", OPEN, 99, in_use="*")
        self.ap("fixture", WPA2, 40)
        connected, saved = self.rows()
        self.assertEqual((connected["active"], connected["secure"]), (True, False))
        self.assertEqual((saved["active"], saved["saved"]), (False, True))
        self.assertFalse([call for call in self.click(connected) if call.startswith("connection")])

    def test_password_is_asked_only_for_new_password_networks(self):
        self.ap("fixture", WPA3)
        (row,) = self.rows()
        self.click(row)
        self.join_new.assert_called_once_with("fixture", "fixture-password")
        for security in (ENTERPRISE, OWE):
            with self.subTest(security=security[0]):
                self.ask_password.reset_mock()
                self.join_new.reset_mock()
                self.aps = []
                self.ap("fixture", security)
                (row,) = self.rows()
                calls = self.click(row)
                self.ask_password.assert_not_called()
                self.assertEqual(self.join_new.called, security is OWE)
                self.assertEqual(any("enterprise login" in call for call in calls), security is ENTERPRISE)

    def test_profile_deleted_during_the_listing_keeps_the_others(self):
        uid = self.profile(2, "fixture", "wpa-psk")
        self.deleted = ["00000000-0000-4000-8000-000000000001"]
        self.ap("fixture", WPA2)
        (row,) = self.rows()
        self.assertEqual(row["uuid"], uid)

    def test_popup_passes_the_row_id(self):
        yuck = (check.ROOT / "eww/.config/eww/eww.yuck").read_text(encoding="utf-8")
        self.assertIn("wifi-menu pick ${net.id} &", yuck)


class ClipboardTest(IsolatedTest):
    def setUp(self):
        super().setUp()
        self.commands = self.tmp / "bin"
        self.commands.mkdir()
        self.calls = self.tmp / "calls"
        self.calls.touch()
        for name, body in {
            "cliphist": 'echo "cliphist $*" >> "$CALLS"\ncase "$*" in *store) cat > "$STORED" ;; esac\n',
            "wofi": 'cat > /dev/null\necho "wofi $*" >> "$CALLS"\n[ -n "$CHOICE" ] || exit 1\necho "$CHOICE"\n',
            "notify-send": 'echo "notify-send $*" >> "$CALLS"\n',
        }.items():
            (self.commands / name).write_text(f"#!/bin/sh\n{body}", encoding="utf-8")
            (self.commands / name).chmod(0o700)
        self.stored = self.tmp / "stored"
        self.env.update(PATH=f"{self.commands}:{os.environ['PATH']}", CALLS=str(self.calls),
                        STORED=str(self.stored))

    def run_script(self, *command, stdin=b"", **env):
        self.calls.write_text("", encoding="utf-8")
        result = subprocess.run([BIN / command[0], *command[1:]], env={**self.env, **env}, input=stdin,
                                capture_output=True, timeout=5, check=False)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        return self.calls.read_text(encoding="utf-8").splitlines()

    def test_store_skips_what_password_managers_mark(self):
        self.assertEqual(self.run_script("cliphist-store", stdin=b"fixture", CLIPBOARD_STATE="sensitive"), [])
        self.assertFalse(self.stored.exists())

    def test_store_passes_text_and_images_through_unchanged(self):
        image = b"\x89PNG\r\n\x1a\n\0\xff fixture\n\n"
        for env in ({"CLIPBOARD_STATE": "data"}, {}):
            with self.subTest(env=env):
                self.assertEqual(self.run_script("cliphist-store", stdin=image, **env),
                                 ["cliphist -max-items 200 store"])
                self.assertEqual(self.stored.read_bytes(), image)

    @unittest.skipUnless(shutil.which("cliphist"), "cliphist is unavailable")
    def test_store_with_the_real_cliphist(self):
        (self.commands / "cliphist").unlink()
        self.env["CLIPHIST_DB_PATH"] = str(self.tmp / "db")
        path = subprocess.run(["cliphist", "version"], env=self.env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, check=True)
        self.assertIn(str(self.tmp / "db"), path.stdout)  # never the real history
        for number in range(203):
            self.run_script("cliphist-store", stdin=b"fixture %d" % number, CLIPBOARD_STATE="data")
        self.run_script("cliphist-store", stdin=b"fixture secret", CLIPBOARD_STATE="sensitive")
        entries = subprocess.run(["cliphist", "list"], env=self.env, capture_output=True, text=True,
                                 check=True).stdout.splitlines()
        self.assertEqual(len(entries), 200)
        self.assertTrue(entries[0].endswith("\tfixture 202"), entries[0])

    @unittest.skipUnless(shutil.which("zsh"), "zsh is unavailable")
    def test_wipe_needs_a_confirmation(self):
        for choice in ("", "Keep history", "wipe"):
            with self.subTest(choice=choice):
                self.assertNotIn("cliphist wipe", self.run_script("cliphist-menu", "wipe", CHOICE=choice))
        calls = self.run_script("cliphist-menu", "wipe", CHOICE="Wipe all history")
        self.assertEqual(calls[1:], ["cliphist wipe", "notify-send cliphist history cleared"])

    def test_nothing_bypasses_the_wrapper_or_the_confirmation(self):
        lua = (check.ROOT / check.LUA).read_text(encoding="utf-8")
        self.assertEqual(lua.count("--watch ~/.local/bin/cliphist-store"), 2)
        self.assertNotIn("cliphist store", lua)
        modules = check.read_json(check.ROOT / "waybar/.config/waybar/modules.jsonc")
        self.assertEqual(modules["custom/cliphist"]["on-click-middle"], "~/.local/bin/cliphist-menu wipe")


@unittest.skipUnless(shutil.which("curl"), "curl is unavailable")
class MediaArtTest(IsolatedTest):
    """Real curl against a local server."""

    def setUp(self):
        super().setUp()
        self.env["PATH"] = os.environ["PATH"]
        self.media = self.load("media-menu")
        self.cache = Path(self.media["ART_DIR"])
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.requests = requests = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                requests.append(self.path)
                if self.path.startswith("/redirect"):
                    self.send_response(302)
                    self.send_header("Location", "/cover")
                    self.end_headers()
                    return
                self.send_response(200)
                if self.path == "/announced":
                    self.send_header("Content-Length", str(6 << 20))
                self.end_headers()
                try:
                    for _ in range(6 if self.path in ("/announced", "/unannounced") else 0):
                        self.wfile.write(bytes(1 << 20))
                    self.wfile.write(b"cover")
                except ConnectionError:
                    pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        # shutdown() waits for the server's next poll, half a second apart by default
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.url = f"http://127.0.0.1:{server.server_port}"

    def test_plain_http_artwork_is_downloaded_once(self):
        path = self.media["art"](f"{self.url}/cover[1-3]")
        self.assertEqual(Path(path).read_bytes(), b"cover")
        self.assertEqual(self.media["art"](f"{self.url}/cover[1-3]"), path)
        self.assertEqual(self.requests, ["/cover[1-3]"])

    def test_refused_downloads_leave_nothing_behind(self):
        for path in ("/announced", "/unannounced", "/redirect"):
            with self.subTest(path=path):
                self.assertEqual(self.media["art"](self.url + path), "")
                self.assertEqual(list(self.cache.iterdir()), [])
        self.assertNotIn("/cover", self.requests)  # the redirect wasn't followed to plain http

    def test_prune_keeps_artwork_in_use(self):
        self.media["prune_art"]()  # no cache yet
        used = Path(self.media["art"](f"{self.url}/used"))
        old, recent = self.cache / "old", self.cache / "recent"
        stale, running = self.cache / "stale.part", self.cache / "running.part"
        now = time.time()
        for path, age in ((used, 40 * 86400), (old, 31 * 86400), (recent, 29 * 86400), (stale, 120), (running, 2)):
            path.touch()
            os.utime(path, (now - age, now - age))
        self.media["art"](f"{self.url}/used")
        self.media["prune_art"]()
        self.assertEqual(set(self.cache.iterdir()), {used, recent, running})


class MediaStateTest(IsolatedTest):
    def setUp(self):
        super().setUp()
        self.media = self.load("media-menu")
        self.calls = []

        def pc(*args, player=None):
            self.calls.append(args[0])
            fields = ["mpv", "Playing", "Artist", "Title", "Album", "60000000", "1000000", ""]
            out = {"-l": "mpv", "status": "Playing", "shuffle": "On", "loop": "Track",
                   "metadata": self.media["SEP"].join(fields)}[args[0]]
            return subprocess.CompletedProcess(args, 0, stdout=out + "\n")
        self.enterContext(patch.dict(self.media, pc=pc, SELECTED=str(self.tmp / "selected")))

    def test_popup_gets_shuffle_and_loop(self):
        state = self.media["state"]()
        self.assertEqual((state["shuffle"], state["loop"]), (True, "Track"))

    def test_bar_asks_only_for_what_it_shows(self):
        line = self.media["waybar_line"]()
        self.assertIn("Title — Artist", line["text"])
        self.assertEqual(line["class"], "playing")
        self.assertEqual(self.calls, ["-l", "status", "metadata"])


class SetupCase(IsolatedTest):
    """A copy of one setup script in its own repo. Commands that change the system are mocked."""

    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "repo"
        (self.repo / "scripts").mkdir(parents=True)
        self.commands = self.tmp / "bin"
        self.commands.mkdir()
        self.calls = self.tmp / "calls"
        self.calls.touch()
        (self.tmp / "tmp").mkdir()
        self.env.update(
            PATH=f"{self.commands}:{os.environ['PATH']}", CALLS=str(self.calls), TMPDIR=str(self.tmp / "tmp"),
            GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
            GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
        )

    def mock_command(self, name, body=""):
        path = self.commands / name
        path.write_text('#!/bin/sh\nprintf "%s\\n" "${0##*/} $*" >> "$CALLS"\n' + body, encoding="utf-8")
        path.chmod(0o700)

    def copy_script(self, name):
        shutil.copy(check.ROOT / "scripts" / name, self.repo / "scripts" / name)
        return self.repo / "scripts" / name

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-c", "init.defaultBranch=main", *args], cwd=cwd or self.repo, env=self.env,
                              capture_output=True, text=True, check=True).stdout.strip()

    def commit(self, cwd=None):
        self.git("add", "-A", cwd=cwd)
        self.git("commit", "-qm", "fixture", cwd=cwd)
        return self.git("rev-parse", "HEAD", cwd=cwd)

    def called(self):
        return self.calls.read_text(encoding="utf-8").splitlines()

    def run_script(self, name, *args, answer=None):
        """Run with a terminal on stdin if there is an answer to type, and without one otherwise."""
        command = [self.repo / "scripts" / name, *args]
        options = dict(env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       errors="replace", timeout=20, check=False)
        if answer is None:
            return subprocess.run(command, stdin=subprocess.DEVNULL, **options)
        terminal, stdin = pty.openpty()
        try:
            os.write(terminal, f"{answer}\n".encode())
            return subprocess.run(command, stdin=stdin, **options)
        finally:
            os.close(terminal)
            os.close(stdin)


class SystemSetupTest(SetupCase):
    def setUp(self):
        super().setUp()
        self.copy_script("system-setup.sh")
        self.root = self.tmp / "root"
        self.root.mkdir()
        self.env["SYSTEM_SETUP_ROOT"] = str(self.root)
        self.mock_command("sudo", 'exec "$@"\n')
        for name in ("pacman", "systemctl", "tlp", "sysctl", "paccache", "swapon", "udevadm"):
            self.mock_command(name)
        self.write("etc/app.conf", "new\n")
        self.write("usr/local/bin/tool", "#!/bin/sh\n").chmod(0o755)
        self.git("init", "-q")
        self.commit()

    def write(self, name, text, base=None):
        path = (base or self.repo / "system") / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o644)
        return path

    def setup(self, *args, **kwargs):
        return self.run_script("system-setup.sh", *args, **kwargs)

    def installed(self):
        return {str(path.relative_to(self.root)): path.read_text(encoding="utf-8")
                for path in self.root.rglob("*") if path.is_file()}

    def assert_nothing_copied(self, result, code=1):
        self.assertEqual(result.returncode, code, result.stdout)
        self.assertEqual(self.installed(), {})
        self.assertFalse([call for call in self.called() if call.startswith(("install", "sudo install", "systemctl"))])

    def test_installs_after_one_confirmation_and_stays_quiet_when_nothing_differs(self):
        result = self.setup(answer="y")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(result.stdout.count("[y/N]"), 1)
        self.assertIn("\n+new\n", result.stdout)
        self.assertEqual(self.installed(), {"etc/app.conf": "new\n", "usr/local/bin/tool": "#!/bin/sh\n"})
        self.assertEqual(stat.S_IMODE((self.root / "etc/app.conf").stat().st_mode), 0o644)
        self.assertEqual(stat.S_IMODE((self.root / "usr/local/bin/tool").stat().st_mode), 0o755)
        after = [call for call in self.called()
                 if call.startswith(("systemctl", "tlp", "sysctl", "paccache", "udevadm"))]
        self.assertEqual(after, [
            "systemctl mask systemd-rfkill.service systemd-rfkill.socket", "systemctl enable --now tlp.service",
            "tlp start", "systemctl daemon-reload", "systemctl start systemd-zram-setup@zram0.service",
            "sysctl -q --system", "udevadm control --reload", "systemctl enable --now power-mode-tlp.service",
            "systemctl enable --now earlyoom.service reflector.timer",
            "systemctl enable --now paccache.timer", "paccache -rq"])

        again = self.setup()  # no terminal: there's nothing to ask
        self.assertEqual(again.returncode, 0, again.stdout)
        self.assertNotIn("[y/N]", again.stdout)
        self.assertNotIn("installed ", again.stdout)
        self.assertEqual(list((self.tmp / "tmp").iterdir()), [])

    def test_no_terminal_or_no_confirmation_copies_nothing(self):
        self.assert_nothing_copied(self.setup())
        for answer in ("", "n", "what"):
            with self.subTest(answer=answer):
                self.assert_nothing_copied(self.setup(answer=answer))

    def test_shows_the_diff_and_keeps_the_first_different_file(self):
        self.write("etc/app.conf", "stock\n", self.root)
        result = self.setup(answer="y")
        self.assertIn("\n-stock\n+new\n", result.stdout)
        self.write("etc/app.conf", "edited\n", self.root)
        self.assertEqual(self.setup(answer="yes").returncode, 0)
        self.assertEqual(self.installed()["etc/app.conf"], "new\n")
        self.assertEqual(self.installed()["etc/app.conf.orig"], "stock\n")

    def test_replaces_symlinks_without_touching_their_target(self):
        target = self.write("target", "new\n", self.tmp)
        (self.root / "etc").mkdir()
        (self.root / "etc/app.conf").symlink_to(target)
        result = self.setup(answer="y")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("replace symlink", result.stdout)
        self.assertFalse((self.root / "etc/app.conf").is_symlink())
        self.assertFalse((self.root / "etc/app.conf.orig").exists())
        self.assertEqual(target.read_text(encoding="utf-8"), "new\n")

    def test_mode_change_is_shown_and_confirmed(self):
        self.setup(answer="y")
        (self.root / "usr/local/bin/tool").chmod(0o600)
        result = self.setup(answer="y")
        self.assertIn("600 -> 755", result.stdout)
        self.assertEqual(stat.S_IMODE((self.root / "usr/local/bin/tool").stat().st_mode), 0o755)

    def test_untracked_files_are_refused_and_never_installed(self):
        self.write("etc/sudoers.d/x y", "bad\n")
        self.git("config", "status.showUntrackedFiles", "no")
        result = self.setup(answer="y")
        self.assert_nothing_copied(result)
        self.assertIn("sudoers.d/x y", result.stdout)
        self.assertEqual(self.called(), [])
        forced = self.setup("--force", answer="y")
        self.assertEqual(forced.returncode, 0, forced.stdout)
        self.assertEqual(set(self.installed()), {"etc/app.conf", "usr/local/bin/tool"})

    def test_ignored_files_are_never_installed(self):
        (self.repo / ".gitignore").write_text("*.tmp\n", encoding="utf-8")
        self.commit()
        self.write("etc/app.conf.tmp", "bad\n")
        self.assertEqual(self.setup(answer="y").returncode, 0)
        self.assertNotIn("etc/app.conf.tmp", self.installed())

    def test_modified_and_staged_files_need_force(self):
        self.write("etc/app.conf", "edited\n")
        self.write("etc/staged.conf", "staged\n")
        self.git("add", "system/etc/staged.conf")
        self.assert_nothing_copied(self.setup(answer="y"))
        self.assertEqual(self.setup("--force", answer="y").returncode, 0)
        self.assertEqual(self.installed()["etc/app.conf"], "edited\n")
        self.assertEqual(self.installed()["etc/staged.conf"], "staged\n")

    def test_removed_files(self):
        self.setup(answer="y")
        (self.repo / "system/etc/app.conf").unlink()
        self.assertEqual(self.setup(answer="y").returncode, 1)
        forced = self.setup("--force")
        self.assertEqual(forced.returncode, 0, forced.stdout)
        self.assertIn("skipping system/etc/app.conf", forced.stdout)
        self.commit()
        result = self.setup()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("etc/app.conf", self.installed())  # the copy in / is left alone

    def test_login_command_is_installed_before_the_greeter_config(self):
        self.write("etc/greetd/config.toml", "greeter\n")
        self.commit()
        result = self.setup(answer="y")   # the command isn't in the repo: the login screen would fail
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("hyprland-login isn't installed", result.stdout)
        self.assertNotIn("etc/greetd/config.toml", self.installed())
        self.write("usr/local/bin/hyprland-login", "#!/bin/sh\n").chmod(0o755)
        self.commit()
        result = self.setup(answer="y")
        self.assertEqual(result.returncode, 0, result.stdout)
        command, config = (result.stdout.index(f"installed {self.root}/{name}")
                           for name in ("usr/local/bin/hyprland-login", "etc/greetd/config.toml"))
        self.assertLess(command, config)

    def test_names_with_spaces_and_newlines(self):
        self.write("etc/two words/a\nb.conf", "odd\n")
        self.commit()
        result = self.setup(answer="y")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.installed()["etc/two words/a\nb.conf"], "odd\n")

    def test_escape_sequences_cannot_hide_part_of_a_diff(self):
        self.write("etc/app.conf", "evil\r\x1b[2Kharmless\n")
        self.commit()
        result = self.setup("--dry-run")
        self.assertIn("evil??[2Kharmless", result.stdout)

    def test_edit_during_the_prompt_is_not_installed(self):
        source = self.repo / "system/etc/app.conf"
        # pacman runs after the files are read and before the prompt
        self.mock_command("pacman", f"echo late > '{source}'\n")
        self.assertEqual(self.setup(answer="y").returncode, 0)
        self.assertEqual(self.installed()["etc/app.conf"], "new\n")

    def test_dry_run_only_shows_diffs(self):
        self.write("etc/app.conf", "edited\n")
        result = self.setup("--dry-run")
        self.assert_nothing_copied(result, code=0)
        self.assertIn("+edited", result.stdout)
        self.assertIn("uncommitted", result.stdout)
        self.assertIn("2 of 2 files would change", result.stdout)
        self.assertEqual(self.called(), [])

    @unittest.skipIf(os.geteuid() == 0, "root can read everything")
    def test_dry_run_names_files_it_cannot_read(self):
        self.write("etc/app.conf", "secret\n", self.root).chmod(0)
        hidden = self.root / "usr/local"
        hidden.mkdir(parents=True)
        hidden.chmod(0)
        self.addCleanup(hidden.chmod, 0o700)
        result = self.setup("--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout)
        listed = result.stdout.partition("couldn't read without root")[2]
        self.assertIn(f"{self.root}/etc/app.conf\n", listed)
        self.assertIn(f"{self.root}/usr/local/bin/tool\n", listed)
        self.assertIn("0 of 2 files would change", result.stdout)

    def test_unknown_option(self):
        self.assert_nothing_copied(self.setup("--dry-rn", answer="y"), code=2)


class BootstrapTest(SetupCase):
    def setUp(self):
        super().setUp()
        script = self.copy_script("bootstrap.sh")
        for name in ("stow.sh", "system-setup.sh"):
            (script.parent / name).symlink_to(self.commands / name)
            self.mock_command(name)
        (self.repo / "ssh").mkdir()
        (self.repo / "ssh/config.example").touch()
        # only the mocks and these, so the real paru can't be found
        for name in ("bash", "sh", "cat", "chmod", "dirname", "env", "install", "mkdir", "mktemp", "rm", "touch"):
            (self.commands / name).symlink_to(shutil.which(name))
        self.env["PATH"] = str(self.commands)
        for name in ("sudo", "systemctl", "mise"):
            self.mock_command(name)
        self.mock_command("pacman", "exit 1\n")  # no AUR package is installed yet
        self.mock_command("git", '[ "$1" = clone ] || exit 0\nmkdir "$3"\n'
                                 "printf 'pkgname=paru-bin\\033[2K\\n' > \"$3/PKGBUILD\"\n"
                                 'echo "post_install() { :; }" > "$3/paru.install"\n')
        self.mock_command("makepkg", f"cat '{self.commands}/mise' > '{self.commands}/paru'\n"
                                     f"chmod 700 '{self.commands}/paru'\n")

    def test_shows_the_pkgbuild_and_leaves_aur_review_on(self):
        result = self.run_script("bootstrap.sh", answer="y")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertLess(result.stdout.index("pkgname=paru-bin^[[2K"), result.stdout.index("[y/N]"))
        self.assertIn("post_install()", result.stdout)
        self.assertIn("makepkg -si", self.called())
        self.assertIn("paru -S brave-bin visual-studio-code-bin eww", self.called())
        self.assertIn("system-setup.sh ", self.called())

    def test_paru_is_not_built_without_a_yes(self):
        for answer in (None, "", "n"):
            with self.subTest(answer=answer):
                result = self.run_script("bootstrap.sh", answer=answer)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertNotIn("makepkg -si", self.called())
                self.assertEqual(list((self.tmp / "tmp").iterdir()), [])


class ThemeSetupTest(SetupCase):
    GTK = "Gruvbox-Yellow-Dark-Compact-Medium"
    CURSOR = "phinger-cursors-gruvbox-material"

    def setUp(self):
        super().setUp()
        self.script = self.copy_script("theme-setup.sh")
        self.share = Path(self.env["HOME"]) / ".local/share"
        for name in ("environment/.config/environment.d/10-session.conf", "hypr/.config/hypr/hyprland.lua"):
            (self.repo / name).parent.mkdir(parents=True)
            shutil.copy(check.ROOT / name, self.repo / name)
        for name in ("gsettings", "sudo", "sassc"):
            self.mock_command(name)

        gtk = self.tmp / "gtk"
        (gtk / "themes").mkdir(parents=True)
        installer = gtk / "themes/install.sh"
        installer.write_text(f'#!/bin/sh\necho "installer $*" >> "$CALLS"\nmkdir -p "$2/{self.GTK}"\n'
                             f'touch "$2/{self.GTK}/index.theme"\n', encoding="utf-8")
        installer.chmod(0o755)
        icons = self.tmp / "icons"
        (icons / "Gruvbox-Plus-Dark").mkdir(parents=True)
        (icons / "Gruvbox-Plus-Dark/index.theme").write_text("pinned", encoding="utf-8")
        pins = {"GTK_REPO_URL": f"file://{gtk}", "ICONS_REPO_URL": f"file://{icons}"}
        for key, path in (("GTK_COMMIT", gtk), ("ICONS_COMMIT", icons)):
            self.git("init", "-q", cwd=path)
            pins[key] = self.commit(cwd=path)
        # upstream moves on after the pins
        installer.write_text('#!/bin/sh\necho unpinned >> "$CALLS"\n', encoding="utf-8")
        (icons / "Gruvbox-Plus-Dark/index.theme").write_text("unpinned", encoding="utf-8")
        self.commit(cwd=gtk)
        self.commit(cwd=icons)

        cursor = self.tmp / self.CURSOR
        cursor.mkdir()
        (cursor / "index.theme").touch()
        self.asset = self.tmp / "cursors.tar.bz2"
        with tarfile.open(self.asset, "w:bz2") as archive:
            archive.add(cursor, self.CURSOR)
        pins["CURSOR_ASSET_URL"] = f"file://{self.asset}"
        pins["CURSOR_SHA256"] = subprocess.check_output(["sha256sum", self.asset], text=True).split()[0]
        for key, value in pins.items():
            self.pin(key, value)

    def pin(self, key, value):
        text, count = re.subn(rf'^{key}="[^"]*"', f'{key}="{value}"', self.script.read_text(encoding="utf-8"),
                              flags=re.MULTILINE)
        self.assertEqual(count, 1, key)
        self.script.write_text(text, encoding="utf-8")

    def test_installs_the_pinned_versions(self):
        result = self.run_script("theme-setup.sh")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue(self.called()[0].startswith(f"installer --dest {self.share}/themes --name Gruvbox"))
        self.assertNotIn("unpinned", self.called())
        self.assertEqual((self.share / "icons/Gruvbox-Plus-Dark/index.theme").read_text(encoding="utf-8"), "pinned")
        self.assertTrue((self.share / "icons" / self.CURSOR / "index.theme").exists())
        self.assertEqual(list((self.tmp / "tmp").iterdir()), [])

    def test_wrong_checksum_extracts_nothing(self):
        with self.asset.open("ab") as asset:
            asset.write(b"changed")
        result = self.run_script("theme-setup.sh")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("doesn't match CURSOR_SHA256", result.stdout)
        self.assertFalse((self.share / "icons" / self.CURSOR).exists())

    def test_branch_name_is_not_a_pin(self):
        self.pin("GTK_COMMIT", "main")
        result = self.run_script("theme-setup.sh")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("not a full commit sha", result.stdout)
        self.assertEqual(self.called(), [])

    def test_real_pins_are_full_hashes(self):
        text = (check.ROOT / "scripts/theme-setup.sh").read_text(encoding="utf-8")
        for key, length in (("GTK_COMMIT", 40), ("ICONS_COMMIT", 40), ("CURSOR_SHA256", 64)):
            self.assertRegex(text, rf'(?m)^{key}="[0-9a-f]{{{length}}}"')


@unittest.skipUnless(shutil.which("zsh"), "zsh is unavailable")
class ShellTest(IsolatedTest):
    """zsh startup files as agents, scripts, GUI apps and a person at a prompt see them."""

    def setUp(self):
        super().setUp()
        self.home = Path(self.env["HOME"])
        for name in (".zshenv", ".zshrc"):
            (self.home / name).symlink_to(check.ROOT / "zsh" / name)
        local_bin = self.home / ".local/bin"
        local_bin.mkdir(parents=True)
        (local_bin / "tty-editor").symlink_to(BIN / "tty-editor")
        self.commands = self.tmp / "bin"
        self.commands.mkdir()
        self.calls = self.tmp / "code-calls"
        self.command("zoxide", "echo 'z() { builtin cd \"$HOME/jumped\"; }'")
        self.command("mise", "echo 'path=(/activated ${path:#*/mise/shims})'")
        self.command("code", f'echo "$*" >> "{self.calls}"')
        (self.home / "jumped").mkdir()
        self.env.update(PATH=f"{self.commands}:/usr/bin:/bin", WAYLAND_DISPLAY="wayland-fixture",
                        TERM="xterm", GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1",
                        GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@example.com",
                        GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@example.com")

    def command(self, name, body):
        (self.commands / name).write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        (self.commands / name).chmod(0o700)

    def zsh(self, *args, **env):
        return subprocess.run(["zsh", *args], cwd=self.home, env={**self.env, **env}, text=True,
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=False)

    def terminal(self, command, *argv, **env):
        """run a command in a shell on a real pseudo-terminal; returns what it wrote to $OUT"""
        out = self.tmp / "out"
        out.unlink(missing_ok=True)
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(self.home)
            os.execvpe("zsh", ["zsh", *argv], {**self.env, "OUT": str(out), **env})
        try:
            if not argv:
                os.write(fd, f"{command}\nexit\n".encode())
            deadline = time.monotonic() + 20
            os.set_blocking(fd, False)
            while os.waitpid(pid, os.WNOHANG) == (0, 0):
                if time.monotonic() > deadline:
                    os.kill(pid, 9)
                    os.waitpid(pid, 0)
                    self.fail("the terminal shell did not exit")
                try:
                    os.read(fd, 65536)
                except OSError:
                    pass
                time.sleep(0.02)
        finally:
            os.close(fd)
        return out.read_text(encoding="utf-8") if out.exists() else ""

    def test_cd_fails_on_a_missing_folder_without_a_prompt(self):
        script = "cd definitely-not-here; print rc=$?; pwd"
        # how Claude Code and Codex read the aliases, then how a script or VS Code starts zsh
        for args in (["-lc", f'source "$HOME/.zshrc" </dev/null; eval {script!r}'],
                     ["-ic", script], ["-ilc", script]):
            with self.subTest(args=args):
                self.assertEqual(self.zsh(*args).stdout.split(), ["rc=1", str(self.home)])
        self.assertEqual(self.terminal("", "-ic", f"{{ {script}; }} > $OUT").split(),
                         ["rc=1", str(self.home)])

    def test_aliases_stay_out_of_agent_shells(self):
        names = {"cd", "ls", "cat", "rg", "g", "gp", "v"}
        listed = self.zsh("-lc", 'source "$HOME/.zshrc" </dev/null; alias').stdout
        self.assertFalse(names & {line.split("=")[0] for line in listed.splitlines()})
        self.assertNotIn("cd=", self.terminal("alias > $OUT", CLAUDECODE="1"))

    def test_prompt_keeps_aliases_jumping_cd_and_mise_activation(self):
        out = self.terminal("alias > $OUT; cd definitely-not-here; { pwd; print $PATH } >> $OUT")
        for alias in ("cd=z", "g=git", "cat='bat -pp'"):
            self.assertIn(alias, out.splitlines())
        pwd, path = out.splitlines()[-2:]
        self.assertEqual(pwd, str(self.home / "jumped"))
        self.assertEqual(path.split(":")[0], "/activated")
        self.assertNotIn("mise/shims", path)

    def test_commit_without_a_terminal_does_not_open_an_editor(self):
        result = self.zsh("-c", "git init -q r && cd r && git commit --allow-empty")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("tty-editor: no terminal", result.stderr)
        result = self.zsh("-c", "cd r && git commit -q --allow-empty -m kept"
                          " && git commit -q --allow-empty --amend && git log --format=%s")
        self.assertEqual(result.stdout, "kept\n", result.stderr)
        self.assertFalse(self.calls.exists())

    def test_gui_app_environment_does_not_break_editors_in_its_terminals(self):
        # what VS Code does: read the environment without a terminal, then open terminals with it
        lines = self.zsh("-ilc", "env").stdout.splitlines()
        leaked = dict(line.split("=", 1) for line in lines if re.match(r"(VISUAL|EDITOR|GIT_EDITOR)=", line))
        self.assertEqual(leaked["VISUAL"], str(self.home / ".local/bin/tty-editor"))
        self.assertNotIn("GIT_EDITOR", leaked)
        self.assertEqual(self.terminal("print $VISUAL > $OUT", **leaked), "code --wait\n")
        # a shell that doesn't read .zshenv (bash) keeps the value, and it still opens the editor
        self.terminal("", "-fc", "$VISUAL message", **leaked)
        self.assertEqual(self.calls.read_text(encoding="utf-8"), "--wait message\n")

    def test_path_without_a_prompt_has_shims_and_no_duplicates(self):
        share = self.home / ".local/share"
        expected = [str(self.home / ".local/bin"), str(share / "mise/shims"), str(self.commands),
                    "/usr/bin", "/bin", str(share / "pnpm/bin"), str(share / "pnpm")]
        for args in (["-c", "print $PATH"], ["-c", "zsh -c 'zsh -c env'"]):
            with self.subTest(args=args):
                out = self.zsh(*args).stdout
                path = re.search(r"^(?:PATH=)?(/.*/pnpm)$", out, re.MULTILINE)[1]
                self.assertEqual(path.split(":"), expected)
        # a shell inside an activated one: shims win again, the project's version follows the folder
        nested = self.zsh("-c", "print $PATH", PATH=":".join(["/activated", *expected])).stdout.strip()
        self.assertEqual(nested.split(":"), [*expected[:2], "/activated", *expected[2:]])

    def test_session_files_agree_on_path(self):
        shared = ("/.local/bin", "/.local/share/mise/shims", "/.local/share/pnpm")
        for name in ("environment/.config/environment.d/10-session.conf", check.LUA):
            text = (check.ROOT / name).read_text(encoding="utf-8")
            for folder in shared:
                with self.subTest(file=name, folder=folder):
                    self.assertIn(folder, text)


class UwsmTest(IsolatedTest):
    """the session has to start and end both under uwsm and as plain Hyprland"""

    def setUp(self):
        super().setUp()
        self.commands = self.tmp / "bin"
        self.commands.mkdir()
        self.calls = self.tmp / "calls"
        self.env["PATH"] = str(self.commands)
        for name in ("grep", "id", "sh", "env", "bash"):
            (self.commands / name).symlink_to(shutil.which(name))
        for name in ("hyprctl", "systemctl", "systemd-cat", "start-hyprland"):
            self.command(name)
        self.command("pgrep", 1)

    def command(self, name, status=0, output=""):
        path = self.commands / name
        path.write_text(f"#!{shutil.which('sh')}\necho \"{name} $*\" >> '{self.calls}'\n"
                        f"echo '{output}'\nexit {status}\n", encoding="utf-8")
        path.chmod(0o700)

    def run_script(self, path, *args):
        self.calls.unlink(missing_ok=True)
        result = subprocess.run([path, *args], env=self.env, capture_output=True, text=True,
                                timeout=10, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.calls.read_text(encoding="utf-8").splitlines()

    def login(self):
        return self.run_script(check.ROOT / "system/usr/local/bin/hyprland-login")

    def test_login_uses_uwsm_and_clears_a_stale_session_target(self):
        self.command("uwsm")
        calls = self.login()
        self.assertIn("systemctl --user stop graphical-session.target graphical-session-pre.target", calls)
        self.assertEqual(calls[-1], "uwsm start -e -D Hyprland hyprland.desktop")
        self.command("pgrep")   # a Hyprland is running: leave its targets alone
        self.assertFalse([call for call in self.login() if call.startswith("systemctl")])

    def test_login_falls_back_to_plain_hyprland(self):
        self.assertEqual(self.login()[-1], "start-hyprland ")
        self.command("uwsm", 1)
        self.assertEqual(self.login()[-1], "start-hyprland ")

    def test_greeter_command_is_installed_before_its_config(self):
        config = check.tomllib.loads((check.ROOT / check.GREETD).read_text(encoding="utf-8"))
        command = config["default_session"]["command"].split("--cmd ")[1]
        self.assertTrue(os.access(check.ROOT / f"system{command}", os.X_OK))
        setup = (check.ROOT / "scripts/system-setup.sh").read_text(encoding="utf-8")
        self.assertIn(f'test -x "$dest_root{command}"', setup)

    def log_out(self):
        local_bin = Path(self.env["HOME"]) / ".local/bin"
        local_bin.mkdir(parents=True, exist_ok=True)
        for name in ("eww-ok", "session"):
            (local_bin / name).write_text("#!/bin/sh\n", encoding="utf-8")
            (local_bin / name).chmod(0o700)
        self.command("eww", output="logout")   # already confirmed
        return self.run_script(BIN / "power-menu", "logout")

    def test_power_menu_log_out(self):
        compositor_exit = "hyprctl dispatch hl.dsp.exit()"
        self.assertIn(compositor_exit, self.log_out())
        self.command("uwsm", 1)   # installed, but this is a plain session
        self.assertIn(compositor_exit, self.log_out())
        self.command("uwsm")
        calls = self.log_out()
        self.assertEqual(calls[-1], "uwsm stop")
        self.assertNotIn(compositor_exit, calls)

    def test_plain_session_variables_match_environment_d(self):
        lua = (check.ROOT / check.LUA).read_text(encoding="utf-8")
        plain = dict(re.findall(r'^    hl\.env\("(\w+)", "([^"]*)"\)', lua, re.MULTILINE))
        conf = (check.ROOT / "environment/.config/environment.d/10-session.conf").read_text(encoding="utf-8")
        session = dict(re.findall(r"^(\w+)=(.*)$", conf, re.MULTILINE))
        for name in ("PATH", "PNPM_HOME", "SSH_AUTH_SOCK"):   # set from other variables
            del session[name]
        self.assertEqual(plain, session)

    @unittest.skipUnless(shutil.which("lua"), "lua is unavailable")
    def test_hyprland_lua_in_both_sessions(self):
        driver = self.tmp / "driver.lua"
        driver.write_text('''
local names, any = {}, nil
any = setmetatable({}, {__index = function() return any end, __call = function() return any end})
hl = setmetatable({
    env = function(name) names[#names + 1] = name end,
    on = function(_, start) start() end,
    exec_cmd = function(command) if command:find("swaync.service", 1, true) then print(command) end end,
}, {__index = function() return any end})
dofile(arg[1])
assert(config_loaded_at, "config_loaded_at isn't set: sys-update check needs it")
print("env: " .. table.concat(names, " "))
''', encoding="utf-8")

        def run(**env):
            return subprocess.run([shutil.which("lua"), driver, check.ROOT / check.LUA], text=True,
                                  env={**self.env, **env}, capture_output=True, timeout=10, check=True).stdout

        plain, managed = run(), run(MANAGERPID="1")
        self.assertIn("dbus-update-activation-environment --systemd --all &&", plain)
        self.assertNotIn("uwsm", plain)
        self.assertIn("GTK_THEME", plain)
        self.assertIn("uwsm finalize", managed)
        self.assertNotIn("--all", managed)   # would leak NOTIFY_SOCKET and MANAGERPID to every service
        self.assertNotIn("GTK_THEME", managed)
        for output in (plain, managed):
            self.assertIn(" PATH", output)
            command = output.rsplit("env: ", 1)[0]
            subprocess.run([shutil.which("bash"), "-n"], input=command, text=True, check=True)
