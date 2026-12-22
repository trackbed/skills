"""Exercise the docstring rule for long functions with small source trees."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from typing import cast

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from lint_skill_contracts.checks.function_docs import check_function_docs  # noqa: E402
from lint_skill_contracts.checks.types import CheckResult, LintContext  # noqa: E402
from lint_skill_contracts.registry_types import Registry  # noqa: E402

SECTION = {"globs": ["scripts/**/*.py"], "min_lines": 4}


class FunctionDocsTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / "scripts").mkdir()

    def check(self, source: str = "", section: object = SECTION) -> CheckResult:
        (self.root / "scripts/run.py").write_text(source, encoding="utf-8")
        registry = {} if section is None else {"function_docs": section}
        return check_function_docs(LintContext(self.root, cast(Registry, registry), {}))

    def test_a_long_function_without_a_docstring_fails_at_any_depth(self) -> None:
        source = "class A:\n    async def b(self):\n        x = 1\n        y = 2\n        return x + y\n"
        self.assertEqual(
            self.check(source).failures,
            [
                "function docs: scripts/run.py:2 b has 4 lines and no docstring; say what it returns "
                "and when it fails, or split it"
            ],
        )

    def test_short_and_documented_functions_pass(self) -> None:
        self.assertEqual(self.check("def a():\n    x = 1\n    return x\n"), CheckResult())
        self.assertEqual(self.check('def a():\n    """Return one."""\n    x = 1\n    return x\n'), CheckResult())

    def test_a_file_that_cannot_be_parsed_fails(self) -> None:
        self.assertIn("scripts/run.py:1 cannot be parsed", self.check("def a(:\n").failures[0])

    def test_a_missing_section_skips_the_check_and_a_bad_one_fails(self) -> None:
        self.assertEqual(self.check(section=None), CheckResult())
        sections: tuple[object, ...] = (
            [],
            {"globs": ["scripts/*.py"]},
            {"globs": [], "min_lines": 4},
            {"globs": ["scripts/*.py"], "min_lines": 0},
            {"globs": ["scripts/*.py"], "min_lines": True},
        )
        for section in sections:
            with self.subTest(section=section):
                self.assertEqual(
                    self.check(section=section).failures,
                    ["function docs: globs must be non-empty paths and min_lines a positive integer"],
                )


if __name__ == "__main__":
    unittest.main()
