"""Read GitHub PR checks and classify checks from gh or a GraphQL rollup."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from typing import Literal, NamedTuple

import review_process
from json_values import JsonObject, as_object, list_value, object_value

PR_URL_RE = re.compile(r"https://(?P<host>[^/\s]+)/(?P<owner>[^/\s]+)/(?P<name>[^/\s]+)/pull/(?P<number>\d+)")

CheckBucket = Literal["pass", "skipping", "fail", "cancel", "pending"]
CiCheckResult = Literal["passing", "failing", "pending", "cancelled"]
CheckState = Literal[CiCheckResult, "none"]

# The fields `counted_checks` and `rollup_check_state` read from each check run of a GraphQL rollup.
CHECK_RUN_FRAGMENT = """
fragment CountedCheckRun on CheckRun {
  name status conclusion checkSuite { status workflowRun { databaseId event workflow { databaseId } } }
}
"""

# gh leaves startup failures and stale checks in its pending bucket. Both are final, so waiting on them never ends.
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
_BUCKET_STATES: dict[CheckBucket, CiCheckResult] = {
    "pass": "passing",
    "skipping": "passing",
    "fail": "failing",
    "cancel": "cancelled",
    "pending": "pending",
}


def conclusion_bucket(result: object) -> CheckBucket:
    """An unknown or missing conclusion counts as pending."""
    return _CONCLUSION_BUCKETS.get(result, "pending") if isinstance(result, str) else "pending"


def bucket_state(bucket: CheckBucket, *, cancelled_is_failure: bool = True) -> CiCheckResult:
    """Merge and author modes count cancellation as failure. Reviewer mode shows it separately."""
    state = _BUCKET_STATES[bucket]
    return "failing" if state == "cancelled" and cancelled_is_failure else state


def conclusion_state(result: object, *, cancelled_is_failure: bool = True) -> CiCheckResult:
    return bucket_state(conclusion_bucket(result), cancelled_is_failure=cancelled_is_failure)


def rollup_check_state(row: Mapping[str, object], *, cancelled_is_failure: bool = True) -> CiCheckResult:
    """A check run that has not completed is pending, whatever its conclusion says."""
    if row.get("status") not in (None, "COMPLETED"):
        return "pending"
    return conclusion_state(row.get("conclusion") or row.get("state"), cancelled_is_failure=cancelled_is_failure)


class Run(NamedTuple):
    """One run of a workflow, or of one check in it. Only a run of the same group can replace it."""

    id: int
    group: tuple[object, ...]
    skipped: bool


def replaced_runs(runs: Iterable[Run]) -> set[Run]:
    """The runs that no longer count: the newest run of a group replaces the older ones, unless it was skipped."""
    every = list(runs)
    newest: dict[tuple[object, ...], int] = {}
    for run in every:
        if not run.skipped:
            newest[run.group] = max(run.id, newest.get(run.group, run.id))
    return {run for run in every if run.id < newest.get(run.group, run.id)}


def counted_checks(rows: Iterable[JsonObject]) -> list[JsonObject]:
    """The rows of a GraphQL rollup that count, applying `replaced_runs` to each check of a workflow and event.

    A newer run replaces an older check only by reporting that check itself. Otherwise a run that skipped or lacks
    the job would hide its failure. Until the newer run finishes, a check it has not reported reads as pending.
    Checks and statuses from outside GitHub Actions always count.
    """
    checks: list[tuple[JsonObject, Run | None]] = []
    unfinished: dict[tuple[object, ...], int] = {}
    for row in rows:
        suite = as_object(row.get("checkSuite"))
        workflow_run = as_object(suite.get("workflowRun"))
        run_id = workflow_run.get("databaseId")
        if not isinstance(run_id, int):
            checks.append((row, None))
            continue
        source = (as_object(workflow_run.get("workflow")).get("databaseId"), workflow_run.get("event"))
        checks.append((row, Run(run_id, (*source, row.get("name")), row.get("conclusion") == "SKIPPED")))
        if suite.get("status") != "COMPLETED":
            unfinished[source] = max(run_id, unfinished.get(source, run_id))
    replaced = replaced_runs(run for _, run in checks if run is not None)
    counted: list[JsonObject] = []
    for row, run in checks:
        if run in replaced:
            continue
        if run is not None and run.id < unfinished.get(run.group[:2], run.id):
            row = {**row, "status": "PENDING", "conclusion": None}
        counted.append(row)
    return counted


def pr_rollup(pr: JsonObject) -> JsonObject:
    """Return the check rollup of the first commit in a GraphQL Pull Request, empty when it has none."""
    commits = object_value(pr.get("commits") or {}, "commits")
    nodes = list_value(commits.get("nodes") or [], "commits.nodes")
    if not nodes:
        return {}
    first = object_value(nodes[0] or {}, "commits.nodes[0]")
    commit = object_value(first.get("commit") or {}, "commit")
    rollup = commit.get("statusCheckRollup")
    return {} if rollup is None else object_value(rollup, "statusCheckRollup")


def summarize_states(states: Iterable[CiCheckResult]) -> CheckState:
    """Return the state that decides the whole set: failing, then pending, cancelled, and passing."""
    seen = set(states)
    precedence: tuple[CiCheckResult, ...] = ("failing", "pending", "cancelled", "passing")
    return next((state for state in precedence if state in seen), "none")


def read_checks(
    *,
    timeout: int,
    error: type[Exception],
    number: int | None = None,
    repo: str | None = None,
    required: bool = False,
) -> list[JsonObject]:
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
        rows: object = json.loads(result.stdout)
    except ValueError as parse_error:
        message = review_process.tail(result.stderr)
        raise error(f"could not read {label}: {message or f'gh exited {result.returncode}'}") from parse_error
    if not isinstance(rows, list):
        raise error(f"could not read {label}: expected a JSON list")
    if any(not isinstance(row, dict) for row in rows):
        raise error(f"could not parse {label}")
    return rows
