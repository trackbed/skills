"""Keep large source files from growing without a reviewed decision.

Each budget covers one kind of file. A file at or above `warn_lines` is reported
as size debt, and `baseline` records the length a reviewer accepted. A file that
passes its accepted length, or `warn_lines` when it has none, by more than
`growth_allowance` lines fails the lint. A budget without an allowance only warns.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from ..io import read_text, rel, skill_paths
from .types import CheckResult


@dataclass(frozen=True)
class SizeBudget:
    name: str
    globs: tuple[str, ...]
    warn_lines: int
    baseline: Mapping[str, int]
    excluded: frozenset[str]
    growth_allowance: int | None


def is_count(value: object, *, minimum: int = 1) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum


def text_items(value: object) -> list[str] | None:
    """The entries of a list of non-empty strings, or None for anything else."""
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        return None
    return value


def read_budget(entry: Mapping[str, object]) -> SizeBudget | None:
    """Return the budget, or None when any field has the wrong type."""
    name, warn_lines, allowance = entry.get("name"), entry.get("warn_lines"), entry.get("growth_allowance")
    globs, excluded = text_items(entry.get("globs")), text_items(entry.get("excluded", []))
    baseline = entry.get("baseline", {})
    if not isinstance(name, str) or not name or not globs or excluded is None:
        return None
    if not isinstance(warn_lines, int) or not is_count(warn_lines):
        return None
    if allowance is not None and (not isinstance(allowance, int) or not is_count(allowance, minimum=0)):
        return None
    if not isinstance(baseline, dict) or not all(
        isinstance(path, str) and path and is_count(lines) for path, lines in baseline.items()
    ):
        return None
    return SizeBudget(name, tuple(globs), warn_lines, baseline, frozenset(excluded), allowance)


def lines_text(count: int) -> str:
    return f"{count} line" if count == 1 else f"{count} lines"


def check_file(budget: SizeBudget, relative: str, line_count: int, result: CheckResult) -> None:
    """Report one file's size debt, and fail when it has outgrown what was accepted."""
    accepted = budget.baseline.get(relative)
    if line_count < budget.warn_lines:
        if accepted is not None:
            result.warnings.append(
                f"mechanical: {budget.name} size baseline can be removed: {relative} has "
                f"{line_count} lines (warn at {budget.warn_lines})"
            )
        return

    start = budget.warn_lines if accepted is None else accepted
    if budget.growth_allowance is not None and line_count > start + budget.growth_allowance:
        source = "the warning threshold" if accepted is None else "its baseline"
        result.failures.append(
            f"mechanical: {budget.name} size limit: {relative} has {line_count} lines, more than "
            f"{budget.growth_allowance} above {source} of {start}; split the file, or record {line_count} as its "
            "reviewed baseline in synced-contracts.yaml and say in the Pull Request why it should stay whole"
        )
        return
    if accepted is None:
        result.warnings.append(
            f"mechanical: {budget.name} size budget: unbaselined {relative} has "
            f"{line_count} lines (warn at {budget.warn_lines}); shrink it or record the reviewed baseline"
        )
        return

    delta = line_count - accepted
    if delta > 0:
        comparison = f"{lines_text(delta)} above baseline {accepted}"
    elif delta < 0:
        comparison = f"{lines_text(-delta)} below baseline {accepted}; lower the baseline"
    else:
        comparison = f"at baseline {accepted}"
    result.warnings.append(
        f"mechanical: {budget.name} size baseline: {relative} has {line_count} lines "
        f"({comparison}; warn at {budget.warn_lines})"
    )


def check_file_sizes(root: Path, budgets: object) -> CheckResult:
    result = CheckResult()
    if not isinstance(budgets, list):
        result.failures.append("mechanical: file_line_budgets must be an array")
        return result
    for entry in budgets:
        if not isinstance(entry, dict):
            result.failures.append("mechanical: each file_line_budgets entry must be an object")
            continue
        budget = read_budget(entry)
        if budget is None:
            result.failures.append(
                "mechanical: file line budget entries require a name, non-empty globs, "
                "a positive warn_lines integer, a path-to-line-count baseline, path exclusions, "
                "and a growth_allowance that is absent or a non-negative integer"
            )
            continue
        discovered = {rel(path, root): path for pattern in budget.globs for path in skill_paths(root, pattern)}
        for relative in sorted(discovered.keys() - budget.excluded):
            check_file(budget, relative, len(read_text(discovered[relative]).splitlines()), result)
        for relative in sorted(budget.baseline.keys() - (discovered.keys() - budget.excluded)):
            result.warnings.append(
                f"mechanical: {budget.name} size baseline is not discovered: {relative}; remove or fix the entry"
            )
    return result
