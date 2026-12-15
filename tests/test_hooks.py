"""Offline tests for scripts/install-hooks.sh and the pre-commit hook it installs."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class HookTest(unittest.TestCase):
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
        for name in ("install-hooks.sh", "pre-commit"):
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

    def install(self, cwd=None):
        return subprocess.run([(cwd or self.repo) / "scripts/install-hooks.sh"], env=self.env,
                              cwd=self.tmp, timeout=20, capture_output=True, text=True, check=False)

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


if __name__ == "__main__":
    unittest.main()
