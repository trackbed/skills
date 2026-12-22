from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import cast

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
SCRIPT_PATH = SCRIPTS_DIR / "lint-skill-contracts.py"
sys.path.insert(0, str(SCRIPTS_DIR))

from lint_skill_contracts.checks.shell_blocks import check_shell_blocks, count_shell_blocks  # noqa: E402
from lint_skill_contracts.checks.types import CheckResult, LintContext  # noqa: E402
from lint_skill_contracts.registry_types import Registry  # noqa: E402

SKILL = "trackbed/skills/test:shell/SKILL.md"
REFERENCE = "trackbed/skills/test:shell/references/steps.md"
SHARED = "trackbed/shared/test/steps.md"
BASELINE = "baseline.json"
REGISTRY = {"shell_block_baseline": {"baseline": BASELINE}}

FRONTMATTER = (
    "---\nname: test:shell\ndescription: Fixture\ndisable-model-invocation: false\nuser-invocable: true\n---\n"
)


def shell_blocks(count: int) -> str:
    return FRONTMATTER + "# Steps\n\n" + "".join(f"```bash\necho {index}\n```\n\n" for index in range(count))


class ShellBlockFixture:
    def __init__(self, root: Path) -> None:
        self.root = root

    def write(self, relative: str, text: str) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def baseline(self, counts: object) -> None:
        self.write(BASELINE, json.dumps(counts))

    def check(self, registry: dict[str, object] | None = None) -> CheckResult:
        selected = REGISTRY if registry is None else registry
        context = LintContext(root=self.root, registry=cast(Registry, selected), schema={})
        return check_shell_blocks(context)


class ShellBlockCountTest(unittest.TestCase):
    def test_counts_bash_and_sh_blocks_including_indented_and_tilde_fences(self) -> None:
        text = (
            "```bash\nls\n```\n"
            "```sh\nls\n```\n"
            "~~~bash title\nls\n~~~\n"
            "1. Step:\n   ```bash\n   ls\n   ```\n"
            "```Bash\nls\n```\n"
        )
        self.assertEqual(count_shell_blocks(text), 5)

    def test_ignores_other_languages_untagged_fences_and_inline_triple_backticks(self) -> None:
        text = "```text\nls\n```\n```\nls\n```\n```python\nprint()\n```\nUse ```bash``` fences.\n"
        self.assertEqual(count_shell_blocks(text), 0)

    def test_fences_nested_in_a_longer_fence_are_content(self) -> None:
        text = "````markdown\n```bash\nls\n```\n````\n```bash\nls\n```\n"
        self.assertEqual(count_shell_blocks(text), 1)

    def test_a_shorter_or_different_fence_does_not_close_the_block(self) -> None:
        text = "````bash\n```\n~~~~\nls\n````\n```sh\nls\n```\n"
        self.assertEqual(count_shell_blocks(text), 2)

    def test_list_item_fence_does_not_hide_the_next_top_level_fence(self) -> None:
        text = "- ```sh\n  ls\n  ```\n\n```bash\nls\n```\n"
        self.assertEqual(count_shell_blocks(text), 2)

    def test_leaving_a_container_implicitly_closes_its_fence(self) -> None:
        for prefix in ("- Intro\n\n  ```text\n  sample\n", "> ```text\n> sample\n"):
            with self.subTest(prefix=prefix):
                self.assertEqual(count_shell_blocks(prefix + "\n```bash\nls\n```\n"), 1)

    def test_counts_shell_fences_in_nested_quotes_and_lists(self) -> None:
        text = "> - ```shell\n>   ls\n>   ```\n\n- > ```zsh\n  > ls\n  > ```\n"
        self.assertEqual(count_shell_blocks(text), 2)

    def test_ignores_fences_in_html_comments_and_indented_code(self) -> None:
        text = "<!--\n```sh\nls\n```\n-->\n\n    ```sh\n    ls\n    ```\n\n```bash\nls\n```\n"
        self.assertEqual(count_shell_blocks(text), 1)


class ShellBlockBaselineTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.fixture = ShellBlockFixture(Path(directory.name))

    def test_file_above_its_baseline_fails_with_file_and_both_counts(self) -> None:
        self.fixture.write(SKILL, shell_blocks(3))
        self.fixture.baseline({SKILL: 2})

        result = self.fixture.check()

        self.assertEqual(
            result.failures,
            [
                f"shell block baseline: {SKILL} has 3 fenced shell blocks, above its baseline of 2; "
                "move the shell steps into a packaged helper script and show the command in an inline code span "
                "(see CONTRIBUTING.md#change-guidelines)"
            ],
        )
        self.assertEqual(result.warnings, [])

    def test_unlisted_file_with_a_shell_block_fails_against_a_zero_baseline(self) -> None:
        self.fixture.write(SHARED, shell_blocks(1))
        self.fixture.baseline({})

        result = self.fixture.check()

        self.assertEqual(len(result.failures), 1)
        self.assertIn(f"{SHARED} has 1 fenced shell blocks, above its baseline of 0", result.failures[0])

    def test_files_at_their_baseline_pass_silently(self) -> None:
        self.fixture.write(SKILL, shell_blocks(2))
        self.fixture.write(REFERENCE, shell_blocks(1))
        self.fixture.write(SHARED, "No shell here.\n")
        self.fixture.baseline({SKILL: 2, REFERENCE: 1})

        result = self.fixture.check()

        self.assertEqual(result.failures, [])
        self.assertEqual(result.warnings, [])

    def test_file_below_its_baseline_passes_and_explains_how_to_lower_it(self) -> None:
        self.fixture.write(SKILL, shell_blocks(1))
        self.fixture.write(REFERENCE, "No shell here.\n")
        self.fixture.baseline({SKILL: 3, REFERENCE: 1})

        result = self.fixture.check()

        self.assertEqual(result.failures, [])
        self.assertEqual(
            result.warnings,
            [
                f"shell block baseline: {SKILL} has 1 fenced shell blocks, below its baseline of 3; "
                f"lower its entry to 1 in {BASELINE} so the removed blocks cannot return",
                f"shell block baseline: {REFERENCE} has 0 fenced shell blocks, below its baseline of 1; "
                f"remove its entry in {BASELINE} so the removed blocks cannot return",
            ],
        )

    def test_baseline_entry_for_a_missing_file_warns(self) -> None:
        self.fixture.baseline({"trackbed/skills/test:gone/SKILL.md": 1})

        result = self.fixture.check()

        self.assertEqual(result.failures, [])
        self.assertEqual(
            result.warnings,
            [
                f"shell block baseline: {BASELINE} lists trackbed/skills/test:gone/SKILL.md, "
                "which is not a scanned file; remove its entry"
            ],
        )

    def test_missing_config_skips_and_malformed_config_or_baseline_fails(self) -> None:
        self.assertEqual(self.fixture.check({}).failures, [])

        self.assertEqual(
            self.fixture.check({"shell_block_baseline": []}).failures,
            ["shell block baseline: shell_block_baseline must be an object"],
        )
        self.assertEqual(
            self.fixture.check({"shell_block_baseline": {}}).failures,
            ["shell block baseline: baseline must be a non-empty path"],
        )
        self.assertIn("cannot read baseline.json", self.fixture.check().failures[0])
        malformed: tuple[object, ...] = ([], {SKILL: 0}, {SKILL: True}, {SKILL: "2"})
        for counts in malformed:
            with self.subTest(counts=counts):
                self.fixture.baseline(counts)
                self.assertEqual(
                    self.fixture.check().failures,
                    ["shell block baseline: baseline.json must map file paths to positive block counts"],
                )
        self.fixture.write(BASELINE, "{")
        self.assertIn("baseline.json is not valid JSON", self.fixture.check().failures[0])


class ShellBlockLinterIntegrationTest(unittest.TestCase):
    def run_linter(self, blocks: int, baseline: int) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as directory:
            fixture = ShellBlockFixture(Path(directory))
            fixture.write(SKILL, shell_blocks(blocks))
            fixture.baseline({SKILL: baseline})
            fixture.write("registry.json", json.dumps(REGISTRY))
            return subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    "--repo-root",
                    directory,
                    "--registry",
                    str(Path(directory) / "registry.json"),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

    def test_cli_exit_status_for_above_at_and_below_baseline(self) -> None:
        above = self.run_linter(blocks=2, baseline=1)
        self.assertEqual(above.returncode, 1, above.stdout + above.stderr)
        self.assertIn(f"::error::shell block baseline: {SKILL} has 2 fenced shell blocks", above.stdout)

        at = self.run_linter(blocks=1, baseline=1)
        self.assertEqual(at.returncode, 0, at.stdout + at.stderr)
        self.assertNotIn("shell block baseline", at.stdout)

        below = self.run_linter(blocks=1, baseline=2)
        self.assertEqual(below.returncode, 0, below.stdout + below.stderr)
        self.assertIn(f"::warning::shell block baseline: {SKILL} has 1 fenced shell blocks", below.stdout)
        self.assertIn("lower its entry to 1 in baseline.json", below.stdout)


if __name__ == "__main__":
    unittest.main()
