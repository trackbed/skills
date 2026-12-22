"""Exercise the Git operation gate used by the rebase CLI and Python preflights."""

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

LIB = Path(__file__).resolve().parents[2] / "scripts" / "lib"
sys.path.insert(0, str(LIB))
import git_operations  # noqa: E402


class GitOperationTests(unittest.TestCase):
    def check(self, worktree: Path) -> tuple[int, str]:
        output = io.StringIO()
        with patch.object(sys, "argv", ["git_operations.py", str(worktree)]), redirect_stderr(output):
            return git_operations.main(), output.getvalue()

    def test_cli_checks_the_selected_worktree(self):
        with tempfile.TemporaryDirectory(prefix="git operation ") as directory:
            root = Path(directory) / "repo"
            linked = Path(directory) / "linked worktree"
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.invalid",
                    "-c",
                    "commit.gpgsign=false",
                    "commit",
                    "-qm",
                    "Base",
                    "--allow-empty",
                ],
                cwd=root,
                check=True,
            )
            subprocess.run(["git", "worktree", "add", "-qb", "linked", str(linked)], cwd=root, check=True)
            marker = subprocess.check_output(
                ["git", "rev-parse", "--path-format=absolute", "--git-path", "BISECT_LOG"], cwd=linked, text=True
            ).rstrip("\n")
            Path(marker).touch()
            self.assertEqual(self.check(root), (0, ""))
            status, message = self.check(linked)
            self.assertEqual(status, 3)
            self.assertIn("bisect", message)
            safe_path = subprocess.run(
                [sys.executable, str(LIB / "git_operations.py"), str(linked)],
                env={**os.environ, "PYTHONSAFEPATH": "1"},
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(safe_path.returncode, status, safe_path.stderr)
            self.assertEqual(safe_path.stderr, message)

    def test_cli_stops_when_git_cannot_check_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            status, message = self.check(Path(directory))
        self.assertEqual(status, 2)
        self.assertIn("rev-parse --git-path failed", message)

    def test_reftable_operation_heads_are_checked_as_exact_refs(self):
        for operation, marker in (("cherry-pick", "CHERRY_PICK_HEAD"), ("revert", "REVERT_HEAD")):
            with self.subTest(operation=operation), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)

                def git(*args: str, check: bool = True, cwd: Path = root):
                    return subprocess.run(["git", *args], cwd=cwd, check=check, capture_output=True, text=True)

                init = git("init", "-qb", "main", "--ref-format=reftable", check=False)
                if init.returncode == 129 and "ref-format" in init.stderr:
                    self.skipTest("Git lacks reftable support")
                self.assertEqual(init.returncode, 0, init.stderr)
                git("config", "user.name", "Fixture")
                git("config", "user.email", "fixture@example.invalid")
                git("config", "commit.gpgsign", "false")
                file = root / "tracked.txt"
                file.write_text("base\n")
                git("add", "tracked.txt")
                git("commit", "-qm", "Base")
                git("branch", marker)
                if operation == "cherry-pick":
                    git("branch", "other")
                    git("commit", "-qm", "Empty change", "--allow-empty")
                    git("switch", "-q", "other")
                    args: tuple[str, ...] = ("cherry-pick", "main")
                else:
                    file.write_text("first\n")
                    git("commit", "-qam", "First change")
                    file.write_text("second\n")
                    git("commit", "-qam", "Second change")
                    args = ("revert", "--no-edit", "HEAD^")
                self.assertEqual(self.check(root), (0, ""))
                self.assertNotEqual(git(*args, check=False).returncode, 0)
                if operation == "revert":
                    file.write_text("resolved\n")
                    git("add", "tracked.txt")
                self.assertEqual(git("ls-files", "--unmerged").stdout, "")
                self.assertFalse((root / ".git" / marker).exists())
                self.assertFalse((root / ".git" / "sequencer").exists())
                self.assertEqual(git_operations.git_operations(root), [operation])

    def test_malformed_path_output_is_an_error(self):
        result = subprocess.CompletedProcess(["git"], 0, b".git/sequencer\n", b"")
        with patch.object(git_operations, "run_bounded", return_value=result):
            with self.assertRaisesRegex(ValueError, "unexpected paths"):
                git_operations.git_operations(Path.cwd())

    def test_git_timeout_is_an_error(self):
        with patch.object(git_operations, "run_bounded", side_effect=subprocess.TimeoutExpired(["git"], 60)):
            with self.assertRaisesRegex(ValueError, "timed out"):
                git_operations.git_operations(Path.cwd())

    def test_reftable_ref_lookup_failure_is_an_error(self):
        paths = [f".git/{marker}" for marker in git_operations.OPERATION_MARKERS]
        output = "\n".join([*paths, "reftable", ""]).encode()
        results = [
            subprocess.CompletedProcess(["git"], 0, output, b""),
            subprocess.CompletedProcess(["git"], 1, b"", b"unable to read ref"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(git_operations, "run_bounded", side_effect=results):
                status, message = self.check(Path(directory))
        self.assertEqual(status, 2)
        self.assertIn("unable to read ref", message)

    def test_marker_inspection_failure_is_an_error(self):
        paths = [f".git/{marker}" for marker in git_operations.OPERATION_MARKERS]
        output = "\n".join([*paths, "files", ""]).encode()
        result = subprocess.CompletedProcess(["git"], 0, output, b"")
        with (
            patch.object(git_operations, "run_bounded", return_value=result),
            patch.object(Path, "lstat", side_effect=PermissionError(13, "Permission denied")),
        ):
            with self.assertRaisesRegex(ValueError, "Could not inspect Git operation marker"):
                git_operations.git_operations(Path.cwd())
