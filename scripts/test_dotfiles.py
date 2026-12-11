"""Offline regression fixtures for the desktop scripts and config checker."""

import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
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


class SysUpdateTest(IsolatedTest):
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
