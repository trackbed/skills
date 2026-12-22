#!/usr/bin/env python3
"""Run unittest files side by side, each in its own process.

  python3 tests/run_python_tests.py [--jobs N] [--pattern GLOB] [--trace COVERDIR] TEST_DIR ...

Runs from the plugin directory; `make test-python` and `make coverage-python`
are the usual entry points. A separate process per file keeps one file's
imports and `sys.path` changes from reaching the next. A passing file prints
one line; a failing file prints its whole output. With --trace each file runs
under tests/test_helper/traced_unittest.py, and the merged line counts are
printed as one trace summary after the last file, with the listings written to
COVERDIR. It exits 1 when a file fails or no file matches.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
import time
import trace
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FileResult:
    file: Path
    returncode: int
    output: str
    seconds: float

    @property
    def summary(self) -> str:
        ran = re.search(r"^Ran (\d+) tests? in ", self.output, re.MULTILINE)
        status = "ok" if self.returncode == 0 else "FAILED"
        return f"{status} {self.file} ({ran.group(1) if ran else 0} tests, {self.seconds:.1f}s)"


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def discover(directories: Sequence[Path], pattern: str) -> list[Path]:
    """List the test files, largest first, so a slow file is not left to run alone at the end."""
    files = [file for directory in directories for file in directory.glob(pattern) if file.is_file()]
    return sorted(files, key=lambda file: (-file.stat().st_size, str(file)))


def run_file(file: Path, counts: Path | None) -> FileResult:
    """Run one test file, writing its line counts to counts when given."""
    if counts is None:
        command = [sys.executable, "-m", "unittest", "discover", "-s", str(file.parent), "-p", file.name]
    else:
        command = [sys.executable, "-m", "tests.test_helper.traced_unittest"]
        command += ["--counts", str(counts), "--pattern", file.name, str(file.parent)]
    started = time.monotonic()
    result = subprocess.run(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", check=False
    )
    return FileResult(file, result.returncode, result.stdout, time.monotonic() - started)


def print_trace_summary(counts: Sequence[Path], coverdir: str) -> None:
    """Merge the per-file line counts and print one coverage row per traced module."""
    merged = trace.CoverageResults()
    for path in counts:
        merged.update(trace.CoverageResults(infile=str(path)))
    merged.write_results(show_missing=True, summary=True, coverdir=coverdir)


def main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(description="Run unittest files side by side, each in its own process.")
    parser.add_argument("--jobs", type=positive_int, default=1, help="files to run at a time")
    parser.add_argument("--pattern", default="test_*.py", help="file name glob in each directory")
    parser.add_argument("--trace", metavar="COVERDIR", help="measure line coverage and write listings here")
    parser.add_argument("directories", nargs="+", type=Path)
    args = parser.parse_args(argv)

    files = discover(args.directories, args.pattern)
    if not files:
        print(f"No test files match {args.pattern} in {', '.join(map(str, args.directories))}", file=sys.stderr)
        return 1

    failed: list[FileResult] = []
    with tempfile.TemporaryDirectory() as tmpdir, ThreadPoolExecutor(max_workers=args.jobs) as workers:
        counts = [Path(tmpdir) / f"{index}.counts" for index in range(len(files))] if args.trace else []
        runs = [workers.submit(run_file, file, counts[index] if counts else None) for index, file in enumerate(files)]
        for run in as_completed(runs):
            result = run.result()
            print(result.summary, flush=True)
            if result.returncode:
                failed.append(result)
                print(result.output, flush=True)
        if args.trace and not failed:
            print_trace_summary(counts, args.trace)
    if failed:
        print(f"{len(failed)} of {len(files)} Python test files failed:", file=sys.stderr)
        for result in failed:
            print(f"  {result.file}", file=sys.stderr)
        return 1
    print(f"All {len(files)} Python test files passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
