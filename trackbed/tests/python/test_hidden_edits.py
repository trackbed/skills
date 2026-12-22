"""Check edits that git status hides against real repositories, and that an unreadable state is never clean."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

LIB = Path(__file__).resolve().parents[2] / "scripts/lib"
sys.path.insert(0, str(LIB))

import hidden_edits  # noqa: E402

FLAGS = ("--assume-unchanged", "--skip-worktree")


class HiddenEditsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="trackbed hidden edits ")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.repo = self.create("repo")

    def create(self, name):
        repo = self.root / name
        (repo / "nested").mkdir(parents=True)
        self.git("init", "-q", cwd=repo)
        for path in ("visible.txt", "hidden\n[*].txt", "nested/other.txt"):
            (repo / path).write_text("one\n")
        self.git("add", ".", cwd=repo)
        self.git("commit", "-qm", "Base", cwd=repo)
        return repo

    def git(self, *args, cwd=None):
        identity = ("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false")
        command = ["git", *identity, "-c", "protocol.file.allow=always", *args]
        return subprocess.run(command, cwd=cwd or self.repo, check=True, capture_output=True).stdout

    def cli(self, *args, cwd=None):
        command = [sys.executable, str(LIB / "hidden_edits.py"), *args]
        return subprocess.run(command, cwd=cwd or self.root, capture_output=True, text=True, check=False)

    def test_an_edit_is_found_under_either_flag_without_changing_the_index(self):
        path = self.repo / "hidden\n[*].txt"
        for flag in FLAGS:
            with self.subTest(flag=flag):
                self.git("update-index", flag, "--", path.name)
                self.assertFalse(hidden_edits.has_hidden_edits(self.repo))
                index = (self.repo / ".git/index").read_bytes()
                # The same size, so only the content can show the edit.
                path.write_text("two\n")
                for every_path in (False, True):
                    self.assertTrue(hidden_edits.has_hidden_edits(self.repo, every_path=every_path))
                self.assertEqual((self.repo / ".git/index").read_bytes(), index)
                self.assertEqual(sorted(entry.name for entry in (self.repo / ".git").glob("*index*")), ["index"])
                self.git("update-index", flag.replace("--", "--no-", 1), "--", path.name)
                self.git("checkout", "--", ".")

    def test_a_missing_path_counts_only_when_assumed_unchanged(self):
        path = self.repo / "nested/other.txt"
        for flag, expected in zip(FLAGS, (True, False), strict=True):
            with self.subTest(flag=flag):
                self.git("update-index", flag, "--", "nested/other.txt")
                path.unlink()
                path.parent.rmdir()
                self.assertIs(hidden_edits.has_hidden_edits(self.repo), expected)
                self.git("update-index", flag.replace("--", "--no-", 1), "--", "nested/other.txt")
                self.git("checkout", "--", ".")

    def test_a_visible_edit_is_not_a_hidden_edit(self):
        self.git("update-index", "--skip-worktree", "--", "nested/other.txt")
        (self.repo / "visible.txt").write_text("a visible edit\n")
        self.assertFalse(hidden_edits.has_hidden_edits(self.repo))

    def test_a_subdirectory_checks_the_whole_worktree(self):
        self.git("update-index", "--skip-worktree", "--", "visible.txt")
        (self.repo / "visible.txt").write_text("an edit above the directory\n")
        self.assertTrue(hidden_edits.has_hidden_edits(self.repo / "nested"))

    def test_every_path_compares_content_and_ignored_submodules(self):
        self.git("submodule", "add", "-q", str(self.create("source")), "module")
        self.git("commit", "-qam", "Add a submodule")
        self.git("config", "submodule.module.ignore", "all")
        self.git("update-index", "--assume-unchanged", "--", "nested/other.txt")
        os.utime(self.repo / "nested/other.txt", (1, 1))
        self.assertFalse(hidden_edits.has_hidden_edits(self.repo, every_path=True))
        (self.repo / "module/visible.txt").write_text("an edit in the submodule\n")
        self.assertEqual(self.git("status", "--porcelain"), b"")
        self.assertTrue(hidden_edits.has_hidden_edits(self.repo, every_path=True))

    def test_a_failed_git_command_is_an_error(self):
        self.git("update-index", "--skip-worktree", "--", "visible.txt")
        run = hidden_edits.run
        steps = (
            "--show-toplevel",
            "ls-files",
            "--git-path",
            "--no-assume-unchanged",
            "--no-skip-worktree",
            "diff-files",
        )
        for step in steps:

            def failing(argv, timeout, input=None, step=step):
                if step in argv:
                    return subprocess.CompletedProcess(argv, 128, b"", b"fatal: broken")
                return run(argv, timeout, input)

            with self.subTest(step=step), patch.object(hidden_edits, "run", failing):
                with self.assertRaisesRegex(ValueError, "failed: fatal: broken"):
                    hidden_edits.has_hidden_edits(self.repo)

    def test_an_uncopyable_index_or_uninspectable_path_is_an_error(self):
        self.git("update-index", "--skip-worktree", "--", "visible.txt")
        for target in ("shutil.copy2", "tempfile.TemporaryDirectory", "pathlib.Path.lstat"):
            with self.subTest(target=target), patch(target, side_effect=PermissionError(13, "Permission denied")):
                with self.assertRaisesRegex(ValueError, "Permission denied"):
                    hidden_edits.has_hidden_edits(self.repo)

    def test_cli_exit_codes(self):
        self.git("update-index", "--skip-worktree", "--", "visible.txt")
        self.assertEqual(self.cli(str(self.repo)).returncode, 0)
        (self.repo / "visible.txt").write_text("a hidden edit\n")
        self.assertEqual(self.cli(str(self.repo)).returncode, 3)
        self.assertEqual(self.cli("--every-path", cwd=self.repo).returncode, 3)
        (self.repo / ".git/index").write_bytes(b"broken")
        for path in (self.repo, self.root / "missing"):
            with self.subTest(path=path.name):
                result = self.cli(str(path))
                self.assertEqual(result.returncode, 2)
                self.assertIn("failed:", result.stderr)


if __name__ == "__main__":
    unittest.main()
