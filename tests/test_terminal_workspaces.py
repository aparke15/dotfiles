"""Offline tests for scratch-term, dev-session and tmux.conf.

Hyprland, kitty and fzf are always mocked. The tmux tests run a private server (their own socket
folder) and are skipped when tmux isn't installed.
"""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "bin/.local/bin"
TMUX_CONF = ROOT / "tmux/.config/tmux/tmux.conf"


class ScriptTest(unittest.TestCase):
    def setUp(self):
        # in /tmp, not the checkout: a socket path can't be longer than 107 characters
        scratch = tempfile.TemporaryDirectory(prefix="dotfiles-test-", dir="/tmp")
        self.addCleanup(scratch.cleanup)
        self.tmp = Path(scratch.name).resolve()
        self.home = self.tmp / "home"
        self.mocks = self.tmp / "bin"
        self.log = self.tmp / "log"
        for directory in (self.home, self.mocks):
            directory.mkdir()
        self.env = {"HOME": str(self.home), "PATH": f"{self.mocks}:{os.environ['PATH']}",
                    "LANG": "C.UTF-8", "SHELL": "/bin/sh", "TERM": "xterm-256color",
                    "TMUX_TMPDIR": str(self.tmp), "LOG": str(self.log), "MOCKS": str(self.mocks)}

    def mock(self, name, body):
        path = self.mocks / name
        path.write_text(f"#!/bin/bash\n{body}\n", encoding="utf-8")
        path.chmod(0o700)

    def run_script(self, name, *args, **options):
        return subprocess.run([BIN / name, *args], env=self.env, capture_output=True, text=True,
                              timeout=20, check=False, **{"stdin": subprocess.DEVNULL, **options})


class ScratchTermTest(ScriptTest):
    def setUp(self):
        super().setUp()
        if not shutil.which("jq"):
            self.skipTest("jq is unavailable")
        self.mock("tmux", "exit 99")
        self.mock("notify-send", "exit 0")

    def dispatched(self, clients):
        (self.tmp / "clients.json").write_text(json.dumps(clients), encoding="utf-8")
        self.mock("hyprctl", f'''case "$1" in
            clients) cat {self.tmp}/clients.json ;;
            dispatch) printf '%s\\n' "$2" >>"$LOG" ;;
            *) exit 1 ;;
        esac''')
        result = self.run_script("scratch-term")
        self.assertEqual(result.returncode, 0, result.stderr)
        (action,) = self.log.read_text(encoding="utf-8").splitlines()
        return action

    def client(self, app, workspace, mapped=True):
        return {"address": "0xabc", "class": app, "mapped": mapped, "workspace": {"name": workspace}}

    def test_launches_into_the_scratchpad_when_there_is_no_window(self):
        for_others = [self.client("kitty", "special:scratch"), self.client("dev-scratch", "1", False)]
        self.assertEqual(
            self.dispatched(for_others),
            'hl.dsp.exec_cmd("kitty --class dev-scratch -e tmux new-session -A -s main", '
            '{ workspace = "special:scratch" })')

    def test_toggles_the_scratchpad_when_the_window_is_there(self):
        self.assertEqual(self.dispatched([self.client("dev-scratch", "special:scratch")]),
                         'hl.dsp.workspace.toggle_special("scratch")')

    def test_focuses_a_window_moved_to_another_workspace(self):
        self.assertEqual(self.dispatched([self.client("dev-scratch", "my notes")]),
                         'hl.dsp.focus({ window = "address:0xabc" })')

    def test_reports_failure_without_hyprland(self):
        self.mock("hyprctl", "exit 1")
        result = self.run_script("scratch-term")
        self.assertEqual(result.returncode, 1)
        self.assertIn("can't reach Hyprland", result.stderr)


class WiringTest(unittest.TestCase):
    def test_every_file_uses_the_same_window_class(self):
        hypr = (ROOT / "hypr/.config/hypr/hyprland.lua").read_text(encoding="utf-8")
        self.assertIn('match  = { class = "^(dev-scratch)$" }', hypr)
        self.assertIn("CLASS=dev-scratch ", (BIN / "scratch-term").read_text(encoding="utf-8"))
        excluded = re.search(r"^EXCLUDE = \{(.*?)\}", (BIN / "session").read_text(encoding="utf-8"),
                             re.DOTALL | re.MULTILINE)
        self.assertIn('"dev-scratch"', excluded[1])


class DevSessionPickerTest(ScriptTest):
    def setUp(self):
        super().setUp()
        if not shutil.which("fd"):
            self.skipTest("fd is unavailable")
        self.mock("tmux", "exit 99")

    def test_lists_projects_but_not_folders_inside_them(self):
        for path in ("src/api/.git", "src/api/lib", "src/org/web/.git", "src/org/web/app",
                     "work/notes", "dotfiles/.git", "dotfiles/hypr/deep"):
            (self.home / path).mkdir(parents=True)
        self.mock("fzf", 'cat >"$LOG"; exit 130')   # Esc
        result = self.run_script("dev-session")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(self.log.read_text(encoding="utf-8").splitlines(),
                         ["~/src/api", "~/src/org", "~/src/org/web", "~/work/notes", "~/dotfiles"])

    def test_reports_when_there_are_no_projects(self):
        self.mock("fzf", "exit 99")
        result = self.run_script("dev-session")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no projects in", result.stderr)

    def test_reports_fzf_errors(self):
        (self.home / "src/api").mkdir(parents=True)
        self.mock("fzf", "exit 2")
        result = self.run_script("dev-session")
        self.assertEqual(result.returncode, 1)
        self.assertIn("fzf failed", result.stderr)


@unittest.skipUnless(shutil.which("tmux"), "tmux is unavailable")
class TmuxTest(ScriptTest):
    def setUp(self):
        super().setUp()
        self.addCleanup(self.tmux, "kill-server", check=False)

    def tmux(self, *args, check=True):
        result = subprocess.run(["tmux", *args], env=self.env, capture_output=True, text=True,
                                timeout=20, check=False)
        if check:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()


class TmuxConfigTest(TmuxTest):
    def test_config_loads_twice_without_errors(self):
        self.tmux("-f", "/dev/null", "new-session", "-d")
        self.tmux("source-file", TMUX_CONF)
        before = self.tmux("show-options", "-s"), self.tmux("show-options", "-g")
        self.tmux("source-file", TMUX_CONF)
        self.assertEqual(before, (self.tmux("show-options", "-s"), self.tmux("show-options", "-g")))
        self.assertEqual(self.tmux("show-options", "-gv", "prefix"), "C-Space")
        self.assertEqual(self.tmux("show-options", "-sv", "copy-command"), "wl-copy")
        self.assertIn("dev-session", self.tmux("list-keys", "-T", "prefix", "f"))

    def test_copy_mode_pipes_the_selection_to_wl_copy(self):
        self.mock("wl-copy", 'cat >"$LOG.part"; mv "$LOG.part" "$LOG"; "$MOCKS/../done"')
        done = self.tmp / "done"
        done.write_text("#!/bin/sh\nexec tmux wait-for -S copied\n", encoding="utf-8")
        done.chmod(0o700)
        self.tmux("-f", "/dev/null", "new-session", "-d",
                  "echo 'copy me'; tmux wait-for -S printed; exec sleep 60")
        self.tmux("source-file", TMUX_CONF)
        self.tmux("wait-for", "printed")
        self.tmux("copy-mode")
        for command in ("history-top", "start-of-line"):
            self.tmux("send-keys", "-X", command)
        self.tmux("send-keys", "v", "$", "y")
        self.tmux("wait-for", "copied")
        self.assertEqual(self.log.read_text(encoding="utf-8").strip(), "copy me")


class DevSessionTmuxTest(TmuxTest):
    def project(self, path, *files):
        directory = self.home / path
        directory.mkdir(parents=True)
        for name in files:
            (directory / name).touch()
        return directory

    def open(self, directory, **options):
        # outside tmux the script attaches, which needs a terminal: the failure is expected here
        result = self.run_script("dev-session", directory, **options)
        self.assertNotIn("dev-session:", result.stderr)

    def sessions(self):
        return dict(line.split("\t") for line in
                    self.tmux("list-sessions", "-F", "#{session_name}\t#{session_path}").splitlines())

    def windows(self, session):
        return self.tmux("list-windows", "-t", f"={session}", "-F", "#{window_name}").splitlines()

    def test_names_sessions_after_folders_and_reuses_them(self):
        api, other, dotted = (self.project(p) for p in ("src/api", "work/api", "src/site.v2 #(x)"))
        for directory in (api, other, dotted, api, other, dotted):
            self.open(directory)
        self.assertEqual(self.sessions(), {"api": str(api), "work/api": str(other),
                                           "site_v2___x_": str(dotted)})

    def test_standard_windows_for_a_project_with_a_manifest(self):
        web = self.project("src/web", "package.json")
        self.open(web)
        self.assertEqual(self.windows("web"), ["editor", "server", "shell"])
        paths = self.tmux("list-panes", "-s", "-t", "=web", "-F", "#{pane_start_path}")
        self.assertEqual(set(paths.splitlines()), {str(web)})

    def test_layout_script_runs_only_after_a_yes(self):
        for name, answer, expected in (("no", "\n", 1), ("eof", "", 1), ("yes", "y\n", 2)):
            with self.subTest(answer=answer):
                directory = self.project(f"src/{name}")
                (directory / ".tmux-layout.sh").write_text(
                    'tmux new-window -d -t "$1:" -n tests\n', encoding="utf-8")
                self.open(directory, stdin=None, input=answer)
                self.assertEqual(len(self.windows(name)), expected)


if __name__ == "__main__":
    unittest.main()
