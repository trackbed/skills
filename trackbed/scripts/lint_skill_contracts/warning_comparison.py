from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

# Compare the measured value, ignoring derived text such as remaining headroom.
_MEASURED_WARNING = re.compile(
    r"(.+?) (?:has|description is|is|score) (\d+(?:\.\d+)?)"
    r"(?: lines| chars| fenced shell blocks)?(?: \(|, below its baseline)"
)


def _warning_measure(warning: str) -> tuple[str, float]:
    match = _MEASURED_WARNING.match(warning)
    if not match:
        return warning, 0
    # A file can shrink below the warning threshold and retain a stale allowance.
    key = re.sub(r" size (?:budget: unbaselined|baseline(?: can be removed)?:) ", " size: ", match[1])
    # Paragraph lines shift when earlier paragraphs are removed. Compare lengths within the file.
    if key.startswith("readme prose: long-paragraph burndown: "):
        key = re.sub(r":\d+$", "", key)
    return key, float(match[2])


@dataclass(frozen=True)
class WarningComparison:
    """How the current warnings differ from the reviewed snapshot.

    `regressions` holds the new and worsened ones, each with a prefix that says which it is.
    """

    regressions: list[str]
    counts: dict[str, int]

    def summary(self) -> str:
        return "Warning comparison: " + ", ".join(f"{count} {label}" for label, count in self.counts.items())


def compare_contract_warnings(root: Path, warnings: list[str]) -> WarningComparison:
    """Compare with the snapshot. Raises OSError or ValueError when it is missing or malformed."""
    """Return a line for each new or worsened warning and a final count.

    Raises OSError or ValueError when the snapshot cannot be used.
    """
    path = root / "trackbed/config/contract-warning-baseline.json"
    baseline = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(baseline, list) or not all(isinstance(item, str) and item.strip() for item in baseline):
        raise ValueError(f"{path.name}: expected a list of warning messages")

    # Reserve exact matches first. A new longer paragraph must not consume
    # the measurements of unchanged paragraphs in the same file.
    previous: dict[str, list[float]] = defaultdict(list)
    for key, value in map(_warning_measure, baseline):
        previous[key].append(value)

    unmatched = []
    counts = dict.fromkeys(("new", "worsened", "unchanged", "improved"), 0)
    for warning in warnings:
        key, value = _warning_measure(warning)
        if value in previous[key]:
            previous[key].remove(value)
            counts["unchanged"] += 1
        else:
            unmatched.append((key, value, warning))

    for values in previous.values():
        values.sort()

    # Match the strongest occurrences first so dropping a duplicate cannot cause a regression.
    regressions = []
    for key, value, warning in sorted(unmatched, key=lambda item: item[1], reverse=True):
        if not previous[key]:
            counts["new"] += 1
            regressions.append(f"New: {warning}")
            continue
        old = previous[key].pop()
        if value > old:
            counts["worsened"] += 1
            regressions.append(f"Worsened ({old:g} -> {value:g}): {warning}")
        else:
            counts["improved"] += 1
    counts["resolved"] = sum(map(len, previous.values()))
    return WarningComparison(regressions, counts)
