#!/usr/bin/env python3
"""Offline self-update tests: real temporary Git repositories, no GitHub calls."""
import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import discuss as d


@unittest.skipUnless(shutil.which("git"), "Git is required for update integration tests")
class UpdateTests(unittest.TestCase):
    def git(self, root, *args):
        result = subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.origin = base / "origin.git"
        self.seed = base / "publisher"
        self.root = base / "installed skill"
        self.origin.mkdir()
        self.git(self.origin, "init", "--bare")
        self.seed.mkdir()
        self.git(self.seed, "init", "-b", "main")
        self.configure(self.seed)
        (self.seed / "SKILL.md").write_text("original", encoding="utf-8")
        self.commit(self.seed, "initial")
        self.git(self.seed, "remote", "add", "origin", str(self.origin))
        self.git(self.seed, "push", "-u", "origin", "main")
        self.git(base, "clone", "--branch", "main", str(self.origin), str(self.root))
        self.configure(self.root)
        self.before = self.git(self.root, "rev-parse", "HEAD")
        self.fake_script = str(self.root / "scripts" / "discuss.py")
        self.real_update_git = d.update_git

    def configure(self, root):
        self.git(root, "config", "user.name", "Update Test")
        self.git(root, "config", "user.email", "update-test@example.invalid")
        self.git(root, "config", "commit.gpgsign", "false")

    def commit(self, root, message):
        self.git(root, "add", ".")
        self.git(root, "commit", "-m", message)

    def publish(self):
        (self.seed / "SKILL.md").write_text("updated", encoding="utf-8")
        self.commit(self.seed, "new release")
        self.git(self.seed, "push", "origin", "main")
        return self.git(self.seed, "rev-parse", "HEAD")

    def run_update(self, official=True):
        def local_git(root, *args):
            # Only replace URL validation; fetch/merge operate on the real local origin.
            if official and args == ("remote", "get-url", "origin"):
                return "https://github.com/zachzhao2046/discuss.git"
            return self.real_update_git(root, *args)
        output = io.StringIO()
        with mock.patch.object(d, "__file__", self.fake_script), \
                mock.patch.object(d, "update_git", side_effect=local_git), \
                contextlib.redirect_stdout(output):
            d.cmd_update()
        return output.getvalue()

    def test_fast_forward_updates_installation_not_cwd(self):
        expected = self.publish()
        cwd = os.getcwd()
        try:
            os.chdir(self.seed)
            output = self.run_update()
        finally:
            os.chdir(cwd)
        self.assertEqual(self.git(self.root, "rev-parse", "HEAD"), expected)
        self.assertIn("Updated discuss:", output)
        self.assertEqual((self.root / "SKILL.md").read_text(encoding="utf-8"), "updated")
        self.assertEqual(self.git(self.root, "status", "--porcelain"), "")

    def test_already_current(self):
        self.assertIn("Already up to date:", self.run_update())

    def test_modified_and_untracked_files_are_preserved(self):
        for name in ("SKILL.md", "untracked.txt"):
            with self.subTest(name=name):
                target = self.root / name
                target.write_text("keep local", encoding="utf-8")
                with self.assertRaises(SystemExit):
                    self.run_update()
                self.assertEqual(target.read_text(encoding="utf-8"), "keep local")
                if name == "SKILL.md":
                    self.git(self.root, "restore", "SKILL.md")
        self.assertEqual(self.git(self.root, "rev-parse", "HEAD"), self.before)

    def test_ahead_or_diverged_commits_are_preserved(self):
        (self.root / "local.txt").write_text("keep commit", encoding="utf-8")
        self.commit(self.root, "local work")
        local = self.git(self.root, "rev-parse", "HEAD")
        for diverged in (False, True):
            if diverged:
                self.publish()
            with self.subTest(diverged=diverged), self.assertRaises(SystemExit):
                self.run_update()
            self.assertEqual(self.git(self.root, "rev-parse", "HEAD"), local)

    def test_ignored_local_file_is_not_overwritten(self):
        # A future release adding an ignored local path must not destroy local data.
        (self.root / ".git" / "info" / "exclude").write_text("private.txt\n", encoding="utf-8")
        local = self.root / "private.txt"
        local.write_text("keep private data", encoding="utf-8")
        (self.seed / "private.txt").write_text("upstream file", encoding="utf-8")
        self.commit(self.seed, "add previously ignored path")
        self.git(self.seed, "push", "origin", "main")
        with self.assertRaises(SystemExit):
            self.run_update()
        self.assertEqual(local.read_text(encoding="utf-8"), "keep private data")
        self.assertEqual(self.git(self.root, "rev-parse", "HEAD"), self.before)

    def test_nonofficial_origin_is_rejected(self):
        with self.assertRaises(SystemExit):
            self.run_update(official=False)

    def test_no_upstream_is_rejected(self):
        self.git(self.root, "branch", "--unset-upstream")
        with self.assertRaises(SystemExit):
            self.run_update()

    def test_detached_head_is_rejected(self):
        self.git(self.root, "checkout", "--detach", "HEAD")
        with self.assertRaises(SystemExit):
            self.run_update()

    def test_non_git_installation_is_rejected(self):
        with mock.patch.object(d, "__file__", str(Path(self.tmp.name) / "zip" / "scripts" / "discuss.py")):
            with self.assertRaises(SystemExit):
                d.cmd_update()


class UpdateCommandTests(unittest.TestCase):
    def test_update_does_not_load_configuration(self):
        with mock.patch.object(d, "cmd_update") as update, \
                mock.patch.object(d, "load_config", side_effect=AssertionError("must not read config")):
            self.assertEqual(d.main(["update"]), 0)
            update.assert_called_once_with()

    def test_git_missing_and_timeout_are_reported(self):
        for error in (FileNotFoundError(), subprocess.TimeoutExpired("git", 120)):
            with self.subTest(error=type(error).__name__), \
                    mock.patch.object(d.subprocess, "run", side_effect=error), \
                    self.assertRaises(SystemExit):
                d.update_git(Path("."), "fetch", "origin")

    def test_git_failure_is_reported(self):
        result = subprocess.CompletedProcess([], 1, "", "network unavailable")
        with mock.patch.object(d.subprocess, "run", return_value=result), self.assertRaises(SystemExit):
            d.update_git(Path("."), "fetch", "origin")


if __name__ == "__main__":
    unittest.main()
