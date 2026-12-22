from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, cast

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from lint_skill_contracts import skill_suites  # noqa: E402

SKILL = "plugin/skills/test:example/SKILL.md"
OTHER = "plugin/skills/other/SKILL.md"


class Fixture(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.plugin = self.root / "plugin"
        for skill in (SKILL, OTHER):
            self.write(skill, "# Skill\n")

    def write(self, path: str, text: str) -> None:
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def coverage(self, inventory: dict[str, Any] | None = None) -> dict[str, list[str]]:
        result: dict[str, list[str]] = skill_suites.skill_suites(
            self.root, cast(skill_suites.SuiteInventory, inventory or {}), "plugin", {SKILL, OTHER}
        )
        return result


class ReferencedSkillsTests(unittest.TestCase):
    def test_python_path_joins_singletons_and_directory_boundaries(self) -> None:
        discovered = {"trackbed/skills/fixture/SKILL.md", "trackbed/skills/test:example/SKILL.md"}
        text = "\n".join(
            [
                'root / "skills" / "test:example" / "SKILL.md"',
                "skills/fixture/scripts/check.sh",
                "skills/test:example-extra/SKILL.md",
            ]
        )
        self.assertEqual(skill_suites.referenced_skills(text, discovered), discovered)
        self.assertFalse(skill_suites.referenced_skills("skills/test:example-extra/SKILL.md", discovered))


class DerivedCoverageTests(Fixture):
    def test_bats_and_python_suites_that_read_a_skill_cover_it(self) -> None:
        self.write("plugin/tests/example-guidance.bats", 'cat "$ROOT/skills/test:example/references/a.md"\n')
        self.write("plugin/tests/python/test_example.py", 'ROOT / "skills" / "test:example" / "SKILL.md"\n')
        self.write("plugin/tests/unrelated.bats", "true\n")
        self.write("plugin/tests/node/example.test.js", "skills/test:example/SKILL.md\n")
        self.assertEqual(
            self.coverage(),
            {SKILL: ["plugin/tests/example-guidance.bats", "plugin/tests/python/test_example.py"]},
        )

    def test_removing_a_suites_read_removes_the_suite_without_editing_the_inventory(self) -> None:
        self.write("plugin/tests/example-guidance.bats", 'cat "$ROOT/skills/test:example/SKILL.md"\n')
        self.write("plugin/tests/other-guidance.bats", 'cat "$ROOT/skills/test:example/SKILL.md"\n')
        self.assertEqual(
            self.coverage()[SKILL], ["plugin/tests/example-guidance.bats", "plugin/tests/other-guidance.bats"]
        )

        self.write("plugin/tests/other-guidance.bats", 'cat "$ROOT/skills/other/SKILL.md"\n')

        self.assertEqual(self.coverage()[SKILL], ["plugin/tests/example-guidance.bats"])
        self.assertEqual(self.coverage()[OTHER], ["plugin/tests/other-guidance.bats"])

    def test_exceptions_drop_incidental_and_add_indirect_coverage(self) -> None:
        self.write("plugin/tests/hook.bats", '[[ "$output" == *"skills/test:example/SKILL.md"* ]]\n')
        self.write("plugin/tests/loop.bats", 'for skill in example; do cat "skills/test:$skill/SKILL.md"; done\n')
        inventory = {
            "skill_contract_exceptions": [
                {"suite": "plugin/tests/hook.bats", "skills": [SKILL], "kind": "incidental", "reason": "Path only."},
                {"suite": "plugin/tests/loop.bats", "skills": [SKILL], "kind": "indirect", "reason": "Built path."},
            ]
        }
        self.assertEqual(self.coverage(inventory), {SKILL: ["plugin/tests/loop.bats"]})

    def test_malformed_exceptions_are_reported_and_ignored(self) -> None:
        valid = {"suite": "plugin/tests/a.bats", "skills": [SKILL], "kind": "indirect", "reason": "Built path."}
        cases: list[tuple[object, str]] = [
            ({}, "requires suite, skills, and a non-empty reason"),
            (dict(valid, skills=[]), "requires suite, skills, and a non-empty reason"),
            (dict(valid, reason="  "), "requires suite, skills, and a non-empty reason"),
            (dict(valid, kind="guidance"), "kind must be incidental or indirect"),
            ("entry", "must be an object"),
        ]
        for entry, problem in cases:
            with self.subTest(entry=entry):
                exceptions, problems = skill_suites.parse_exceptions({"skill_contract_exceptions": [entry]})
                self.assertEqual(exceptions, [])
                self.assertEqual(len(problems), 1)
                self.assertIn(problem, problems[0])
        self.assertEqual(
            skill_suites.parse_exceptions({"skill_contract_exceptions": {}}),
            ([], ["skill_contract_exceptions must be an array"]),
        )


class MainTests(Fixture):
    def main(self, *paths: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = skill_suites.main(list(paths), self.plugin)
        return status, out.getvalue()

    def test_prints_the_suites_for_any_file_in_a_skill_directory(self) -> None:
        self.write("plugin/config/coverage-production-sources.json", json.dumps({}))
        self.write("plugin/tests/b.bats", "skills/test:example/SKILL.md\n")
        self.write("plugin/tests/a.bats", "skills/test:example/SKILL.md skills/other/SKILL.md\n")
        self.assertEqual(self.main(SKILL), (0, "plugin/tests/a.bats\nplugin/tests/b.bats\n"))
        self.assertEqual(self.main("plugin/skills/other/references/x.md"), (0, "plugin/tests/a.bats\n"))

    def test_a_path_outside_a_skill_directory_is_rejected(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            self.main("plugin/scripts/check.py")
        self.assertEqual(raised.exception.code, 2)


class RepositoryCoverageTests(unittest.TestCase):
    def test_the_code_review_lookup_returns_its_guidance_suites(self) -> None:
        plugin_root = SCRIPTS_DIR.parent
        inventory = json.loads((plugin_root / skill_suites.INVENTORY).read_text(encoding="utf-8"))
        skill = Path(plugin_root.name, "skills", "pr:code-review", "SKILL.md").as_posix()
        coverage = skill_suites.skill_suites(plugin_root.parent, inventory, plugin_root.name, {skill})
        suites = coverage[skill]
        for name in ("finding-lifecycle-guidance.bats", "review-evidence-guidance.bats"):
            self.assertIn(f"{plugin_root.name}/tests/{name}", suites)


if __name__ == "__main__":
    unittest.main()
