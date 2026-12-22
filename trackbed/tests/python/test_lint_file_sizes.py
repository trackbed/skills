from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from lint_skill_contracts.checks.file_sizes import check_file_sizes  # noqa: E402
from lint_skill_contracts.checks.types import CheckResult  # noqa: E402


class FileSizeTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def check(self, lines: int, **fields: object) -> CheckResult:
        """Check one file of `lines` lines against a budget that warns at 10 lines."""
        (self.root / "code.py").write_text("x\n" * lines, encoding="utf-8")
        budget = {"name": "code", "globs": ["*.py"], "warn_lines": 10, "baseline": {}, "excluded": [], **fields}
        return check_file_sizes(self.root, [budget])

    def test_a_file_may_grow_by_the_allowance_and_no_further(self) -> None:
        for baseline, limit, source in (
            ({"code.py": 20}, 25, "its baseline of 20"),
            ({}, 15, "the warning threshold of 10"),
        ):
            with self.subTest(baseline=baseline):
                within = self.check(limit, baseline=baseline, growth_allowance=5)
                self.assertEqual((len(within.warnings), within.failures), (1, []))
                beyond = self.check(limit + 1, baseline=baseline, growth_allowance=5)
                self.assertEqual(beyond.warnings, [])
                self.assertEqual(len(beyond.failures), 1)
                self.assertIn(f"code.py has {limit + 1} lines, more than 5 above {source}; split", beyond.failures[0])

    def test_a_budget_without_an_allowance_only_warns(self) -> None:
        result = self.check(1000, baseline={"code.py": 20})
        self.assertEqual(result.failures, [])
        self.assertEqual(
            result.warnings,
            ["mechanical: code size baseline: code.py has 1000 lines (980 lines above baseline 20; warn at 10)"],
        )

    def test_describes_each_state_of_a_recorded_file(self) -> None:
        for lines, expected in (
            (21, "has 21 lines (1 line above baseline 20; warn at 10)"),
            (20, "has 20 lines (at baseline 20; warn at 10)"),
            (18, "has 18 lines (2 lines below baseline 20; lower the baseline; warn at 10)"),
            (9, "baseline can be removed: code.py has 9 lines (warn at 10)"),
        ):
            with self.subTest(lines=lines):
                result = self.check(lines, baseline={"code.py": 20}, growth_allowance=5)
                self.assertEqual((len(result.warnings), result.failures), (1, []))
                self.assertIn(expected, result.warnings[0])

    def test_small_and_excluded_files_are_left_alone(self) -> None:
        self.assertEqual(self.check(9, growth_allowance=0), CheckResult())
        self.assertEqual(self.check(99, excluded=["code.py"], growth_allowance=0), CheckResult())

    def test_reports_a_baseline_for_a_file_that_is_gone(self) -> None:
        self.assertEqual(
            self.check(1, baseline={"old.py": 20}).warnings,
            ["mechanical: code size baseline is not discovered: old.py; remove or fix the entry"],
        )

    def test_a_malformed_budget_fails(self) -> None:
        for field, value in (
            ("name", ""),
            ("globs", []),
            ("warn_lines", 0),
            ("warn_lines", True),
            ("baseline", {"code.py": 0}),
            ("excluded", [1]),
            ("growth_allowance", -1),
            ("growth_allowance", "5"),
        ):
            with self.subTest(field=field, value=value):
                result = self.check(1, **{field: value})
                self.assertEqual(len(result.failures), 1)
                self.assertIn("file line budget entries require", result.failures[0])
        self.assertEqual(check_file_sizes(self.root, {}).failures, ["mechanical: file_line_budgets must be an array"])
        self.assertEqual(
            check_file_sizes(self.root, ["code"]).failures,
            ["mechanical: each file_line_budgets entry must be an object"],
        )


if __name__ == "__main__":
    unittest.main()
