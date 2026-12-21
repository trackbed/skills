"""Behavioral tests for the test:refactor speed table.

Each test writes runs and maps to a temporary directory and calls the script's `main` the way the skill runs
it, reading what it prints.
"""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any

try:
    from .script_loader import load_script
except ImportError:
    from script_loader import load_script

SCRIPT = Path(__file__).resolve().parents[2] / "skills" / "test:refactor" / "scripts" / "speed-table.py"
speed_table = load_script("test_refactor_speed_table", SCRIPT)

HEADER = "| Category | Total | Setup | Time share | Tests | Avg per test | Budget | Over budget | % over budget |"
MAP = {
    "file_budget_ms": 100,
    "categories": [{"name": "Pure functions", "budget_ms": 5}, {"name": "Components"}],
    "files": {"src/slug.test.ts": "Pure functions", "src/button.test.ts": "Components"},
}


class SpeedTableCase(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def write(self, name: str, content: str) -> str:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return str(path)

    def map(self, content: Any = MAP) -> str:
        return self.write("map.json", json.dumps(content))

    def run_script(self, *arguments: str) -> tuple[int, str, str]:
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                code = speed_table.main(list(arguments))
            except SystemExit as exit_:
                code = int(exit_.code or 0)
        return code, stdout.getvalue(), stderr.getvalue()

    def lines(self, *arguments: str) -> list[str]:
        code, stdout, stderr = self.run_script(*arguments)
        self.assertEqual((code, stderr), (0, ""))
        return stdout.splitlines()


class CategoryTable(SpeedTableCase):
    def test_a_log_gives_one_row_per_category_then_unclassified_then_all(self) -> None:
        log = self.write(
            "pass.log",
            "\n".join(
                [
                    "file_ms 40.0 src/slug.test.ts",
                    "test_ms 2.0 src/slug.test.ts > slugOf > a plain title",
                    "test_ms 8.0 src/slug.test.ts > slugOf > a long title",
                    "file_ms 30.0 src/button.test.ts",
                    "test_ms 20.0 src/button.test.ts > Button > a click",
                    "file_ms 10.0 src/other.test.ts",
                    "test_ms 1.0 src/other.test.ts > other",
                    "unrelated runner output",
                ]
            ),
        )

        self.assertEqual(
            self.lines("--map", self.map(), log),
            [
                HEADER,
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
                "| Pure functions | 50 ms | 40 ms | 45.0% | 2 | 5 ms | 5 ms | 1 | 50.0% |",
                "| Components | 50 ms | 30 ms | 45.0% | 1 | 20 ms | — | — | — |",
                "| Unclassified | 11 ms | 10 ms | 9.9% | 1 | 1 ms | — | — | — |",
                "| All | 111 ms | 80 ms | 100.0% | 4 | 7.8 ms | — | 1 | 50.0% |",
            ],
        )

    def test_reruns_judge_a_test_by_its_median(self) -> None:
        line = "test_ms {} src/slug.test.ts > slugOf > a title"
        passed = self.write("pass.log", line.format("9.0"))
        reruns = [self.write(f"rerun-{n}.log", line.format(ms)) for n, ms in enumerate(["2.0", "3.0", "30.0"])]

        rows = self.lines("--map", self.map(), passed, *reruns)

        self.assertEqual(rows[2], "| Pure functions | 9 ms | — | 100.0% | 1 | 9 ms | 5 ms | 0 | 0.0% |")

    def test_tests_with_the_same_name_are_judged_apart(self) -> None:
        line = "test_ms {} src/slug.test.ts > repeated\ntest_ms {} src/slug.test.ts > repeated"
        passed = self.write("pass.log", line.format("9.0", "9.0"))
        rerun = self.write("rerun.log", line.format("1.0", "9.0"))

        rows = self.lines("--map", self.map(), passed, rerun)

        self.assertEqual(rows[2], "| Pure functions | 18 ms | — | 100.0% | 2 | 9 ms | 5 ms | 1 | 50.0% |")

    def test_a_file_mapped_to_an_undeclared_category_is_rejected(self) -> None:
        log = self.write("pass.log", "test_ms 1.0 src/slug.test.ts > a")
        speed_map = self.map({"categories": [{"name": "Services"}], "files": {"src/slug.test.ts": "Pure"}})

        code, stdout, stderr = self.run_script("--map", speed_map, log)

        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(
            stderr, "speed-table: src/slug.test.ts is mapped to \"Pure\", which the map's categories don't declare\n"
        )

    def test_a_map_without_categories_is_rejected(self) -> None:
        log = self.write("pass.log", "test_ms 1.0 src/slug.test.ts > a")

        code, _, stderr = self.run_script("--map", self.map({"files": {}}), log)

        self.assertEqual((code, stderr), (2, "speed-table: the map needs a categories list\n"))

    def test_a_negative_budget_is_rejected(self) -> None:
        log = self.write("pass.log", "test_ms 1.0 src/slug.test.ts > a")
        speed_map = self.map({"categories": [{"name": "Pure", "budget_ms": -1}]})

        code, _, stderr = self.run_script("--map", speed_map, log)

        self.assertEqual((code, stderr), (2, "speed-table: budget_ms must be a non-negative number\n"))

    def test_the_table_needs_a_map(self) -> None:
        log = self.write("pass.log", "test_ms 1.0 src/slug.test.ts > a")

        code, _, stderr = self.run_script(log)

        self.assertEqual(code, 2)
        self.assertIn("--map is required for the table and --over", stderr)


class OverBudget(SpeedTableCase):
    def test_lists_each_file_with_a_slow_test_or_slow_setup_once(self) -> None:
        log = self.write(
            "pass.log",
            "\n".join(
                [
                    "file_ms 10.0 src/slug.test.ts",
                    "test_ms 6.0 src/slug.test.ts > a",
                    "test_ms 7.0 src/slug.test.ts > b",
                    "file_ms 150.0 src/button.test.ts",
                    "test_ms 500.0 src/button.test.ts > no budget",
                    "file_ms 20.0 src/fast.test.ts",
                ]
            ),
        )

        self.assertEqual(self.lines("--map", self.map(), "--over", log), ["src/slug.test.ts", "src/button.test.ts"])


class JUnitRuns(SpeedTableCase):
    def test_a_suite_named_for_its_file_gives_the_file_its_setup(self) -> None:
        report = self.write(
            "vitest.xml",
            """<?xml version="1.0"?>
<testsuites>
  <testsuite name="src/slug.test.ts" time="0.050">
    <testcase classname="src/slug.test.ts" name="slugOf &gt; a plain title" time="0.002"/>
    <testcase classname="src/slug.test.ts" name="slugOf &gt; skipped" time="0"><skipped/></testcase>
    <testcase classname="src/slug.test.ts" name="slugOf &gt; a long title" time="0.008"/>
  </testsuite>
</testsuites>""",
        )

        self.assertEqual(self.lines("--files", report), ["2\tsrc/slug.test.ts"])
        self.assertEqual(
            self.lines("--map", self.map(), report)[2],
            "| Pure functions | 50 ms | 40 ms | 100.0% | 2 | 5 ms | 5 ms | 1 | 50.0% |",
        )

    def test_one_suite_for_many_files_gives_no_setup(self) -> None:
        report = self.write(
            "pytest.xml",
            """<testsuites><testsuite name="pytest" time="0.500">
  <testcase classname="tests.test_slug" name="test_plain" file="src/slug.test.ts" time="0.004"/>
  <testcase classname="tests.test_other" name="test_other" time="0.001"/>
</testsuite></testsuites>""",
        )

        self.assertEqual(self.lines("--files", report), ["1\tsrc/slug.test.ts", "1\ttests.test_other"])
        self.assertEqual(
            self.lines("--map", self.map(), report)[2],
            "| Pure functions | 4 ms | — | 80.0% | 1 | 4 ms | 5 ms | 0 | 0.0% |",
        )

    def test_test_cases_straight_under_testsuites_are_read(self) -> None:
        report = self.write(
            "node.xml",
            '<testsuites><testcase name="a" classname="test" file="/repo/a.test.js" time="0.001"/></testsuites>',
        )

        self.assertEqual(self.lines("--files", report), ["1\t/repo/a.test.js"])

    def test_a_directory_of_reports_is_one_run(self) -> None:
        for name in ("TEST-SlugTest.xml", "TEST-ButtonTest.xml"):
            self.write(
                f"reports/{name}",
                f'<testsuite name="com.acme.{name[5:-4]}" time="0.2">'
                f'<testcase classname="com.acme.{name[5:-4]}" name="works" time="0.1"/></testsuite>',
            )

        self.assertEqual(
            self.lines("--files", str(self.root / "reports")), ["1\tcom.acme.ButtonTest", "1\tcom.acme.SlugTest"]
        )

    def test_a_directory_without_reports_is_rejected(self) -> None:
        (self.root / "empty").mkdir()

        code, _, stderr = self.run_script("--files", str(self.root / "empty"))

        self.assertEqual(code, 2)
        self.assertIn("holds no JUnit XML reports", stderr)

    def test_a_broken_report_is_rejected(self) -> None:
        report = self.write("broken.xml", "<testsuites><testsuite>")

        code, _, stderr = self.run_script("--files", report)

        self.assertEqual(code, 2)
        self.assertIn("cannot read JUnit report", stderr)


class Slowest(SpeedTableCase):
    def test_lists_the_slowest_tests_then_the_slowest_file_setup(self) -> None:
        log = self.write(
            "pass.log",
            "file_ms 2000.0 src/a.test.ts\ntest_ms 3.0 src/a.test.ts > fast\n"
            "test_ms 75000.0 src/a.test.ts > slow\nfile_ms 1.0 src/b.test.ts\ntest_ms 9.0 src/b.test.ts > middle",
        )

        self.assertEqual(
            self.lines("--slowest", "2", log),
            [
                "| Slowest tests | Time |",
                "| --- | --- |",
                "| src/a.test.ts > slow | 1m 15sec |",
                "| src/b.test.ts > middle | 9 ms |",
                "",
                "| Slowest file setup | Time |",
                "| --- | --- |",
                "| src/a.test.ts | 2.0 sec |",
                "| src/b.test.ts | 1 ms |",
            ],
        )

    def test_a_run_without_setup_lists_only_tests(self) -> None:
        log = self.write("pass.log", "test_ms 3.0 e2e/a.spec.ts > Checkout > buys")

        self.assertEqual(
            self.lines("--slowest", "5", log),
            ["| Slowest tests | Time |", "| --- | --- |", "| e2e/a.spec.ts > Checkout > buys | 3 ms |"],
        )


class FormatDuration(unittest.TestCase):
    def test_each_unit_at_its_edges(self) -> None:
        cases = {
            0.0: "0 ms",
            2.25: "2.2 ms",
            9.94: "9.9 ms",
            9.95: "10 ms",
            12.5: "13 ms",
            999.4: "999 ms",
            999.5: "1.0 sec",
            59_949: "59.9 sec",
            59_950: "1m 0sec",
            3_599_000: "59m 59sec",
            3_600_000: "1h 0m",
            5_430_000: "1h 31m",
        }
        self.assertEqual({ms: speed_table.format_duration(ms) for ms in cases}, cases)


if __name__ == "__main__":
    unittest.main()
