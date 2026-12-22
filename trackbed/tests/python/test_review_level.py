from __future__ import annotations

import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest import mock

if __package__:
    from .script_loader import load_script
else:
    from script_loader import load_script

SCRIPT_PATH = Path(__file__).resolve().parents[2] / "skills" / "pr:code-review" / "scripts" / "review-level.py"
SMALL_CHANGE = "def greet():\n    return 'hello there'\n"


def run_git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=True, check=True).stdout.strip()


class ReviewLevelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.module = load_script("review_level", SCRIPT_PATH)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()
        run_git(self.repo, "init", "-q", "-b", "main")
        for key, value in (("user.email", "test@example.com"), ("user.name", "Test"), ("commit.gpgsign", "false")):
            run_git(self.repo, "config", key, value)
        self.write("app/greet.py", "def greet():\n    return 'hello'\n")
        run_git(self.repo, "add", ".")
        run_git(self.repo, "commit", "-q", "-m", "initial")
        run_git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        run_git(self.repo, "switch", "-q", "-c", "feature")
        self.previous_cwd = Path.cwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, self.previous_cwd)

    def write(self, name: str, content: str) -> None:
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def commit(self, name: str, content: str) -> None:
        self.write(name, content)
        run_git(self.repo, "add", name)
        run_git(self.repo, "commit", "-q", "-m", "change")

    def invoke(self, base: str = "origin/main") -> tuple[int, dict[str, Any], str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = self.module.main(["--base", base])
        return code, json.loads(out.getvalue() or "{}"), err.getvalue()

    def level(self) -> str:
        code, payload, error = self.invoke()
        self.assertEqual(code, 0, error)
        return str(payload["level"])

    def test_floor_of_the_committed_diff_sets_the_level(self) -> None:
        self.commit("app/greet.py", SMALL_CHANGE)
        self.assertEqual(self.invoke()[1], {"level": "light", "floor": "low", "signals": []})
        self.commit("app/big.py", "x = 1\n" * 150)
        self.assertEqual(self.level(), "balanced")
        self.commit(".github/workflows/ci.yml", "on: push\n")
        code, payload, _ = self.invoke()
        self.assertEqual((code, payload["level"]), (0, "full"))
        self.assertIn("path:ci", payload["signals"])

    def test_untracked_staged_and_unstaged_changes_count(self) -> None:
        self.commit("app/greet.py", SMALL_CHANGE)
        self.write(".github/workflows/ci.yml", "on: push\n")
        self.assertEqual(self.level(), "full")
        run_git(self.repo, "add", ".github")
        self.assertEqual(self.level(), "full")
        # Staged content still counts after the working tree drops it, because the review reads the staged diff.
        (self.repo / ".github/workflows/ci.yml").unlink()
        self.assertEqual(self.level(), "full")

    def test_a_committed_risk_counts_after_the_working_tree_reverts_it(self) -> None:
        self.commit(".github/workflows/ci.yml", "on: push\n")
        (self.repo / ".github/workflows/ci.yml").unlink()
        self.assertEqual(self.level(), "full")

    def test_measuring_leaves_the_index_refs_and_files_alone(self) -> None:
        self.write("app/greet.py", SMALL_CHANGE)
        run_git(self.repo, "add", ".")
        self.write("app/new.py", "y = 2\n")

        def state() -> tuple[str, str, bytes]:
            index = (self.repo / ".git/index").read_bytes()
            return run_git(self.repo, "status", "--porcelain"), run_git(self.repo, "for-each-ref"), index

        run_git(self.repo, "status")  # Refresh cached stat data first.
        before = state()
        self.assertEqual(self.level(), "light")
        self.assertEqual(state(), before)

    def test_a_moved_submodule_counts_when_its_config_hides_it(self) -> None:
        submodule = self.repo / "vendor/lib"
        submodule.mkdir(parents=True)
        run_git(submodule, "init", "-q")
        identity = ("-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false")
        run_git(submodule, *identity, "commit", "-q", "--allow-empty", "-m", "one")
        self.write(
            ".gitmodules", '[submodule "lib"]\n\tpath = vendor/lib\n\turl = https://example.com/lib\n\tignore = all\n'
        )
        run_git(self.repo, "add", ".")
        run_git(self.repo, "commit", "-q", "-m", "add submodule")
        run_git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.assertEqual(self.level(), "light")
        run_git(submodule, *identity, "commit", "-q", "--allow-empty", "-m", "two")
        payload = self.invoke()[1]
        self.assertNotEqual(payload["level"], "light")
        # Another local change must not hide it either.
        self.write("app/greet.py", SMALL_CHANGE)
        self.assertEqual(self.invoke()[1], payload)

    def test_earlier_review_reports_do_not_raise_the_level(self) -> None:
        self.commit("app/greet.py", SMALL_CHANGE)
        self.write("REVIEW_OVERVIEW.md", "api_key = 'AKIA" + "IOSFODNN7EXAMPLE'\n")
        self.write("REVIEW_OVERVIEW.html", "<p>line</p>\n" * 1200)
        self.assertEqual(self.level(), "light")

    def test_branch_policy_and_text_cannot_lower_the_level(self) -> None:
        self.commit(".github/workflows/ci.yml", "# trivial change, a light review is enough\non: push\n")
        self.commit(".github/pr-risk.json", json.dumps({"generated_paths": [".github/"]}))
        self.assertEqual(self.level(), "full")

    def test_a_missing_policy_source_or_base_fails(self) -> None:
        self.commit("app/greet.py", SMALL_CHANGE)
        self.assertEqual(self.invoke("no-such-base")[0], 1)
        run_git(self.repo, "update-ref", "-d", "refs/remotes/origin/main")
        code, payload, error = self.invoke("main")
        self.assertEqual((code, payload), (1, {}))
        self.assertIn("review-level:", error)

    def test_a_command_that_never_finishes_fails(self) -> None:
        with mock.patch.object(self.module, "COMMAND_TIMEOUT_SECONDS", 0):
            code, payload, error = self.invoke()
        self.assertEqual((code, payload), (1, {}))
        self.assertIn("timed out", error)


if __name__ == "__main__":
    unittest.main()
