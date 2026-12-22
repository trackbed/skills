"""Check that only a complete protected-branch report is accepted."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/lib"))

import branch_roles  # noqa: E402


class BranchRolesTests(unittest.TestCase):
    def read(self, returncode, stdout=b"", stderr=b""):
        result = subprocess.CompletedProcess([], returncode, stdout, stderr)
        with patch.object(branch_roles, "run", return_value=result):
            return branch_roles.read_protected_branches(timeout=5)

    def test_the_script_runs_in_the_given_directory_with_the_flags(self):
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run(["git", "init", "-q", directory], check=True)
            subprocess.run(["git", "-C", directory, "config", "trackbed.baseBranch", "workbench"], check=True)
            flags = ("--protect-develop", "--local-only")
            names = branch_roles.read_protected_branches(*flags, cwd=directory, timeout=30)
        self.assertLessEqual({"main", "master", "develop", "workbench"}, names)

    def test_a_failed_script_reports_its_reason(self):
        with self.assertRaisesRegex(ValueError, "^no origin remote$"):
            self.read(1, stderr=b"no origin\nremote\n")
        with self.assertRaisesRegex(ValueError, "^resolve-branch-roles.sh exited 7$"):
            self.read(7)

    def test_an_incomplete_report_is_refused(self):
        for report in (
            b"",
            b"not json",
            b"\xff",
            b"[]",
            b"{}",
            b'{"protected_branches": null}',
            b'{"protected_branches": "main"}',
            b'{"protected_branches": []}',
            b'{"protected_branches": ["main", ""]}',
            b'{"protected_branches": ["main", 1]}',
        ):
            with self.subTest(report=report), self.assertRaisesRegex(ValueError, "malformed protected branches"):
                self.read(0, report)


if __name__ == "__main__":
    unittest.main()
