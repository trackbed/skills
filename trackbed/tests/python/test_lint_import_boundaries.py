from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from typing import cast

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from lint_skill_contracts.checks.import_boundaries import check_import_boundaries  # noqa: E402
from lint_skill_contracts.checks.types import CheckResult, LintContext  # noqa: E402
from lint_skill_contracts.registry_types import Registry  # noqa: E402

REGISTRY = {"import_boundaries": {"skill_glob": "skills/*/SKILL.md", "shared_library": "scripts/lib"}}
ADVICE = "move code that several skills need into the shared library"


class ImportBoundaryTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for skill in ("test:own", "test:other", "setup"):
            self.write(f"skills/{skill}/SKILL.md", "# Skill\n")
        self.write("skills/test:other/scripts/other_helper.py", "VALUE = 1\n")
        self.write("skills/test:own/scripts/own_helper.py", "VALUE = 1\n")
        self.write("scripts/lib/shared_helper.py", "VALUE = 1\n")

    def write(self, relative: str, text: str) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def check(self, registry: dict[str, object] | None = None) -> CheckResult:
        selected = REGISTRY if registry is None else registry
        return check_import_boundaries(LintContext(self.root, cast(Registry, selected), {}))

    def failures(self, name: str, text: str) -> list[str]:
        """The problems of one script of the skill `test:own`, without the shared prefix and advice."""
        self.write(f"skills/test:own/scripts/{name}", text)
        prefix = f"import boundaries: skills/test:own/scripts/{name}:"
        return [failure.removeprefix(prefix).removesuffix(f"; {ADVICE}") for failure in self.check().failures]

    def test_python_may_import_the_standard_library_its_own_files_and_the_shared_library(self) -> None:
        text = (
            "from __future__ import annotations\nimport json, os.path\nfrom . import own_helper\n"
            "from own_helper import VALUE\nif True:\n    from shared_helper import VALUE as other\n"
        )
        self.assertEqual(self.failures("run.py", text), [])

    def test_python_may_not_import_another_skill_or_an_installed_package(self) -> None:
        for module in ("other_helper", "requests"):
            with self.subTest(module=module):
                self.assertEqual(
                    self.failures("run.py", f"import json\n\ndef load():\n    from {module} import VALUE\n"),
                    [f"4 imports {module}, which is not in the standard library, this skill, or the shared library"],
                )

    def test_python_may_not_add_another_skill_to_its_module_path(self) -> None:
        for change in (
            'sys.path.insert(0, str(ROOT / "test:other" / "scripts"))',
            'sys.path[:0] = [f"{ROOT}/skills/test:other/scripts"]',
            'spec = importlib.util.spec_from_file_location("x", ROOT / "setup" / "scripts" / "x.py")',
            'values = runpy.run_path(f"{ROOT}/setup/scripts/x.py")',
        ):
            with self.subTest(change=change):
                skill = "setup" if "setup" in change else "test:other"
                self.assertEqual(
                    self.failures("run.py", f"import sys\n{change}\n"), [f"2 loads modules from the {skill} skill"]
                )
        self.assertEqual(self.failures("run.py", 'import sys\nsys.path.insert(0, str(ROOT / "scripts" / "lib"))\n'), [])

    def test_python_that_cannot_be_parsed_is_reported(self) -> None:
        self.assertEqual(self.failures("run.py", "import json\ndef (:\n"), ["2 cannot be parsed: invalid syntax"])

    def test_shell_may_not_source_another_skill(self) -> None:
        for command in ("source", "."):
            with self.subTest(command=command):
                text = f'#!/usr/bin/env bash\n{command} "$ROOT/skills/test:other/scripts/lib.sh"\n'
                self.assertEqual(self.failures("run.sh", text), ["2 sources a file of the test:other skill"])
        allowed = (
            'source "$ROOT/scripts/lib/shell-helpers.sh"\nsource "$DIR/../../test:own/scripts/own.sh"\n. as $entry |\n'
        )
        self.assertEqual(self.failures("run.sh", allowed), [])

    def test_node_may_only_load_relative_files_from_its_skill_or_the_shared_library(self) -> None:
        for load in (
            'const x = require("../../test:other/scripts/x.js");',
            'import x from "../../test:other/scripts/x.js";',
            'import "../../test:other/scripts/x.js";',
            'const x = await import("../../test:other/scripts/x.js");',
        ):
            with self.subTest(load=load):
                self.assertEqual(
                    self.failures("run.mjs", f"\n{load}\n"),
                    ["2 loads ../../test:other/scripts/x.js, which is outside this skill and the shared library"],
                )
        allowed = (
            'const fs = require("node:fs");\nconst a = require("./own");\n'
            'const b = require("../assets/page");\nconst c = require("../../../scripts/lib/runtime");\n'
        )
        self.assertEqual(self.failures("run.mjs", allowed), [])

    def test_a_registry_without_the_section_skips_the_check_and_a_bad_section_fails(self) -> None:
        self.write("skills/test:own/scripts/run.py", "import other_helper\n")
        self.assertEqual(self.check({}), CheckResult())
        malformed: tuple[object, ...] = ([], {}, {"skill_glob": "skills/*/SKILL.md"})
        for section in malformed:
            with self.subTest(section=section):
                self.assertEqual(
                    self.check({"import_boundaries": section}).failures,
                    ["import boundaries: skill_glob and shared_library must be non-empty paths"],
                )
        missing = {"skill_glob": "skills/*/SKILL.md", "shared_library": "nowhere"}
        self.assertEqual(
            self.check({"import_boundaries": missing}).failures, ["import boundaries: nowhere is not a directory"]
        )


if __name__ == "__main__":
    unittest.main()
