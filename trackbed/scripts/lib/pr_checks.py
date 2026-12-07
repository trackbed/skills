"""Read GitHub PR checks and classify checks from gh or a GraphQL rollup."""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterable, Mapping
from typing import Any, Literal

import review_process

PR_URL_RE = re.compile(r"https://(?P<host>[^/\s]+)/(?P<owner>[^/\s]+)/(?P<name>[^/\s]+)/pull/(?P<number>\d+)")

CheckBucket = Literal["pass", "skipping", "fail", "cancel", "pending"]
CheckResult = Literal["passing", "failing", "pending", "cancelled"]
CheckState = Literal[CheckResult, "none"]
Json = dict[str, Any]

_CONCLUSION_BUCKETS: dict[str, CheckBucket] = {
    "SUCCESS": "pass",
    "NEUTRAL": "skipping",
    "SKIPPED": "skipping",
    "FAILURE": "fail",
    "ERROR": "fail",
    "TIMED_OUT": "fail",
    "STARTUP_FAILURE": "fail",
    "ACTION_REQUIRED": "fail",
    "STALE": "fail",
    "CANCELLED": "cancel",
}
_BUCKET_STATES: dict[CheckBucket, CheckResult] = {
    "pass": "passing",
    "skipping": "passing",
    "fail": "failing",
    "cancel": "cancelled",
    "pending": "pending",
}


def conclusion_bucket(result: object) -> CheckBucket:
    return _CONCLUSION_BUCKETS.get(result, "pending") if isinstance(result, str) else "pending"


def bucket_state(bucket: CheckBucket, *, cancelled_is_failure: bool = True) -> CheckResult:
    """Merge and author modes count cancellation as failure. Reviewer mode shows it separately."""
    state = _BUCKET_STATES[bucket]
    return "failing" if state == "cancelled" and cancelled_is_failure else state


def conclusion_state(result: object, *, cancelled_is_failure: bool = True) -> CheckResult:
    return bucket_state(conclusion_bucket(result), cancelled_is_failure=cancelled_is_failure)


def rollup_check_state(row: Mapping[str, object], *, cancelled_is_failure: bool = True) -> CheckResult:
    if row.get("status") not in (None, "COMPLETED"):
        return "pending"
    return conclusion_state(row.get("conclusion") or row.get("state"), cancelled_is_failure=cancelled_is_failure)


def pr_rollup(pr: Json) -> Json:
    commits = (pr.get("commits") or {}).get("nodes") or [{}]
    rollup: Json | None = ((commits[0] or {}).get("commit") or {}).get("statusCheckRollup")
    return {} if rollup is None else rollup


def summarize_states(states: Iterable[CheckResult]) -> CheckState:
    seen = set(states)
    precedence: tuple[CheckResult, ...] = ("failing", "pending", "cancelled", "passing")
    return next((state for state in precedence if state in seen), "none")


def read_checks(
    *,
    timeout: int,
    error: type[Exception],
    number: int | None = None,
    repo: str | None = None,
    required: bool = False,
) -> list[Json]:
    """Read check rows, including when gh reports failed or pending checks via its exit status."""
    argv = ["gh", "pr", "checks"]
    if number is not None:
        argv.append(str(number))
    if repo is not None:
        argv.extend(("--repo", repo))
    argv.extend(("--json", "name,state,link,workflow"))
    if required:
        argv.append("--required")
    result = review_process.run(argv, timeout)
    label = "the Pull Request checks" if number is None else f"the checks of Pull Request #{number}"
    if not result.stdout.strip() and re.search(rb"^no (?:required )?checks reported\b", result.stderr, re.MULTILINE):
        return []
    try:
        rows = json.loads(result.stdout)
    except ValueError as parse_error:
        message = review_process.tail(result.stderr)
        raise error(f"could not read {label}: {message or f'gh exited {result.returncode}'}") from parse_error
    if not isinstance(rows, list):
        raise error(f"could not read {label}: expected a JSON list")
    if any(not isinstance(row, dict) for row in rows):
        raise error(f"could not parse {label}")
    return rows


def annotate_reviewer_checks(prs: list[Json]) -> None:
    """Attach shared CI states to the rollups read by the shell reviewer queue."""
    for pr in prs:
        rollup = pr_rollup(pr)
        if not rollup:
            continue
        rollup["ciState"] = conclusion_state(rollup.get("state"), cancelled_is_failure=False)
        for check in (rollup.get("contexts") or {}).get("nodes") or []:
            if isinstance(check, dict):
                check["ciState"] = rollup_check_state(check, cancelled_is_failure=False)


if __name__ == "__main__":
    prs = json.load(sys.stdin)
    annotate_reviewer_checks(prs)
    json.dump(prs, sys.stdout)
