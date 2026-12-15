"""Offline tests for sys-update's check that Hyprland is running the config on disk."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "bin/.local/bin"
LOADED = 1_700_000_000
PASS = "no Hyprland config errors"


class LiveConfigTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="dotfiles-test-")
        self.addCleanup(scratch.cleanup)
        self.tmp = Path(scratch.name)
        self.config = self.tmp / ".config/hypr/hyprland.lua"
        self.config.parent.mkdir(parents=True)
        self.config.touch()
        self.changed(LOADED - 60)
        mocks = self.tmp / "bin"
        mocks.mkdir()
        # like Hyprland 0.57: repl empties the error list
        hyprctl = mocks / "hyprctl"
        hyprctl.write_text(f'''#!{shutil.which("bash")}
case "$1" in
  configerrors) cat "$HOME/errors"; exit "$ERRORS_STATUS" ;;
  repl) : > "$HOME/errors"; printf '%s\\n\\n' "$LOADED"; exit "$REPL_STATUS" ;;
  *) exit 1 ;;
esac
''', encoding="utf-8")
        hyprctl.chmod(0o700)
        self.env = {"HOME": str(self.tmp), "PATH": f"{mocks}:{os.environ['PATH']}", "LANG": "C.UTF-8",
                    "XDG_STATE_HOME": str(self.tmp / "state"), "XDG_CACHE_HOME": str(self.tmp / "cache"),
                    "ERRORS_STATUS": "0", "REPL_STATUS": "0", "LOADED": str(LOADED)}

    def changed(self, when):
        os.utime(self.config, (when, when))

    def check(self, errors="\n", **env):
        """(whether it passed, output)"""
        (self.tmp / "errors").write_text(errors, encoding="utf-8")
        # load via watchlist so the real CLI never starts an update or system checks
        script = 'source "$1" watchlist >/dev/null || exit 9\ncheck_live_config\nexit "$((FAILS > 0))"'
        result = subprocess.run(
            [shutil.which("bash"), "--noprofile", "--norc", "-c", script, "fixture", BIN / "sys-update"],
            env={**self.env, **env}, capture_output=True, text=True, timeout=10, check=False)
        self.assertIn(result.returncode, (0, 1), result.stderr)
        self.assertEqual(PASS in result.stdout, result.returncode == 0, result.stdout)
        return result.returncode == 0, result.stdout

    def test_current_config_passes(self):
        self.assertTrue(self.check()[0])

    def test_loaded_in_the_second_it_was_written(self):
        self.changed(LOADED)
        self.assertTrue(self.check()[0])

    def test_file_newer_than_the_loaded_config(self):
        # the failed open of issue 39: Hyprland keeps the old config, and its error is already forgotten
        self.changed(LOADED + 1)
        passed, output = self.check()
        self.assertFalse(passed)
        self.assertIn("hyprctl reload config-only", output)

    def test_file_behind_a_stow_link(self):
        real = self.tmp / "repo.lua"
        real.touch()
        os.utime(real, (LOADED + 1, LOADED + 1))
        self.config.unlink()
        self.config.symlink_to(real)
        self.assertFalse(self.check()[0])

    def test_missing_file(self):
        self.config.unlink()
        self.assertIn("can't read", self.check()[1])

    def test_config_that_stopped_partway(self):
        for env in ({"LOADED": "nil"}, {"LOADED": "error: no lua state", "REPL_STATUS": "7"}):
            with self.subTest(env=env):
                self.assertIn("didn't finish loading", self.check(**env)[1])

    def test_errors_are_shown(self):
        passed, output = self.check("cannot open /fixture/hyprland.lua\n")
        self.assertFalse(passed)
        self.assertIn("cannot open /fixture/hyprland.lua", output)
        self.assertIn("hyprctl reload config-only", output)

    def test_failed_query_is_not_a_pass(self):
        passed, output = self.check("", ERRORS_STATUS="4")
        self.assertFalse(passed)
        self.assertIn("exit 4", output)


if __name__ == "__main__":
    unittest.main()
