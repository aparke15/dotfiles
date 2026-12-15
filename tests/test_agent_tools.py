"""Offline tests for wt, agent-run and the example Claude Code settings."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "bin/.local/bin"


class ScriptTest(unittest.TestCase):
    def setUp(self):
        # in /tmp, not the checkout: git must not find this repo, and tmux socket paths are short
        scratch = tempfile.TemporaryDirectory(prefix="dotfiles-test-", dir="/tmp")
        self.addCleanup(scratch.cleanup)
        self.tmp = Path(scratch.name).resolve()
        self.mocks = self.tmp / "bin"
        self.mocks.mkdir()
        self.log = self.tmp / "log"
        self.env = {"HOME": str(self.tmp), "PATH": f"{self.mocks}:{os.environ['PATH']}",
                    "LANG": "C.UTF-8", "SHELL": "/bin/sh", "TERM": "xterm-256color",
                    "TMUX_TMPDIR": str(self.tmp), "GIT_CONFIG_NOSYSTEM": "1", "LOG": str(self.log)}
        for role in ("AUTHOR", "COMMITTER"):
            self.env[f"GIT_{role}_NAME"] = "Test"
            self.env[f"GIT_{role}_EMAIL"] = "test@example.com"

    def run_command(self, *command, cwd=None, **options):
        return subprocess.run(command, env=self.env, cwd=cwd or self.tmp, text=True, timeout=20,
                              check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              **{"stdin": subprocess.DEVNULL, **options})


class WorktreeTest(ScriptTest):
    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "my src/api"
        self.repo.mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        self.git("commit", "-q", "--allow-empty", "-m", "start")

    def git(self, *args, cwd=None):
        result = self.run_command("git", *args, cwd=cwd or self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def wt(self, *args, cwd=None):
        return self.run_command(BIN / "wt", *args, cwd=cwd or self.repo)

    def add(self, *args, cwd=None):
        result = self.wt("add", *args, cwd=cwd)
        self.assertEqual(result.returncode, 0, result.stderr)
        (path,) = result.stdout.splitlines()   # nothing but the path, so $(wt add ...) works
        return Path(path)

    def test_add_creates_a_branch_in_a_sibling_folder(self):
        path = self.add("feat/x")
        self.assertEqual(path, self.tmp / "my src/api-feat-x")
        self.assertEqual(self.git("branch", "--show-current", cwd=path), "feat/x")

    def test_add_again_prints_the_same_path(self):
        self.assertEqual(self.add("feat/x"), self.add("feat/x"))

    def test_names_come_from_the_main_worktree(self):
        first = self.add("one")
        self.assertEqual(self.add("two", cwd=first), self.tmp / "my src/api-two")

    def test_add_uses_an_existing_branch(self):
        self.git("branch", "old")
        self.git("commit", "-q", "--allow-empty", "-m", "newer")
        path = self.add("old")
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=path), self.git("rev-parse", "old"))
        self.git("branch", "other")
        self.assertIn("already exists", self.wt("add", "other", "main").stderr)

    def test_add_from_remote_branches(self):
        clone = self.tmp / "clone"
        self.git("branch", "theirs")
        self.git("clone", "-q", str(self.repo), str(clone), cwd=self.tmp)
        upstream = ("for-each-ref", "--format=%(upstream:short)")
        self.assertEqual(self.add("theirs", cwd=clone), self.tmp / "clone-theirs")
        self.assertEqual(self.git(*upstream, "refs/heads/theirs", cwd=clone), "origin/theirs")
        self.add("mine", "origin/main", cwd=clone)
        self.assertEqual(self.git(*upstream, "refs/heads/mine", cwd=clone), "")

    def test_two_branches_cannot_share_a_folder(self):
        self.add("feat/x")
        result = self.wt("add", "feat-x")
        self.assertNotEqual((result.returncode, result.stdout), (0, ""))
        self.assertEqual(result.stdout, "")

    def test_rm_keeps_the_branch_and_refuses_to_lose_work(self):
        path = self.add("feat/x")
        self.assertIn("leave it first", self.wt("rm", "feat/x", cwd=path).stderr)
        (path / "new.txt").touch()
        self.assertNotEqual(self.wt("rm", "feat/x").returncode, 0)
        self.assertTrue(path.is_dir())
        (path / "new.txt").unlink()
        self.assertEqual(self.wt("rm", "feat/x").returncode, 0)
        self.assertFalse(path.exists())
        self.assertIn("feat/x", self.git("branch", "--list", "feat/x"))

    def test_bad_usage(self):
        for args, status in ((("add",), 2), (("rm",), 2), (("nope",), 2), (("add", "-x"), 1),
                             (("add", "a..b"), 1), (("rm", "missing"), 1)):
            with self.subTest(args):
                result = self.wt(*args)
                self.assertEqual((result.returncode, result.stdout), (status, ""))
        self.assertIn("not in a git repo", self.wt(cwd=self.tmp).stderr)
        self.assertIn("usage:", self.wt("--help", cwd=self.tmp).stdout)

    @unittest.skipUnless(shutil.which("tmux"), "tmux is unavailable")
    def test_each_worktree_gets_its_own_tmux_session(self):
        self.addCleanup(self.run_command, "tmux", "kill-server")
        for directory in (self.repo, self.add("feat/x")):
            self.run_command(BIN / "dev-session", directory)   # then fails to attach: no terminal
        sessions = self.run_command("tmux", "list-sessions", "-F", "#{session_name}").stdout
        self.assertEqual(sorted(sessions.splitlines()), ["api", "api-feat-x"])


class AgentRunTest(ScriptTest):
    def setUp(self):
        super().setUp()
        # logs its options, then runs the command after -- like the real one does
        mock = self.mocks / "systemd-run"
        mock.write_text('#!/bin/bash\nwhile [[ "$1" != -- ]]; do echo "$1"; shift; done >"$LOG"\n'
                        'shift\nexec "$@"\n', encoding="utf-8")
        mock.chmod(0o700)

    def agent_run(self, *args, **options):
        return self.run_command(BIN / "agent-run", *args, **options)

    def options(self):
        return self.log.read_text(encoding="utf-8").splitlines()

    def test_passes_through_arguments_input_and_exit_status(self):
        result = self.agent_run("bash", "-c", 'cat; printf "<%s>" "$@"; exit 7', "_", "a b", "$HOME", "--mem",
                                stdin=None, input="in ")
        self.assertEqual((result.returncode, result.stdout), (7, "in <a b><$HOME><--mem>"))
        self.assertTrue({"--user", "--scope", "--expand-environment=no", "MemoryMax=12G",
                         "MemorySwapMax=2G", "OOMPolicy=continue"} <= set(self.options()))

    def test_memory_size(self):
        for args in (("--mem", "6G", "true"), ("--mem=6G", "--", "true")):
            with self.subTest(args):
                self.assertEqual(self.agent_run(*args).returncode, 0)
                self.assertIn("MemoryMax=6G", self.options())

    def test_bad_usage_runs_nothing(self):
        for args, status in (((), 2), (("--mem",), 2), (("--nope", "true"), 2), (("no-such-cmd",), 127)):
            with self.subTest(args):
                self.assertEqual(self.agent_run(*args).returncode, status)
        self.assertIn("usage:", self.agent_run("--help").stdout)
        self.assertFalse(self.log.exists())


class ClaudeSettingsTest(unittest.TestCase):
    def test_example_is_valid_and_not_stowed(self):
        settings = json.loads((ROOT / "claude/settings.example.json").read_text(encoding="utf-8"))
        self.assertTrue(settings["sandbox"]["failIfUnavailable"])
        stowed = (ROOT / "scripts/stow.sh").read_text(encoding="utf-8")
        self.assertNotIn("\n  claude\n", stowed)


if __name__ == "__main__":
    unittest.main()
