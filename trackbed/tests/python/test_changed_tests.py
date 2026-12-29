from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

if __package__:
    from .script_loader import load_script
else:
    from script_loader import load_script

SCRIPT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "changed-tests.py"
sys.path.insert(0, str(SCRIPT_PATH.parent))
changed_tests = load_script("changed_tests", SCRIPT_PATH)
coverage_gate = load_script("coverage_gate", SCRIPT_PATH.with_name("coverage-gate.py"))

SKILL = "plugin/skills/pr:create/SKILL.md"
INVENTORY: dict[str, Any] = {
    "javascript": {"contract_only": ["plugin/scripts/check.js"]},
    "python": {"contract_only": ["plugin/scripts/risk-signals.py"]},
}
# Script coverage is derived from the scripts each Bats suite runs.
SCRIPT_SUITES = {
    "plugin/tests/check.bats": "check.js",
    "plugin/tests/risk.bats": "risk-signals.py",
    "plugin/tests/resolve-base.bats": "resolve-base.sh",
}
# Skill coverage is derived from the files each suite reads.
SKILL_SUITES = {
    "plugin/tests/pr-create-guidance.bats": 'cat "$PLUGIN_ROOT/skills/pr:create/SKILL.md"\n',
    "plugin/tests/python/test_pr_create_preflight.py": 'ROOT / "skills" / "pr:create" / "scripts"\n',
    "plugin/tests/other-guidance.bats": 'cat "$PLUGIN_ROOT/skills/other/SKILL.md"\n',
}
SUITES = [
    "plugin/tests/python/test_risk_signals.py",
    "plugin/tests/node/check.test.js",
    "plugin/tests/node/frontmatter.test.js",
    ".agents/skills/audit/scripts/test_normalize.py",
]


def git(root: Path, *args: str) -> str:
    command = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "-C", str(root), *args]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


class Fixture(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()
        self.plugin = self.repo / "plugin"
        self.write("plugin/config/coverage-production-sources.json", json.dumps(INVENTORY))
        for suite in SUITES:
            self.write(suite, "")
        for suite, script in SCRIPT_SUITES.items():
            self.write(f"plugin/scripts/{script}", "")
            self.write(suite, f'run "$BATS_TEST_DIRNAME/../scripts/{script}"\n')
        for suite, text in SKILL_SUITES.items():
            self.write(suite, text)
        for skill in (SKILL, "plugin/skills/other/SKILL.md"):
            self.write(skill, "# Skill\n")

    def write(self, path: str, text: str = "change\n") -> None:
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def select(self, *paths: str) -> tuple[dict[str, list[str]], list[str]]:
        result: tuple[dict[str, list[str]], list[str]] = changed_tests.select_suites(
            list(paths), INVENTORY, self.repo, "plugin"
        )
        return result


class SelectSuitesTests(Fixture):
    def test_a_changed_skill_selects_its_skill_contract_suites(self) -> None:
        suites, unmapped = self.select(SKILL)
        self.assertEqual(
            suites,
            {
                "plugin/tests/pr-create-guidance.bats": [f"{SKILL} (skill contract)"],
                "plugin/tests/python/test_pr_create_preflight.py": [f"{SKILL} (skill contract)"],
            },
        )
        self.assertEqual(unmapped, [])

    def test_a_deleted_skill_still_selects_suites_that_reference_it(self) -> None:
        (self.repo / SKILL).unlink()
        suites, unmapped = self.select(SKILL)
        self.assertEqual(
            sorted(suites), ["plugin/tests/pr-create-guidance.bats", "plugin/tests/python/test_pr_create_preflight.py"]
        )
        self.assertEqual(unmapped, [])

    def test_any_file_in_a_skill_directory_selects_that_skills_suites(self) -> None:
        suites, _ = self.select("plugin/skills/pr:create/references/body.md")
        self.assertEqual(
            sorted(suites), ["plugin/tests/pr-create-guidance.bats", "plugin/tests/python/test_pr_create_preflight.py"]
        )

    def test_path_entries_and_skill_changes_select_one_suite_with_both_reasons(self) -> None:
        shared = "plugin/config/commit-rules.json"
        unrelated = "plugin/shared/other/references/commit.md"
        suite = "plugin/tests/pr-create-guidance.bats"
        inventory = {**INVENTORY, "path_suites": {shared: [suite]}}
        suites, unmapped = changed_tests.select_suites([shared, SKILL, unrelated], inventory, self.repo, "plugin")
        self.assertEqual(suites[suite], [f"{shared} (path entry)", f"{SKILL} (skill contract)"])
        self.assertEqual(unmapped, [unrelated])

    def test_shared_files_and_agents_select_every_suite_that_names_them(self) -> None:
        shared = "plugin/shared/git/references/commit.md"
        agent = "plugin/agents/reviewer.md"
        self.write("plugin/tests/shell.bats", 'cat "$PLUGIN_ROOT/shared/git/references/commit.md"\n')
        self.write("plugin/tests/python/test_joined.py", 'ROOT / "shared" / "git" / "references" / "commit.md"\n')
        self.write("plugin/tests/node/joined.test.js", 'path.join(root, "agents", "reviewer.md");\n')
        self.write("plugin/tests/longer-name.bats", 'cat "$PLUGIN_ROOT/shared/git/references/commit.md.bak"\n')
        suites, unmapped = self.select(shared, agent, "plugin/shared/git/references/unnamed.md")
        self.assertEqual(
            suites,
            {
                "plugin/tests/node/joined.test.js": [f"{agent} (names the path)"],
                "plugin/tests/python/test_joined.py": [f"{shared} (names the path)"],
                "plugin/tests/shell.bats": [f"{shared} (names the path)"],
            },
        )
        self.assertEqual(unmapped, ["plugin/shared/git/references/unnamed.md"])

    def test_a_named_path_is_the_last_resort_for_sources(self) -> None:
        workflow = ".github/workflows/tests.yml"
        self.write("plugin/tests/named.bats", f"cat ../../{workflow}\ncat scripts/check.js\n")
        suites, unmapped = self.select(workflow, "plugin/scripts/check.js")
        self.assertEqual(suites["plugin/tests/named.bats"], [f"{workflow} (names the path)"])
        self.assertEqual(
            sorted(suites), ["plugin/tests/check.bats", "plugin/tests/named.bats", "plugin/tests/node/check.test.js"]
        )
        self.assertEqual(unmapped, [])

    def test_a_root_file_is_named_only_through_the_parent_folder(self) -> None:
        self.write("plugin/tests/real.bats", 'cat "$PLUGIN_ROOT/../README.md"\n')
        self.write("plugin/tests/other.bats", "cat README.md skills/other/README.md\n")
        suites, unmapped = self.select("README.md")
        self.assertEqual(suites, {"plugin/tests/real.bats": ["README.md (names the path)"]})
        self.assertEqual(unmapped, [])

    def test_a_mapped_source_selects_its_contract_suites_and_name_matched_unit_tests(self) -> None:
        suites, unmapped = self.select("plugin/scripts/risk-signals.py", "plugin/scripts/check.js")
        self.assertEqual(
            suites,
            {
                "plugin/tests/check.bats": ["plugin/scripts/check.js (runs the script)"],
                "plugin/tests/node/check.test.js": ["plugin/scripts/check.js (name match)"],
                "plugin/tests/python/test_risk_signals.py": ["plugin/scripts/risk-signals.py (name match)"],
                "plugin/tests/risk.bats": ["plugin/scripts/risk-signals.py (runs the script)"],
            },
        )
        self.assertEqual(unmapped, [])

    def test_an_unmapped_source_still_selects_its_name_matched_unit_test(self) -> None:
        suites, unmapped = self.select(
            "plugin/scripts/convert-plugin/frontmatter.js", ".agents/skills/audit/scripts/normalize.py"
        )
        self.assertEqual(
            sorted(suites), [".agents/skills/audit/scripts/test_normalize.py", "plugin/tests/node/frontmatter.test.js"]
        )
        self.assertEqual(unmapped, [])

    def test_measured_patterns_ignore_unmeasured_files_and_group_multiple_matches(self) -> None:
        paths = ["plugin/scripts/a.js", "plugin/scripts/b.js"]
        suite = "plugin/tests/node/check.test.js"
        contract, excluded, marker = "plugin/scripts/c/x.js", "plugin/scripts/d.js", "plugin/scripts/__init__.py"
        inventory = {
            **INVENTORY,
            "javascript": {
                "contract_only": ["plugin/scripts/c/*"],
                "excluded": {excluded: "vendored"},
            },
            "path_suites": {"plugin/scripts/c/*": ["plugin/tests/check.bats"]},
            "measured_suites": {suite: ["plugin/scripts/*.js", "plugin/scripts/*.py", paths[0]]},
        }
        suites, unmapped = changed_tests.select_suites(
            [*paths, contract, excluded, marker], inventory, self.repo, "plugin"
        )
        self.assertEqual(
            suites,
            {
                "plugin/tests/check.bats": [f"{contract} (path entry)"],
                suite: [f"{path} (measured source)" for path in paths],
            },
        )
        self.assertEqual(unmapped, [excluded, marker])

    def test_a_shared_library_selects_the_suites_of_every_script_that_uses_it(self) -> None:
        library = "plugin/scripts/lib/values.py"
        self.write(library)
        self.write("plugin/scripts/lib/gates.py", "import values\n")
        self.write("plugin/scripts/risk-signals.py", "from values import read\n")
        self.write("plugin/skills/pr:create/scripts/preflight.py", "import gates\n")
        suites, unmapped = self.select(library)
        self.assertEqual(
            suites,
            {
                "plugin/tests/python/test_pr_create_preflight.py": [
                    f"{library} (used by skills/pr:create/scripts/preflight.py)"
                ],
                "plugin/tests/python/test_risk_signals.py": [f"{library} (used by scripts/risk-signals.py)"],
                "plugin/tests/risk.bats": [f"{library} (used by scripts/risk-signals.py)"],
            },
        )
        self.assertEqual(unmapped, [])

    def test_a_library_selects_only_the_skill_suites_that_name_the_script_using_it(self) -> None:
        library = "plugin/scripts/lib/values.py"
        self.write(library)
        self.write("plugin/skills/other/scripts/uses-it.py", "import values\n")
        self.write("plugin/skills/other/scripts/apart.py", "")
        folder = 'SCRIPTS = ROOT / "skills" / "other" / "scripts"\n'
        self.write("plugin/tests/python/test_user.py", f'{folder}load(SCRIPTS / "uses-it.py")\n')
        self.write("plugin/tests/python/test_apart.py", f'{folder}load(SCRIPTS / "apart.py")\n')
        self.write("plugin/tests/python/fixtures.py", f'{folder}load(SCRIPTS / "uses-it.py")\n')
        self.write("plugin/tests/python/test_through_helper.py", "import fixtures\n")
        suites, _ = self.select(library)
        self.assertEqual(
            sorted(suites), ["plugin/tests/python/test_through_helper.py", "plugin/tests/python/test_user.py"]
        )
        suites, _ = self.select("plugin/skills/other/scripts/uses-it.py")
        self.assertIn("plugin/tests/python/test_apart.py", suites)

    def test_a_deleted_library_still_selects_the_suites_of_its_users(self) -> None:
        self.write("plugin/scripts/risk-signals.py", "from values import read\n")
        suites, unmapped = self.select("plugin/scripts/lib/values.py")
        self.assertEqual(sorted(suites), ["plugin/tests/python/test_risk_signals.py", "plugin/tests/risk.bats"])
        self.assertEqual(unmapped, [])

    def test_a_library_selects_the_maintenance_suite_beside_its_user(self) -> None:
        self.write("plugin/scripts/lib/values.py")
        self.write(".agents/skills/audit/scripts/normalize.py", "from values import read\n")
        suites, _ = self.select("plugin/scripts/lib/values.py")
        self.assertEqual(sorted(suites), [".agents/skills/audit/scripts/test_normalize.py"])

    def test_a_script_outside_the_library_does_not_select_its_users_suites(self) -> None:
        self.write("plugin/scripts/module.py")
        self.write("plugin/scripts/risk-signals.py", "import module\n")
        self.assertEqual(self.select("plugin/scripts/module.py"), ({}, ["plugin/scripts/module.py"]))

    def test_a_shell_module_selects_the_suites_that_reach_it_through_a_script(self) -> None:
        module = "plugin/scripts/base/rules.sh"
        self.write("plugin/scripts/resolve-base.sh", '# shellcheck source=base/rules.sh\n. "$modules/rules.sh"\n')
        self.write(module, "")
        suites, _ = self.select(module)
        self.assertEqual(suites, {"plugin/tests/resolve-base.bats": [f"{module} (runs the script)"]})

    def test_a_unit_suite_covers_what_it_loads_directly_or_through_a_test_helper(self) -> None:
        source, helper = "plugin/scripts/module.py", "plugin/tests/python/fixtures.py"
        self.write(source)
        self.write("plugin/scripts/check.js")
        self.write(helper, "import module\n")
        self.write("plugin/tests/python/test_feature.py", "from fixtures import module\n")
        self.write("plugin/tests/node/feature.test.js", 'require("../../scripts/check");\n')
        suites, unmapped = self.select(source, helper, "plugin/scripts/check.js")
        self.assertEqual(
            suites["plugin/tests/python/test_feature.py"], [f"{source} (loads the file)", f"{helper} (loads the file)"]
        )
        self.assertEqual(suites["plugin/tests/node/feature.test.js"], ["plugin/scripts/check.js (loads the file)"])
        self.assertEqual(unmapped, [])

    def test_a_skill_file_selects_unit_suites_that_run_the_skills_code(self) -> None:
        self.write("plugin/tests/python/fixtures.py", 'ROOT / "skills" / "other" / "scripts" / "run.py"\n')
        self.write("plugin/tests/python/test_feature.py", "import fixtures\n")
        self.write("plugin/tests/node/page.test.js", 'path.join(root, "skills/other/assets/page.js");\n')
        self.write("plugin/tests/node/sample.test.js", '"skills/other/SKILL.md"\n')
        suites, _ = self.select("plugin/skills/other/SKILL.md")
        self.assertEqual(
            {suite: reasons[0].split(" (")[1] for suite, reasons in suites.items()},
            {
                "plugin/tests/node/page.test.js": "skill code)",
                "plugin/tests/other-guidance.bats": "skill contract)",
                "plugin/tests/python/test_feature.py": "skill code)",
            },
        )

    def test_a_changed_test_file_selects_itself(self) -> None:
        suites, unmapped = self.select(
            "plugin/tests/other-guidance.bats",
            "plugin/tests/node/frontmatter.test.js",
            "plugin/tests/python/test_risk_signals.py",
        )
        self.assertEqual(
            {suite: reasons[0] for suite, reasons in suites.items()},
            {
                "plugin/tests/node/frontmatter.test.js": "plugin/tests/node/frontmatter.test.js (changed test)",
                "plugin/tests/other-guidance.bats": "plugin/tests/other-guidance.bats (changed test)",
                "plugin/tests/python/test_risk_signals.py": "plugin/tests/python/test_risk_signals.py (changed test)",
            },
        )
        self.assertEqual(unmapped, [])

    def test_files_without_a_mapping_are_reported(self) -> None:
        suites, unmapped = self.select(
            "README.md",
            "plugin/Makefile",
            "plugin/skills/unregistered/SKILL.md",
            "plugin/tests/test_helper/helper.bash",
        )
        self.assertEqual(suites, {})
        self.assertEqual(
            unmapped,
            [
                "README.md",
                "plugin/Makefile",
                "plugin/skills/unregistered/SKILL.md",
                "plugin/tests/test_helper/helper.bash",
            ],
        )

    def test_a_deleted_test_or_missing_suite_is_not_run(self) -> None:
        (self.repo / "plugin/tests/check.bats").unlink()
        suites, unmapped = self.select("plugin/tests/deleted.bats", "plugin/scripts/check.js")
        self.assertEqual(list(suites), ["plugin/tests/node/check.test.js"])
        self.assertEqual(unmapped, [])

    def test_name_matching_ignores_files_outside_the_plugin_and_maintenance_skills(self) -> None:
        _, unmapped = self.select("site/scripts/check.js")
        self.assertEqual(unmapped, ["site/scripts/check.js"])

    def test_one_suite_lists_every_file_that_selected_it(self) -> None:
        suites, _ = self.select(SKILL, "plugin/skills/pr:create/scripts/helper.sh")
        self.assertEqual(
            suites["plugin/tests/pr-create-guidance.bats"],
            [f"{SKILL} (skill contract)", "plugin/skills/pr:create/scripts/helper.sh (skill contract)"],
        )


class RunnerCommandTests(Fixture):
    def test_commands_group_by_runner_with_paths_relative_to_the_plugin(self) -> None:
        commands = changed_tests.runner_commands(
            [
                "plugin/tests/risk.bats",
                "plugin/tests/node/check.test.js",
                ".agents/skills/audit/scripts/test_normalize.py",
                "plugin/tests/check.bats",
                "plugin/tests/python/test_risk_signals.py",
            ],
            self.repo,
            self.plugin,
        )
        self.assertEqual(
            commands,
            [
                ("node", ["node", "--test", "tests/node/check.test.js"]),
                (
                    "python",
                    [
                        "python3",
                        "-m",
                        "unittest",
                        "discover",
                        "-s",
                        "../.agents/skills/audit/scripts",
                        "-p",
                        "test_normalize.py",
                    ],
                ),
                (
                    "python",
                    ["python3", "-m", "unittest", "discover", "-s", "tests/python", "-p", "test_risk_signals.py"],
                ),
                ("bats", ["bats", "tests/check.bats", "tests/risk.bats"]),
            ],
        )


class ChangedFilesTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()
        git(self.repo, "init", "-q", "-b", "main")
        for name in ("committed.txt", "staged.txt", "unstaged.txt", "renamed.txt", "deleted.txt", "same.txt"):
            (self.repo / name).write_text(f"{name}\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "base")
        git(self.repo, "checkout", "-q", "-b", "work")

    def test_committed_staged_unstaged_untracked_renamed_and_deleted_paths_count(self) -> None:
        (self.repo / "committed.txt").write_text("changed\n", encoding="utf-8")
        git(self.repo, "mv", "renamed.txt", "moved.txt")
        git(self.repo, "commit", "-q", "-am", "work")
        (self.repo / "staged.txt").write_text("changed\n", encoding="utf-8")
        git(self.repo, "add", "staged.txt")
        (self.repo / "deleted.txt").unlink()
        (self.repo / "unstaged.txt").write_text("changed\n", encoding="utf-8")
        (self.repo / "dir with space").mkdir()
        (self.repo / "dir with space" / "new.txt").write_text("new\n", encoding="utf-8")
        (self.repo / ".git/info/exclude").write_text("/ignored.txt\n", encoding="utf-8")
        (self.repo / "ignored.txt").write_text("ignored\n", encoding="utf-8")

        paths, has_base = changed_tests.changed_files("main", self.repo)

        self.assertTrue(has_base)
        self.assertEqual(
            paths,
            [
                "committed.txt",
                "deleted.txt",
                "dir with space/new.txt",
                "moved.txt",
                "renamed.txt",
                "staged.txt",
                "unstaged.txt",
            ],
        )

    def test_opposing_index_and_worktree_changes_count_once_in_both_modes(self) -> None:
        path = self.repo / "same.txt"
        original = path.read_bytes()
        path.write_text("only in the index\n", encoding="utf-8")
        git(self.repo, "add", path.name)
        path.write_bytes(original)
        for base, resolved in (("main", True), ("missing", False)):
            for specs in (None, ["*.txt"]):
                with self.subTest(base=base, specs=specs):
                    self.assertEqual(
                        changed_tests.changed_files(base, self.repo, format_pathspecs=specs),
                        ([path.name], resolved),
                    )

    def test_changes_on_the_base_after_the_branch_point_do_not_count(self) -> None:
        git(self.repo, "checkout", "-q", "main")
        (self.repo / "same.txt").write_text("changed on main\n", encoding="utf-8")
        git(self.repo, "commit", "-q", "-am", "main moves ahead")
        git(self.repo, "checkout", "-q", "work")
        (self.repo / "committed.txt").write_text("changed\n", encoding="utf-8")
        git(self.repo, "commit", "-q", "-am", "work")

        self.assertEqual(changed_tests.changed_files("main", self.repo), (["committed.txt"], True))

    def test_a_missing_base_still_counts_uncommitted_files(self) -> None:
        (self.repo / "unstaged.txt").write_text("changed\n", encoding="utf-8")
        paths, has_base = changed_tests.changed_files("origin/missing", self.repo)
        self.assertFalse(has_base)
        self.assertEqual(paths, ["unstaged.txt"])

    def test_no_changes_returns_nothing(self) -> None:
        self.assertEqual(changed_tests.changed_files("main", self.repo), ([], True))


class MainFixture(Fixture):
    def setUp(self) -> None:
        super().setUp()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "base")
        self.commands: list[tuple[list[str], Path]] = []
        self.statuses: dict[str, int] = {}

    def run_command(self, command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        self.commands.append((command, cwd))
        return subprocess.CompletedProcess(command, self.statuses.get(command[0], 0))

    def main(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = changed_tests.main(["--base", "main", *argv], self.repo, self.plugin, self.run_command)
        return status, out.getvalue(), err.getvalue()


class MainTests(MainFixture):
    def test_no_changes_reports_that_nothing_ran_and_exits_zero(self) -> None:
        status, out, _ = self.main()
        self.assertEqual(status, 0)
        self.assertEqual(out, "No files changed against main; no tests ran.\n")
        self.assertEqual(self.commands, [])

    def test_a_changed_skill_runs_its_suites_and_explains_why(self) -> None:
        self.write(SKILL)
        status, out, _ = self.main()
        self.assertEqual(status, 0)
        self.assertIn(f"Selected suites: 2\n  tests/pr-create-guidance.bats\n    <- {SKILL} (skill contract)\n", out)
        self.assertEqual(
            [command for command, _ in self.commands],
            [
                ["python3", "-m", "unittest", "discover", "-s", "tests/python", "-p", "test_pr_create_preflight.py"],
                ["bats", "tests/pr-create-guidance.bats"],
            ],
        )
        self.assertEqual({cwd for _, cwd in self.commands}, {self.plugin})
        self.assertIn("all 2 selected suites passed", out)

    def test_unmapped_files_are_reported_and_nothing_runs(self) -> None:
        self.write("notes.md")
        status, out, _ = self.main()
        self.assertEqual(status, 0)
        self.assertIn("Files with no mapped suite: 1; run make lint and the checks docs/code-map.md lists", out)
        self.assertIn("\n  notes.md\n", out)
        self.assertIn("No tests ran.", out)
        self.assertEqual(self.commands, [])

    def test_every_runner_runs_and_a_failure_exits_one(self) -> None:
        self.write("plugin/scripts/check.js")
        self.write("plugin/scripts/risk-signals.py")
        self.statuses = {"node": 3, "bats": 1}
        status, _, err = self.main()
        self.assertEqual(status, 1)
        self.assertEqual([command[0] for command, _ in self.commands], ["node", "python3", "bats"])
        self.assertIn("node, bats suites failed", err)

    def test_a_missing_base_is_reported(self) -> None:
        self.write("notes.md")
        _, _, err = self.main("--base", "origin/missing")
        self.assertIn("origin/missing not found; only uncommitted and untracked files count.", err)


class SuitesForTests(MainFixture):
    def test_lookup_accepts_each_path_base_and_runs_nothing(self) -> None:
        source = "plugin/scripts/risk-signals.py"
        self.write(source)
        for spelling in (source, "scripts/risk-signals.py", str(self.repo / source)):
            with self.subTest(spelling=spelling):
                status, out, err = self.main("--suites-for", spelling)
                self.assertEqual((status, err), (0, ""))
                self.assertIn(f"  tests/risk.bats\n    <- {source} (runs the script)\n", out)
                self.assertIn("  tests/python/test_risk_signals.py\n", out)
        self.assertEqual(self.commands, [])

    def test_lookup_fails_for_a_file_without_a_suite_and_for_an_unknown_path(self) -> None:
        self.write("notes.md")
        status, out, _ = self.main("--suites-for", "notes.md")
        self.assertEqual(status, 1)
        self.assertIn("  notes.md\n", out)
        status, out, err = self.main("--suites-for", "missing.md")
        self.assertEqual((status, out), (1, ""))
        self.assertIn("not a file in this repository: missing.md", err)


class RepositoryInventoryTests(unittest.TestCase):
    def suites_by_path(self, *files: str) -> dict[str, list[str]]:
        """Select suites for plugin files in one lookup, because each one reads every source and suite."""
        root = SCRIPT_PATH.parents[1]
        inventory = json.loads((root / changed_tests.INVENTORY).read_text(encoding="utf-8"))
        paths = {f"{root.name}/{file}": file for file in files}
        suites, unmapped = changed_tests.select_suites(list(paths), inventory, root.parent, root.name)
        self.assertEqual(unmapped, [])
        selected: dict[str, list[str]] = {file: [] for file in files}
        for suite, reasons in suites.items():
            for path in dict.fromkeys(reason.split(" (")[0] for reason in reasons):
                selected[paths[path]].append(suite.removeprefix(f"{root.name}/tests/"))
        return selected

    def test_path_entries_name_existing_files_and_runnable_suites(self) -> None:
        root = SCRIPT_PATH.parents[1]
        inventory = json.loads((root / changed_tests.INVENTORY).read_text(encoding="utf-8"))
        for path, suites in inventory["path_suites"].items():
            with self.subTest(path=path):
                # The coverage gate checks that a pattern matches a file.
                self.assertTrue("*" in path or (root.parent / path).is_file())
                for suite in suites:
                    self.assertTrue(changed_tests.runner_for(suite, root.name), suite)
                    self.assertTrue((root.parent / suite).is_file(), suite)

    def test_shared_references_and_agents_select_their_guidance_suites(self) -> None:
        expected = {
            "shared/agents/references/resumable-fanout.md": "codebase-audit-guidance.bats",
            "shared/architecture/references/architecture-language.md": "module-design-guidance.bats",
            "shared/findings/references/findings-intake.md": "finding-disputes-guidance.bats",
            "agents/code-reviewer.md": "review-execution-guidance.bats",
        }
        for reference, suites in self.suites_by_path(*expected).items():
            with self.subTest(reference=reference):
                self.assertTrue((SCRIPT_PATH.parents[1] / reference).is_file())
                self.assertIn(expected[reference], suites)

    def test_every_measured_source_selects_a_suite_and_each_pattern_matches(self) -> None:
        root = SCRIPT_PATH.parents[1]
        inventory = json.loads((root / changed_tests.INVENTORY).read_text(encoding="utf-8"))
        # The threshold only bounds measured_floors, which this test does not read.
        coverage = coverage_gate.load_inventory(inventory, root.parent, root.name, 100)
        sources = coverage["python"].measured + coverage["javascript"].measured
        _, unmapped = changed_tests.select_suites(sources, inventory, root.parent, root.name)
        self.assertEqual(unmapped, [])
        for suite, patterns in inventory["measured_suites"].items():
            self.assertTrue(changed_tests.runner_for(suite, root.name), suite)
            self.assertTrue((root.parent / suite).is_file(), suite)
            self.assertTrue(patterns, suite)
            for pattern in patterns:
                self.assertTrue(any(fnmatchcase(path, pattern) for path in sources), pattern)

    def test_a_shared_library_selects_the_suites_of_its_users(self) -> None:
        expected = {
            "scripts/lib/pr_checks.py": {
                "pr-review-queue.bats",
                "python/test_author_queue.py",
                "python/test_pr_checks.py",
                "python/test_pr_watch.py",
                "python/test_shape_snapshot.py",
                "python/test_showtime.py",
                "python/test_showtime_merge.py",
                "python/test_showtime_rules.py",
                "python/test_stack_overview.py",
            },
            "scripts/lib/review_threads.py": {"python/test_showtime.py", "python/test_showtime_rules.py"},
            "scripts/lib/plan_text.py": {"plan-to-pr-validation.bats", "python/test_plan_text.py"},
            "scripts/lib/hidden_edits.py": {
                "pr-create-guidance.bats",
                "pr-rebase-batch.bats",
                "recreate-commits-base.bats",
            },
        }
        for library, suites in self.suites_by_path(*expected).items():
            with self.subTest(library=library):
                self.assertLessEqual(expected[library], set(suites))

    def test_module_rules_select_only_the_suites_that_run_the_module(self) -> None:
        expected = {
            "scripts/convert-plugin.js": ["convert-plugin.bats", "node/converter-integration.test.js"],
            "scripts/convert-plugin/codex-transformer.js": [
                "node/codex-hook-compat.test.js",
                "node/converter-build.test.js",
                "node/converter-core.test.js",
                "node/converter-integration.test.js",
            ],
            "hooks/lib/command_safety/lexer.py": [
                "block-rm-rf.bats",
                "confirm-review-responses.bats",
                "python/test_git_command_parser.py",
            ],
            "hooks/lib/hook_runtime/core.py": [
                "python/test_hook_runtime.py",
                "skill-usage-stats.bats",
                "update-check.bats",
            ],
            "scripts/lint_skill_contracts/checks/mechanical.py": [
                "lint-skill-contracts-mechanical.bats",
                "python/test_component_metadata.py",
                "python/test_lint_skill_contracts.py",
            ],
        }
        self.assertEqual(self.suites_by_path(*expected), expected)

    def test_the_real_inventory_maps_a_skill_and_a_source(self) -> None:
        plugin_root = SCRIPT_PATH.parents[1]
        inventory = json.loads((plugin_root / changed_tests.INVENTORY).read_text(encoding="utf-8"))
        plugin = plugin_root.name
        suites, unmapped = changed_tests.select_suites(
            [f"{plugin}/skills/pr:create/SKILL.md", f"{plugin}/scripts/changed-tests.py"],
            inventory,
            plugin_root.parent,
            plugin,
        )
        self.assertIn(f"{plugin}/tests/pr-create-guidance.bats", suites)
        self.assertIn(f"{plugin}/tests/python/test_changed_tests.py", suites)
        self.assertEqual(unmapped, [])


if __name__ == "__main__":
    unittest.main()
