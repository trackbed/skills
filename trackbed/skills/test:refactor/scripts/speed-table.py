#!/usr/bin/env python3
"""Turn per-test timings into Markdown tables of test time per category.

  python3 speed-table.py --files <run>
  python3 speed-table.py --map <map.json> <pass> [<rerun>...]
  python3 speed-table.py --map <map.json> --over <pass>
  python3 speed-table.py --slowest <n> <pass> [<rerun>...]

A run is one of:

- a log of `file_ms <ms> <file>` and `test_ms <ms> <file> > <test name>` lines, as the
  bundled Vitest and Playwright reporters print them;
- a JUnit XML report; or
- a directory of JUnit XML reports, read together as one run.

A JUnit test's file is its `file` attribute, its suite's `file` attribute, its suite's name
when that looks like a path, or else its `classname`. A suite that names its own file that
way, holds only that file's tests, and records its time gives the file a setup cost: the
suite's time minus its tests' time. A run with no setup cost (pytest puts every test in one
suite, and Playwright pays setup per run) shows "—" in the Setup column.

`--files` lists each file of a run with its test count, to build the map. The table's times
come from the pass. A test found in the reruns is judged against its budget by its median
there, so one noisy pass can't flag it. `--over` prints the files to re-run, one per line.
`--slowest` prints the slowest tests and files.

The map is JSON: {"file_budget_ms": 100, "categories": [{"name": "Pure functions",
"budget_ms": 5}, {"name": "Web components"}], "files": {"src/slug.test.ts": "Pure functions"}}.
A file the map leaves out shows as "Unclassified". Exit 2 means invalid input.

Adapted from marekkirejczyk/skills: skills/refactor-tests/scripts/speed-table.mjs at commit
daf174de8ff6f9e3d71c6b2034cd0b7f05e65310, ported to Python with JUnit input, --files, and
--slowest added. Upstream license: MIT, Copyright (c) 2026 Marek Kirejczyk. Full notice:
../references/marekkirejczyk-skills-LICENSE.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence

NO_VALUE = "—"
UNCLASSIFIED = "Unclassified"
FILE_LINE = re.compile(r"^file_ms (\S+) (.+)$")
TEST_LINE = re.compile(r"^test_ms (\S+) (.+?) > (.*)$")
PATH_LIKE = re.compile(r"/|\.[A-Za-z0-9]+$")


class InputError(Exception):
    """A run, map, or argument the script cannot use."""


@dataclass
class Test:
    id: str
    file: str
    name: str
    ms: float


@dataclass
class Run:
    setup_ms_by_file: Dict[str, float] = field(default_factory=dict)
    tests: List[Test] = field(default_factory=list)
    has_setup: bool = False
    _occurrences: Dict[str, int] = field(default_factory=dict)

    def add_test(self, file: str, name: str, ms: float) -> None:
        key = f"{file} > {name}"
        occurrence = self._occurrences.get(key, 0)
        self._occurrences[key] = occurrence + 1
        self.tests.append(Test(f"{key}#{occurrence}", file, name, ms))

    def add_setup(self, file: str, ms: float) -> None:
        self.has_setup = True
        self.setup_ms_by_file[file] = self.setup_ms_by_file.get(file, 0.0) + ms


@dataclass
class Category:
    name: str
    budget_ms: Optional[float]


@dataclass
class SpeedMap:
    categories: List[Category]
    files: Dict[str, str]
    file_budget_ms: Optional[float]

    def category_of(self, file: str) -> str:
        category = self.files.get(file, UNCLASSIFIED)
        if category != UNCLASSIFIED and category not in {c.name for c in self.categories}:
            raise InputError(f"{file} is mapped to \"{category}\", which the map's categories don't declare")
        return category

    def budget_of(self, category: str) -> Optional[float]:
        return next((c.budget_ms for c in self.categories if c.name == category), None)


def number(value: object, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise InputError(f"{what} must be a non-negative number")
    return float(value)


def load_map(path: Path) -> SpeedMap:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise InputError(f"cannot read map {path}: {error}") from error
    if not isinstance(raw, dict) or not isinstance(raw.get("categories"), list):
        raise InputError("the map needs a categories list")
    categories = []
    for entry in raw["categories"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            raise InputError("each category needs a name")
        budget = entry.get("budget_ms")
        categories.append(Category(entry["name"], None if budget is None else number(budget, "budget_ms")))
    files = raw.get("files", {})
    if not isinstance(files, dict) or not all(isinstance(v, str) for v in files.values()):
        raise InputError("files must map each file to a category name")
    file_budget = raw.get("file_budget_ms")
    return SpeedMap(categories, files, None if file_budget is None else number(file_budget, "file_budget_ms"))


def parse_log(text: str) -> Run:
    run = Run()
    for line in text.splitlines():
        file_line = FILE_LINE.match(line)
        test_line = TEST_LINE.match(line)
        if file_line:
            run.add_setup(file_line.group(2), float(file_line.group(1)))
        elif test_line:
            run.add_test(test_line.group(2), test_line.group(3), float(test_line.group(1)))
    return run


def seconds_to_ms(value: Optional[str]) -> Optional[float]:
    try:
        return None if value is None else float(value.replace(",", "")) * 1000
    except ValueError:
        return None


def suite_file(suite: ET.Element) -> Optional[str]:
    name = suite.get("name", "")
    return suite.get("file") or (name if PATH_LIKE.search(name) else None)


def junit_file(case: ET.Element, suite: ET.Element) -> str:
    return case.get("file") or suite_file(suite) or case.get("classname") or suite.get("name") or "unknown"


def parse_junit(reports: Sequence[Path]) -> Run:
    run = Run()
    for report in reports:
        try:
            root = ET.parse(report).getroot()
        except (OSError, ET.ParseError) as error:
            raise InputError(f"cannot read JUnit report {report}: {error}") from error
        # Node's test runner puts test cases straight under <testsuites>, so read every element that holds them.
        for suite in root.iter():
            cases = suite.findall("testcase")
            if suite.tag not in ("testsuite", "testsuites") or not cases:
                continue
            files = set()
            tests_ms = 0.0
            for case in cases:
                if case.find("skipped") is not None:
                    continue
                file = junit_file(case, suite)
                ms = seconds_to_ms(case.get("time")) or 0.0
                files.add(file)
                tests_ms += ms
                run.add_test(file, case.get("name", ""), ms)
            own_file = suite_file(suite) if suite.tag == "testsuite" else None
            suite_ms = seconds_to_ms(suite.get("time"))
            if own_file is not None and files == {own_file} and suite_ms is not None:
                run.add_setup(own_file, max(0.0, suite_ms - tests_ms))
    return run


def read_run(path: Path) -> Run:
    if path.is_dir():
        reports = sorted(path.glob("*.xml"))
        if not reports:
            raise InputError(f"{path} holds no JUnit XML reports")
        return parse_junit(reports)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise InputError(f"cannot read run {path}: {error}") from error
    if text.lstrip().startswith("<"):
        return parse_junit([path])
    return parse_log(text)


def median(values: Sequence[float]) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2


def median_ms_by_test(reruns: Sequence[Run]) -> Dict[str, float]:
    samples: Dict[str, List[float]] = {}
    for rerun in reruns:
        for test in rerun.tests:
            samples.setdefault(test.id, []).append(test.ms)
    return {test_id: median(values) for test_id, values in samples.items()}


def round_half_up(value: float) -> int:
    return int(math.floor(value + 0.5))


def format_duration(ms: float) -> str:
    if ms < 9.95:
        return f"{ms:.1f}".rstrip("0").rstrip(".") + " ms"
    if ms < 999.5:
        return f"{round_half_up(ms)} ms"
    if ms < 59_950:
        return f"{ms / 1000:.1f} sec"
    total_seconds = round_half_up(ms / 1000)
    if total_seconds < 3600:
        return f"{total_seconds // 60}m {total_seconds % 60}sec"
    total_minutes = round_half_up(total_seconds / 60)
    return f"{total_minutes // 60}h {total_minutes % 60}m"


def format_percent(part: float, whole: float) -> str:
    return NO_VALUE if whole == 0 else f"{part / whole * 100:.1f}%"


@dataclass
class Row:
    name: str
    budget_ms: Optional[float] = None
    total_ms: float = 0.0
    setup_ms: float = 0.0
    tests: int = 0
    tests_ms: float = 0.0
    over_budget: int = 0


def rows_by_category(run: Run, speed_map: SpeedMap, medians: Dict[str, float]) -> List[Row]:
    rows = {c.name: Row(c.name, c.budget_ms) for c in speed_map.categories}
    rows[UNCLASSIFIED] = Row(UNCLASSIFIED)
    for file, setup_ms in run.setup_ms_by_file.items():
        row = rows[speed_map.category_of(file)]
        row.setup_ms += setup_ms
        row.total_ms += setup_ms
    for test in run.tests:
        row = rows[speed_map.category_of(test.file)]
        row.tests += 1
        row.tests_ms += test.ms
        row.total_ms += test.ms
        if row.budget_ms is not None and medians.get(test.id, test.ms) > row.budget_ms:
            row.over_budget += 1
    return [row for row in rows.values() if row.tests > 0 or row.setup_ms > 0]


def markdown_table(header: Sequence[str], lines: Sequence[Sequence[str]]) -> str:
    rendered = [header, ["---"] * len(header), *lines]
    return "\n".join(f"| {' | '.join(cells)} |" for cells in rendered)


def category_table(run: Run, speed_map: SpeedMap, medians: Dict[str, float]) -> str:
    rows = rows_by_category(run, speed_map, medians)
    everything = Row("All")
    for row in rows:
        everything.total_ms += row.total_ms
        everything.setup_ms += row.setup_ms
        everything.tests += row.tests
        everything.tests_ms += row.tests_ms
        everything.over_budget += row.over_budget
    with_budget = sum(row.tests for row in rows if row.budget_ms is not None)

    def cells(row: Row) -> List[str]:
        has_budget = row.budget_ms is not None
        is_all = row is everything
        budget_known = has_budget or (is_all and with_budget > 0)
        if has_budget:
            share_over = format_percent(row.over_budget, row.tests)
        else:
            share_over = format_percent(row.over_budget, with_budget) if is_all else NO_VALUE
        return [
            row.name,
            format_duration(row.total_ms),
            format_duration(row.setup_ms) if run.has_setup else NO_VALUE,
            format_percent(row.total_ms, everything.total_ms),
            str(row.tests),
            NO_VALUE if row.tests == 0 else format_duration(row.tests_ms / row.tests),
            format_duration(row.budget_ms) if row.budget_ms is not None else NO_VALUE,
            str(row.over_budget) if budget_known else NO_VALUE,
            share_over,
        ]

    header = [
        "Category",
        "Total",
        "Setup",
        "Time share",
        "Tests",
        "Avg per test",
        "Budget",
        "Over budget",
        "% over budget",
    ]
    return markdown_table(header, [cells(row) for row in [*rows, everything]])


def files_to_rerun(run: Run, speed_map: SpeedMap) -> List[str]:
    files: Dict[str, None] = {}
    for test in run.tests:
        budget = speed_map.budget_of(speed_map.category_of(test.file))
        if budget is not None and test.ms > budget:
            files[test.file] = None
    for file, setup_ms in run.setup_ms_by_file.items():
        if speed_map.file_budget_ms is not None and setup_ms > speed_map.file_budget_ms:
            files[file] = None
    return list(files)


def file_counts(run: Run) -> str:
    counts: Dict[str, int] = {file: 0 for file in run.setup_ms_by_file}
    for test in run.tests:
        counts[test.file] = counts.get(test.file, 0) + 1
    return "\n".join(f"{count}\t{file}" for file, count in sorted(counts.items()))


def slowest(run: Run, medians: Dict[str, float], limit: int) -> str:
    tests = sorted(run.tests, key=lambda t: medians.get(t.id, t.ms), reverse=True)[:limit]
    test_table = markdown_table(
        ["Slowest tests", "Time"],
        [[f"{t.file} > {t.name}", format_duration(medians.get(t.id, t.ms))] for t in tests],
    )
    if not run.has_setup:
        return test_table
    files = sorted(run.setup_ms_by_file.items(), key=lambda item: item[1], reverse=True)[:limit]
    file_table = markdown_table(["Slowest file setup", "Time"], [[f, format_duration(ms)] for f, ms in files])
    return f"{test_table}\n\n{file_table}"


def parse_arguments(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Markdown tables of test time per category.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--files", action="store_true", help="list each file of a run with its test count")
    mode.add_argument("--over", action="store_true", help="list the files to re-run")
    mode.add_argument("--slowest", type=int, metavar="N", help="list the N slowest tests and files")
    parser.add_argument("--map", type=Path, help="the map of files to categories")
    parser.add_argument("runs", nargs="+", type=Path, help="the pass, then any reruns")
    arguments = parser.parse_args(argv)
    needs_map = not (arguments.files or arguments.slowest is not None)
    if needs_map and arguments.map is None:
        parser.error("--map is required for the table and --over")
    if (arguments.files or arguments.over) and len(arguments.runs) != 1:
        parser.error("--files and --over take exactly one run")
    if arguments.slowest is not None and arguments.slowest < 1:
        parser.error("--slowest needs a positive number")
    return arguments


def main(argv: Optional[Sequence[str]] = None) -> int:
    arguments = parse_arguments(sys.argv[1:] if argv is None else argv)
    try:
        runs = [read_run(path) for path in arguments.runs]
        passed, reruns = runs[0], runs[1:]
        if arguments.files:
            output = file_counts(passed)
        elif arguments.slowest is not None:
            output = slowest(passed, median_ms_by_test(reruns), arguments.slowest)
        elif arguments.over:
            output = "\n".join(files_to_rerun(passed, load_map(arguments.map)))
        else:
            output = category_table(passed, load_map(arguments.map), median_ms_by_test(reruns))
    except InputError as error:
        print(f"speed-table: {error}", file=sys.stderr)
        return 2
    if output:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
