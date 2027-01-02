"""Behavioral tests for the trackbed:workflow:plan-investigations helpers.

Each test builds a small Git repository in a temporary directory and runs a helper's CLI entry point in-process.
The table tests hold investigations.json to the audit skills it starts, so a renamed flag or report fails here.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

if __package__:
    from .script_loader import load_script
else:
    from script_loader import load_script

PLUGIN = Path(__file__).resolve().parents[2]
SKILL = PLUGIN / "skills" / "workflow:plan-investigations"
investigations = load_script("plan_investigations", SKILL / "scripts" / "investigations.py")
check_findings = load_script("plan_investigations_check", SKILL / "scripts" / "check-findings.py")
TABLE = {entry["id"]: entry for entry in investigations.load_investigations()}


def skill_text(entry: dict[str, Any]) -> str:
    return (PLUGIN / "skills" / entry["skill"] / "SKILL.md").read_text(encoding="utf-8")


class RepositoryTestCase(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.git("init", "-q", "-b", "main")
        previous = Path.cwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, previous)
        environment = mock.patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop("CONDUCTOR_DEFAULT_BRANCH", None)

    def git(self, *args: str) -> str:
        command = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "-C", str(self.root), *args]
        return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, subject: str, **files: str) -> str:
        """Commit files, given as path=content with `__` for a slash."""
        for name, content in files.items():
            self.write(name.replace("__", "/") + ".py", content)
        self.git("add", "-A")
        self.git("commit", "-qm", subject)
        return self.git("rev-parse", "HEAD")

    def write(self, name: str, content: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def run_helper(self, module: Any, *argv: str) -> tuple[int, dict[str, Any]]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = module.main(list(argv))
        return code, json.loads(output.getvalue())


class SurveyTests(RepositoryTestCase):
    def survey(self) -> dict[str, Any]:
        code, result = self.run_helper(investigations, "survey")
        self.assertEqual(code, 0, result)
        return result

    def test_counts_fixes_where_they_landed(self) -> None:
        self.commit("feat: start", src__sync__engine="a = 1\n", src__ui__view="b = 1\n")
        self.commit("fix: lost update", src__sync__engine="a = 2\n", tests__test_engine="t = 1\n")
        self.commit("Repair a crash on empty input", src__sync__engine="a = 3\n")
        self.commit("feat: prefix the view", src__ui__view="b = 2\n")
        history = self.survey()["signals"]["history"]
        self.assertEqual((history["commits"], history["fixes"]), (4, 2))
        self.assertEqual(history["most_fixed_folders"], [{"path": "src/sync", "fixes": 2, "code_files": 1}])
        self.assertEqual(history["most_fixed_files"], [{"path": "src/sync/engine.py", "fixes": 2}])

    def test_marks_investigations_with_nothing_to_read(self) -> None:
        self.commit("feat: start", src__engine="a = 1\n")
        entries = {entry["id"]: entry for entry in self.survey()["investigations"]}
        misfits = {name for name, entry in entries.items() if not entry["applies"]}
        self.assertEqual(misfits, {"tests", "dependencies", "agent-config", "ui-copy", "fix-lessons"})
        self.assertEqual(entries["ui-copy"]["reason"], "no UI files")

    def test_counts_the_ui_files_the_copy_audit_reads(self) -> None:
        shown = ("a.tsx", "a.component.ts", "mail/a.hbs", "app/views/a.erb", "src/locales/en.json")
        for name in (*shown, "a.ts", "config/en.json", "tests/a.html"):
            self.write(name, "x\n")
        self.commit("feat: start")
        self.assertEqual(self.survey()["signals"]["ui_files"], len(shown))

    def test_surveys_the_default_branch_not_the_checkout(self) -> None:
        base = self.commit("feat: start", src__engine="a = 1\n")
        self.git("update-ref", "refs/remotes/origin/main", base)
        self.commit("feat: unmerged", src__other="b = 1\n")
        result = self.survey()
        self.assertEqual((result["ref"], result["commit"]), ("origin/main", base))
        self.assertTrue(result["head_differs"])
        self.assertEqual(result["signals"]["code_files"], 1)

    def test_lists_earlier_reports_without_reading_vendored_code(self) -> None:
        self.commit("feat: start", src__engine="a = 1\n", node_modules__dep__index="x = 1\n")
        report = self.write(".context/DEPENDENCY_AUDIT.md", "# Report\n")
        signals = self.survey()["signals"]
        self.assertEqual(signals["earlier_reports"], [{"path": str(report), "days_old": 0}])
        self.assertEqual(signals["files"], 1)

    def test_stops_outside_a_repository_and_without_commits(self) -> None:
        self.assertEqual(self.run_helper(investigations, "survey")[1]["reason"], "no_commits")
        with tempfile.TemporaryDirectory() as outside:
            os.chdir(outside)
            code, result = self.run_helper(investigations, "survey")
            os.chdir(self.root)
        self.assertEqual((code, result["reason"]), (1, "not_a_repository"))


class MessageTests(RepositoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.commit("feat: start", src__sync__engine="a = 1\n")
        self.write("app/(group)/page.py", "c = 1\n")
        self.commit("feat: add a page")

    def messages(self, *argv: str) -> list[dict[str, Any]]:
        code, result = self.run_helper(investigations, "messages", *argv)
        self.assertEqual(code, 0, result)
        return result["results"]

    def test_builds_the_host_form_of_a_user_only_command(self) -> None:
        claude = self.messages("--item", "dependencies", "")[0]
        self.assertEqual(claude["message"], "/trackbed:deps-audit --auto")
        self.assertEqual(claude["typed_command"], "/trackbed:deps:audit --auto")
        codex = self.messages("--agent", "codex", "--item", "dependencies", "")[0]
        self.assertEqual(codex["message"], "$trackbed:deps:audit --auto")

    def test_a_path_replaces_the_whole_repository_scope(self) -> None:
        full, scoped = self.messages("--item", "ui-copy", "", "--item", "ui-copy", "src/sync/")
        self.assertEqual(full["typed_command"], "/trackbed:code:copy-review --all")
        self.assertEqual(scoped["typed_command"], "/trackbed:code:copy-review src/sync")
        self.assertRegex(scoped["workspace_name"], r"^Investigation \d{4}-\d\d-\d\d: UI text in src/sync$")

    def test_bug_hunt_sends_the_whole_brief_with_its_area(self) -> None:
        hunt = self.messages("--item", "bug-hunt", "src/sync")[0]
        self.assertTrue(hunt["message"].startswith("Hunt for bugs in `src/sync` of this repository"))
        self.assertNotIn("{scope}", hunt["message"])
        self.assertIsNone(hunt["typed_command"])

    def test_fix_window_shrinks_to_what_the_retrospective_reads_unasked(self) -> None:
        self.assertIn("--since 90 days ago", self.messages("--item", "fix-lessons", "")[0]["message"])
        with mock.patch.object(investigations, "MAX_FIX_WINDOW_COMMITS", 0):
            self.assertIn("--since 7 days ago", self.messages("--item", "fix-lessons", "")[0]["message"])

    def test_refuses_what_the_user_did_not_get_offered(self) -> None:
        refused = {
            ("nope", ""): "investigation_unknown",
            ("security", "src"): "path_unsupported",
            ("tests", "missing"): "path_unknown",
            ("tests", "../outside"): "path_unsafe",
            ("tests", "src --fix"): "path_unsafe",
            ("tests", "src\n/trackbed:pr:create"): "path_unsafe",
            ("fix-lessons", "src/sync/engine.py"): "path_not_folder",
        }
        for (name, path), reason in refused.items():
            with self.subTest(name=name, path=path):
                code, result = self.run_helper(investigations, "messages", "--item", name, path)
                self.assertEqual((code, result["reason"]), (2, reason))

    def test_refuses_a_path_with_a_leading_dash(self) -> None:
        code, result = self.run_helper(investigations, "messages", "--item", "tests", "-fix/")
        self.assertEqual(code, 2)
        # Some Python versions refuse the value in argparse; others pass it on to validate_path.
        self.assertIn(result["reason"], {"usage", "path_unsafe"})

    def test_names_the_parent_of_a_path_it_cannot_send(self) -> None:
        _, result = self.run_helper(investigations, "messages", "--item", "tests", "app/(group)/page.py")
        self.assertIn("'app'", result["message"])

    def test_refuses_duplicates_and_too_many(self) -> None:
        item = ["--item", "tests", ""]
        self.assertEqual(self.run_helper(investigations, "messages", *item * 2)[1]["reason"], "item_duplicate")
        self.assertEqual(self.run_helper(investigations, "messages", *item * 9)[1]["reason"], "too_many_items")


class TableTests(unittest.TestCase):
    def test_flags_and_reports_exist_in_the_skills(self) -> None:
        for name, entry in TABLE.items():
            if "skill" not in entry:
                continue
            with self.subTest(investigation=name):
                text = skill_text(entry)
                hint = re.search(r"^argument-hint: (.+)$", text, re.MULTILINE)
                assert hint is not None
                arguments = " ".join(str(entry.get(key, "")) for key in ("args", "full_args", "path_args"))
                for word in re.findall(r"--[a-z-]+|\b(?:full|path)\b(?!\})", arguments):
                    self.assertIn(word, hint[1])
                if entry["report"]:
                    self.assertIn(entry["report"], text)

    def test_no_investigation_can_edit_code(self) -> None:
        for name, entry in TABLE.items():
            arguments = " ".join(str(entry.get(key, "")) for key in ("args", "full_args", "path_args"))
            with self.subTest(investigation=name):
                self.assertNotRegex(arguments, r"--(?:apply|fix|visual|cross-model|output)")

    def test_collecting_covers_every_report_without_shared_finding_blocks(self) -> None:
        collect = (SKILL / "references" / "collect.md").read_text(encoding="utf-8")
        for name, entry in TABLE.items():
            if "skill" not in entry:
                continue
            skill = PLUGIN / "skills" / entry["skill"]
            documents = "".join(path.read_text(encoding="utf-8") for path in skill.rglob("*.md"))
            if "breakdown-ready-findings.md" not in documents:
                with self.subTest(investigation=name):
                    self.assertIn(f"`{entry['skill']}`", collect.replace("`trackbed:", "`"))

    def test_collection_example_preserves_report_local_ids(self) -> None:
        collect = (SKILL / "references" / "collect.md").read_text(encoding="utf-8")
        example = re.search(r"```markdown\n(### IF-.*?\n)```", collect, re.DOTALL)
        assert example is not None
        blocks = check_findings.split_findings(example[1].splitlines())
        self.assertEqual(len(blocks), 2)
        fields = [check_findings.read_fields(lines) for _, lines in blocks]
        for finding in fields:
            self.assertTrue(finding["Scope notes"])

        # Two bug hunts cite the same line. Only the first shares a repair with the ranked scan.
        restore = "trackbed:workflow:plan-investigations BH-001 [A]"
        badge = "trackbed:workflow:plan-investigations BH-001 [B]"
        caller = "trackbed:code:refactor-opportunities --ranked WA-001"
        self.assertCountEqual(fields[0]["Sources"].split("; "), [restore, caller])
        self.assertEqual(fields[1]["Sources"], badge)


FINDING = """### {id}: Lost update in the engine

- **Severity:** high (native: Critical)
- **Confidence:** MED
- **Locations:** {locations}
- **Evidence:** Two writers read the same value.
- **Suggested fix:** Compare before writing.
- **Effort:** UNVERIFIED: S
- **Sources:** trackbed:workflow:plan-investigations BH-001
"""


class CheckFindingsTests(RepositoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.head = self.commit("feat: start", src__engine="a = 1\nb = 2\nc = 3\n")

    def check(self, *findings: str, tree: str = "clean", commit: str = "") -> tuple[int, dict[str, Any]]:
        body = "\n".join(findings) or "None.\n"
        report = self.write(
            "report.md",
            f"""# Investigation Findings

<!-- trackbed:workflow:plan-investigations -->

## Report Provenance

- **Producer:** trackbed:workflow:plan-investigations --collect
- **Scope:** all
- **Scanned commit:** {commit or self.head}
- **Working tree:** {tree}
- **Base branch:** none
- **Generated:** 2026-12-22
- **Schema:** `breakdown-ready-findings v1`

## Breakdown-Ready Finding Data

{body}
## Not Merged

- **Severity:** this list is not a finding
""",
        )
        return self.run_helper(check_findings, str(report))

    def problems(self, *findings: str, **options: str) -> list[str]:
        code, result = self.check(*findings, **options)
        self.assertEqual((code, result["status"]), (1, "problems"))
        return [item["problem"] for item in result["problems"]]

    def test_accepts_a_valid_report_and_an_empty_one(self) -> None:
        code, result = self.check(FINDING.format(id="IF-001", locations="src/engine.py:1-3"))
        self.assertEqual((code, result["findings"], result["problems"]), (0, 1, []))
        self.assertEqual(self.check()[0], 0)

    def test_reports_locations_that_do_not_exist_at_the_commit(self) -> None:
        self.write("src/new.py", "x = 1\n")
        found = self.problems(FINDING.format(id="IF-001", locations="src/new.py:1; src/engine.py:9; src/engine.py"))
        self.assertEqual(len(found), 3)
        self.assertIn("src/new.py does not exist at the scanned commit", found)

    def test_reports_bad_fields_and_numbering(self) -> None:
        finding = FINDING.format(id="IF-002", locations="src/engine.py:1").replace("** high", "** urgent")
        found = self.problems(finding.replace("- **Effort:** UNVERIFIED: S\n", ""))
        self.assertEqual(len(found), 3, found)

    def test_reports_a_dirty_tree_and_stops_on_an_unknown_commit(self) -> None:
        self.assertEqual(len(self.problems(tree="dirty (2 paths)")), 1)
        code, result = self.check(commit="f" * 40)
        self.assertEqual((code, result["reason"]), (1, "commit_unknown"))

    def test_lists_findings_that_share_lines_as_possible_duplicates(self) -> None:
        code, result = self.check(
            FINDING.format(id="IF-001", locations="src/engine.py:1-2"),
            FINDING.format(id="IF-002", locations="src/engine.py:2"),
            FINDING.format(id="IF-003", locations="src/engine.py:3"),
        )
        self.assertEqual((code, result["overlaps"]), (0, [["IF-001", "IF-002"]]))

    def test_a_finding_without_a_location_needs_low_confidence(self) -> None:
        finding = FINDING.format(id="IF-001", locations="none — holistic")
        self.assertEqual(len(self.problems(finding)), 1)
        for confidence in ("LOW", "UNVERIFIED: LOW"):
            self.assertEqual(self.check(finding.replace("MED", confidence))[0], 0)


if __name__ == "__main__":
    unittest.main()
