from __future__ import annotations

from pathlib import Path

from ..io import JsonObject
from ..skill_suites import apply_exceptions, parse_exceptions, scan_suites
from .types import CheckResult


def check_suite_references(
    root: Path, inventory: JsonObject, discovered: set[str]
) -> tuple[CheckResult, dict[str, set[str]]]:
    """Check the coverage exceptions and return the derived suite-to-skills coverage."""
    result = CheckResult()
    scan = scan_suites(root, discovered, "trackbed")
    exceptions, problems = parse_exceptions(inventory)
    result.failures.extend(f"mechanical: {problem}" for problem in problems)
    seen: set[tuple[str, str]] = set()
    for exception in exceptions:
        for skill in exception.skills:
            pair = f"{exception.suite} -> {skill}"
            if (exception.suite, skill) in seen:
                result.failures.append(f"mechanical: duplicate skill contract exception: {pair}")
            seen.add((exception.suite, skill))
            if exception.suite not in scan or skill not in discovered:
                result.failures.append(f"mechanical: unknown suite or skill in contract exception: {pair}")
            elif exception.kind == "incidental" and skill not in scan[exception.suite]:
                result.failures.append(
                    f"mechanical: stale incidental skill contract exception: {pair}; "
                    "the suite no longer names the skill, so remove the exception"
                )
            elif exception.kind == "indirect" and skill in scan[exception.suite]:
                result.failures.append(
                    f"mechanical: redundant indirect skill contract exception: {pair}; "
                    "the suite names the skill directly, so remove the exception"
                )
    return result, apply_exceptions(scan, exceptions)
