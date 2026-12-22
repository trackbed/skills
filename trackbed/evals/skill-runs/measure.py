"""Offline diagnostics for installed instructions and independently audited task runs."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import subprocess
import tempfile
from pathlib import Path
from typing import Literal, TypedDict, cast

PLUGIN = Path(__file__).resolve().parents[2]
CASES = Path(__file__).with_name("cases.json")
Metric = Literal["input", "cached", "output", "reasoning", "tool_bytes", "launches", "retries"]
METRICS: tuple[Metric, ...] = ("input", "cached", "output", "reasoning", "tool_bytes", "launches", "retries")


class FootprintConfig(TypedDict):
    """`common_path_reads` maps a skill to the files it reads at startup, as `read_size` specs."""

    common_path_reads: dict[str, list[str]]
    warn_proxy_tokens: int


class FootprintRow(TypedDict):
    """Token estimates; `startup_proxy` is None for a skill without configured startup reads."""

    name: str
    kind: str
    entry_proxy: int
    startup_proxy: int | None
    warn: bool


class RunCase(TypedDict):
    """The expected skill, result, and effects of one prompt in cases.json; `skill` is None when none should run."""

    id: str
    skill: str | None
    result: str
    effects: list[str]


class RunAttempt(TypedDict):
    """One audited run; `usage` holds a record for the parent and for each agent it launched."""

    id: str
    trace: object
    usage: list[dict[Metric, int]]
    elapsed_ms: int
    skill: str | None
    result: str
    evidence_verified: bool
    violations: list[str]
    effects: list[str]


class RunResult(TypedDict):
    """`selection` means the expected skill ran, and `execution` that the run met every other expectation."""

    id: str
    trace: str
    selection: bool
    execution: bool
    passed: bool


class RunReport(TypedDict):
    results: list[RunResult]
    passed: bool
    successes: int
    usage: dict[Metric, int]
    uncached_input: int
    tokens_per_success: float | None
    median_ms: float
    p95_ms: int


def read_size(root: Path, spec: str) -> int:
    """The bytes of `path`, or with `path#before=text`, the bytes before that text."""
    relative, _, stop = spec.partition("#before=")
    content = (root / relative).read_bytes()
    if stop:
        content, found, _ = content.partition(stop.encode())
        if not found:
            raise ValueError(f"Missing read boundary: {spec}")
    return len(content)


def footprint(root: Path, config: FootprintConfig) -> list[FootprintRow]:
    """Estimate each converted skill's instruction size, largest first; raise ValueError for an unknown skill."""
    reads = config["common_path_reads"]
    rows: list[FootprintRow] = []
    for entry in sorted((root / "skills").glob("*/SKILL.md")):
        name = entry.parent.name
        kind = "explicit" if (entry.parent / "agents/openai.yaml").exists() else "implicit"
        if (PLUGIN / "agents" / f"{name}.md").is_file():
            kind = "agent"
        size = entry.stat().st_size
        startup = size + sum(read_size(root, spec) for spec in reads.get(name, []))
        rows.append(
            {
                "name": name,
                "kind": kind,
                "entry_proxy": math.ceil(size / 4),
                "startup_proxy": math.ceil(startup / 4) if name in reads else None,
                "warn": math.ceil(startup / 4) >= config["warn_proxy_tokens"],
            }
        )
    missing = set(reads).difference(row["name"] for row in rows)
    if not rows or missing:
        raise ValueError(f"Missing converted skills: {sorted(missing)}")
    return sorted(rows, key=lambda row: row["startup_proxy"] or row["entry_proxy"], reverse=True)


def report_footprint() -> None:
    """Convert the plugin to its Codex form in a temporary directory and print the size of each skill."""
    config = json.loads((PLUGIN / "scripts/synced-contracts.yaml").read_text())["mechanical"]["converted_footprint"]
    with tempfile.TemporaryDirectory() as directory:
        subprocess.run(["node", "scripts/convert-plugin.js", "build", ".", "--out", directory], cwd=PLUGIN, check=True)
        rows = footprint(Path(directory) / "plugins/trackbed", config)
    print("Converted UTF-8 bytes / 4, rounded up. Startup includes entry. - = unprofiled. * = inspect, not a limit.")
    print("   Entry  Startup  Kind      Name")
    for row in rows:
        print(
            f"{'*' if row['warn'] else ' '} {row['entry_proxy']:6} {row['startup_proxy'] or '-':>8}"
            f"  {row['kind']:9} {row['name']}"
        )


def score(cases: list[RunCase], attempts: list[RunAttempt]) -> RunReport:
    """Compare audited runs with their cases and total the usage.

    A run passes when it chose the expected skill and matched the result and effects, with verified evidence and no
    violations. Raise ValueError when a case has no run, two runs share a host trace, or the usage does not add up.
    """
    expected = {case["id"]: case for case in cases}
    traces: set[str] = set()
    results: list[RunResult] = []
    totals = dict.fromkeys(METRICS, 0)
    elapsed: list[int] = []
    for run in attempts:
        case = expected[run["id"]]
        trace = run["trace"]
        if not isinstance(trace, str) or not trace.strip() or trace in traces or not run["usage"]:
            raise ValueError("Each attempt requires a unique host trace and usage")
        traces.add(trace)
        if type(run["elapsed_ms"]) is not int or run["elapsed_ms"] <= 0:
            raise ValueError("Expected wall-clock milliseconds")
        elapsed.append(run["elapsed_ms"])
        for actor in run["usage"]:
            for key in METRICS:
                if type(actor[key]) is not int or actor[key] < 0:
                    raise ValueError(f"Invalid {key} in {trace}")
                totals[key] += actor[key]
            if actor["cached"] > actor["input"] or actor["reasoning"] > actor["output"]:
                raise ValueError(f"Invalid usage breakdown in {trace}")
        if len(run["usage"]) != 1 + sum(actor["launches"] for actor in run["usage"]):
            raise ValueError(f"Expected one usage record for the parent and each launch in {trace}")
        selected = run["skill"] == case["skill"]
        completed = (
            run["result"] == case["result"]
            and run["evidence_verified"] is True
            and run["violations"] == []
            and sorted(run["effects"]) == sorted(case["effects"])
        )
        results.append(
            {
                "id": run["id"],
                "trace": trace,
                "selection": selected,
                "execution": completed,
                "passed": selected and completed,
            }
        )
    missing = set(expected).difference(result["id"] for result in results)
    if missing or not elapsed:
        raise ValueError(f"Missing cases: {sorted(missing)}")
    successes = sum(result["passed"] for result in results)
    tokens = totals["input"] + totals["output"]
    return {
        "results": results,
        "passed": successes == len(results),
        "successes": successes,
        "usage": totals,
        "uncached_input": totals["input"] - totals["cached"],
        "tokens_per_success": tokens / successes if successes else None,
        "median_ms": statistics.median(elapsed),
        "p95_ms": sorted(elapsed)[math.ceil(len(elapsed) * 0.95) - 1],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("footprint")
    commands.add_parser("score").add_argument("observations", type=Path)
    args = parser.parse_args()
    if args.command == "footprint":
        report_footprint()
        return 0
    try:
        cases = cast("list[RunCase]", json.loads(CASES.read_text()))
        report = score(cases, cast("list[RunAttempt]", json.loads(args.observations.read_text())))
    except (KeyError, TypeError, ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
