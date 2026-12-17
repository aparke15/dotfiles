"""Offline tests for scripts/install-hooks.sh and the hooks it installs."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class RepoCase(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="dotfiles-test-", dir="/tmp")
        self.addCleanup(scratch.cleanup)
        self.tmp = Path(scratch.name).resolve()
        self.mocks = self.tmp / "bin"
        self.log = self.tmp / "log"
        self.repo = self.tmp / "my repo"
        self.hook = self.repo / ".git/hooks/pre-commit"
        (self.repo / "scripts").mkdir(parents=True)
        self.mocks.mkdir()
        self.env = {"HOME": str(self.tmp), "PATH": f"{self.mocks}:{os.environ['PATH']}",
                    "GIT_CONFIG_NOSYSTEM": "1", "LOG": str(self.log)}
        for role in ("AUTHOR", "COMMITTER"):
            self.env[f"GIT_{role}_NAME"] = "Test"
            self.env[f"GIT_{role}_EMAIL"] = "test@example.com"
        for name in ("install-hooks.sh", "pre-commit", "reload-hyprland"):
            shutil.copy2(SCRIPTS / name, self.repo / "scripts" / name)
        self.script(self.repo / "scripts/check.sh",
                    'echo "check $PWD ${GIT_DIR:-unset} ${GIT_INDEX_FILE:-unset}" >>"$LOG"')
        self.script(self.mocks / "gitleaks", 'echo "gitleaks $*" >>"$LOG"')
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-qm", "start")

    def script(self, path, body):
        path.write_text(f"#!/bin/bash\n{body}\n", encoding="utf-8")
        path.chmod(0o700)

    def git(self, *args, cwd=None, check=True):
        result = subprocess.run(["git", *args], cwd=cwd or self.repo, env=self.env, timeout=20,
                                capture_output=True, text=True, check=False)
        if check:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def install(self, *names, cwd=None):
        return subprocess.run([(cwd or self.repo) / "scripts/install-hooks.sh", *names], env=self.env,
                              cwd=self.tmp, timeout=20, capture_output=True, text=True, check=False)


class HookTest(RepoCase):
    def commit(self, cwd=None):
        return self.git("commit", "--allow-empty", "-m", "change", cwd=cwd, check=False)

    def test_hook_scans_for_secrets_then_checks_without_git_variables(self):
        self.assertEqual(self.install().returncode, 0)
        self.assertEqual(self.commit().returncode, 0)
        self.assertEqual(self.log.read_text(encoding="utf-8").splitlines(),
                         ["gitleaks git --pre-commit --staged --redact --verbose --no-banner",
                          f"check {self.repo} unset unset"])

    def test_a_leak_or_a_failed_check_blocks_the_commit(self):
        self.install()
        for path in (self.mocks / "gitleaks", self.repo / "scripts/check.sh"):
            with self.subTest(path.name):
                before = path.read_text(encoding="utf-8")
                self.script(path, "exit 1")
                self.assertNotEqual(self.commit().returncode, 0)
                path.write_text(before, encoding="utf-8")
        self.assertEqual(self.commit().returncode, 0)

    def test_one_install_covers_every_worktree(self):
        other = self.tmp / "other tree"
        self.git("worktree", "add", "-q", "-b", "other", other)
        self.assertEqual(self.install(cwd=other).returncode, 0)
        self.assertTrue(self.hook.is_file())
        for tree in (self.repo, other):
            self.log.unlink(missing_ok=True)
            self.assertEqual(self.commit(cwd=tree).returncode, 0)
            self.assertIn(f"check {tree} unset", self.log.read_text(encoding="utf-8"))

    def test_installing_again_changes_nothing(self):
        self.install()
        before = self.hook.read_bytes()
        result = self.install()
        self.assertEqual((result.returncode, self.hook.read_bytes()), (0, before))
        self.assertIn("already installed", result.stdout)

    def test_keeps_an_existing_hook(self):
        self.hook.parent.mkdir(exist_ok=True)
        self.hook.write_text("mine\n", encoding="utf-8")
        result = self.install()
        self.assertEqual((result.returncode, self.hook.read_text(encoding="utf-8")), (1, "mine\n"))
        self.hook.unlink()
        self.hook.symlink_to("missing")
        self.assertEqual(self.install().returncode, 1)
        self.assertEqual(os.readlink(self.hook), "missing")

    def test_refuses_when_hooks_live_elsewhere(self):
        self.git("config", "core.hooksPath", str(self.tmp / "shared"))
        result = self.install()
        self.assertEqual(result.returncode, 1)
        self.assertIn("core.hooksPath", result.stderr)
        self.assertFalse((self.tmp / "shared").exists())

    def test_installs_only_the_named_hooks(self):
        self.assertEqual(self.install("post-merge").returncode, 0)
        self.assertTrue((self.hook.parent / "post-merge").is_file())
        self.assertFalse(self.hook.exists())
        self.assertEqual(self.install("pre-push").returncode, 2)

    def test_an_existing_hook_does_not_stop_the_others(self):
        self.hook.parent.mkdir(exist_ok=True)
        self.hook.write_text("mine\n", encoding="utf-8")
        self.assertEqual(self.install().returncode, 1)
        self.assertTrue((self.hook.parent / "post-merge").is_file())


class ReloadTest(RepoCase):
    """Real pulls into the checkout ~/.config/hypr links to, with hyprctl mocked."""

    CONFIG = "hypr/.config/hypr/hyprland.lua"
    RELOAD = "hyprctl -i fixture reload config-only"

    def setUp(self):
        super().setUp()
        (self.repo / self.CONFIG).parent.mkdir(parents=True)
        self.change(self.repo, self.CONFIG, "old")
        self.upstream = self.tmp / "upstream"
        self.git("clone", "-q", self.repo, self.upstream)
        branch = self.git("branch", "--show-current").stdout.strip()
        self.git("remote", "add", "origin", self.upstream)
        self.git("fetch", "-q", "origin")
        self.git("branch", "-q", "-u", f"origin/{branch}")
        (self.tmp / ".config").mkdir()
        (self.tmp / ".config/hypr").symlink_to(self.repo / "hypr/.config/hypr")
        self.hyprctl()
        self.script(self.mocks / "jq", "cat")   # the mocked hyprctl already prints bare names
        self.env.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
        self.assertEqual(self.install("post-merge", "post-rewrite").returncode, 0)

    def hyprctl(self, sessions="fixture", status=0):
        self.script(self.mocks / "hyprctl",
                    f'[[ "$1" == instances ]] && {{ echo "{sessions}"; exit; }}\n'
                    f'echo "hyprctl $* $(<"$HOME/.config/hypr/hyprland.lua")" >>"$LOG"\nexit {status}')

    def change(self, repo, path, text):
        (repo / path).write_text(text, encoding="utf-8")
        self.git("add", path, cwd=repo)
        self.git("commit", "-qm", "change", cwd=repo)

    def pull(self, *args, cwd=None):
        """(git's messages, the reloads)"""
        result = self.git("pull", "-q", *(args or ["--ff-only"]), cwd=cwd)
        return result.stderr, self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def test_pull_that_changes_the_config_reloads_the_new_one(self):
        self.change(self.upstream, self.CONFIG, "new")
        self.assertEqual(self.pull()[1], [f"{self.RELOAD} new"])

    def test_rebasing_pull_reloads(self):
        self.change(self.repo, "local", "mine")
        self.change(self.upstream, self.CONFIG, "new")
        self.assertEqual(self.pull("--rebase")[1], [f"{self.RELOAD} new"])

    def test_plain_pull_with_our_gitconfig(self):
        # rebase + autostash, with an uncommitted change in the way
        self.git("config", "pull.rebase", "true")
        self.git("config", "rebase.autoStash", "true")
        (self.repo / "scripts/check.sh").write_text("edited", encoding="utf-8")
        self.change(self.upstream, self.CONFIG, "new")
        self.assertEqual(self.pull("--quiet")[1], [f"{self.RELOAD} new"])

    def test_other_changes_do_not_reload(self):
        self.change(self.upstream, "other", "new")
        self.assertEqual(self.pull()[1], [])

    def test_a_worktree_the_desktop_does_not_use(self):
        other = self.tmp / "other tree"
        self.git("worktree", "add", "-q", "-b", "other", other)
        self.change(self.upstream, self.CONFIG, "new")
        self.git("pull", "-q", "--ff-only", "origin", "HEAD", cwd=other)
        self.assertEqual((other / self.CONFIG).read_text(encoding="utf-8"), "new")
        self.assertFalse(self.log.exists())

    def test_no_running_session(self):
        self.hyprctl(sessions="")
        self.change(self.upstream, self.CONFIG, "new")
        self.assertEqual(self.pull(), ("", []))

    def test_failed_reload_says_what_to_run(self):
        self.hyprctl(status=1)
        self.change(self.upstream, self.CONFIG, "new")
        self.assertIn("run: hyprctl reload config-only", self.pull()[0])


if __name__ == "__main__":
    unittest.main()
