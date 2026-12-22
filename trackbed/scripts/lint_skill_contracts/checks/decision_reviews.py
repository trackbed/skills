"""Warn when a proposed decision record is past the review date it set for itself."""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from ..io import read_text, rel
from .types import CheckResult, LintContext

LABEL = "decision reviews"
STATUS = re.compile(r"^- Status:\s*(?P<status>\S+)", re.M)
REVIEW = re.compile(r"^- Decision review:(?P<value>.*)$", re.M)
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")


def record_header(text: str) -> str:
    """The metadata list above the first section, where a record states its status and review date."""
    return text.split("\n## ", 1)[0]


def review_date(value: str) -> dt.date | None:
    """The first date on the line. A note about an earlier date may follow it."""
    match = ISO_DATE.search(value)
    if match is None:
        return None
    try:
        return dt.date.fromisoformat(match[0])
    except ValueError:
        return None


def review_records(root: Path, pattern: str, today: dt.date) -> CheckResult:
    """Check every record that matches `pattern`. A review is overdue from the day after its date."""
    result = CheckResult()
    for path in sorted(root.glob(pattern)):
        header = record_header(read_text(path))
        review = REVIEW.search(header)
        if review is None:
            continue
        relative = rel(path, root)
        due = review_date(review["value"])
        if due is None:
            result.failures.append(f"{LABEL}: {relative} needs a real YYYY-MM-DD date after 'Decision review:'")
            continue
        status = STATUS.search(header)
        if status is not None and status["status"] == "PROPOSED" and due < today:
            result.warnings.append(
                f"{LABEL}: {relative} is still PROPOSED after its review date {due.isoformat()}; "
                "ask the maintainer to accept, reject, or re-date it"
            )
    return result


def check_decision_reviews(context: LintContext) -> CheckResult:
    config = context.registry.get("decision_reviews")
    if config is None:
        return CheckResult()
    pattern = config.get("glob") if isinstance(config, dict) else None
    if not isinstance(pattern, str) or not pattern:
        return CheckResult(failures=[f"{LABEL}: glob must be a non-empty path pattern"])
    return review_records(context.root, pattern, dt.datetime.now(dt.UTC).date())
