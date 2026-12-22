"""Every reader of GitHub's check rollup must agree on which run of a check counts."""

from __future__ import annotations

import sys
import unittest
from importlib import import_module
from pathlib import Path
from typing import Any
from unittest import mock

if __package__:
    from .script_loader import load_script
else:
    from script_loader import load_script

PLUGIN = Path(__file__).resolve().parents[2]
QUEUE_SCRIPTS = PLUGIN / "skills" / "pr:review-queue" / "scripts"
pr_watch = load_script("pr_watch", PLUGIN / "scripts" / "pr-watch.py")
stack_overview = load_script("stack_overview", PLUGIN / "skills" / "pr:github-review" / "scripts" / "stack-overview.py")
with mock.patch.object(sys, "path", [str(QUEUE_SCRIPTS), *sys.path]):
    queue_common = import_module("queue_common")
pr_checks = sys.modules["pr_checks"]

GRACE_OVER = 200
WATCHER_STATES = {"red test": "failing", "": "pending", "ready": "passing"}


def job(run: int, conclusion: str | None, workflow: int = 1, event: str = "pull_request") -> dict[str, Any]:
    """The only job of a workflow run, as a GraphQL check run. No conclusion means it is still running."""
    status = "COMPLETED" if conclusion else "IN_PROGRESS"
    workflow_run = {"databaseId": run, "event": event, "workflow": {"databaseId": workflow}}
    suite = {"status": status, "workflowRun": workflow_run}
    return {
        "__typename": "CheckRun", "name": "test", "status": status, "conclusion": conclusion, "checkSuite": suite,
    }  # fmt: skip


def rest_run(check: dict[str, Any]) -> dict[str, Any]:
    """The same workflow run as the REST list the review queue reads."""
    run = check["checkSuite"]["workflowRun"]
    conclusion = check["conclusion"].lower() if check["conclusion"] else None
    return {
        "id": run["databaseId"],
        "workflow_id": run["workflow"]["databaseId"],
        "event": run["event"],
        "conclusion": conclusion,
    }


def pull_request(checks: list[dict[str, Any]]) -> dict[str, Any]:
    rollup = {"state": "FAILURE", "contexts": {"totalCount": len(checks), "nodes": checks}}
    return {
        "number": 1,
        "state": "OPEN",
        "headRefOid": "1" * 40,
        "commits": {"nodes": [{"commit": {"statusCheckRollup": rollup}}]},
    }


def watcher_state(checks: list[dict[str, Any]]) -> str:
    event, _ = pr_watch.decide(pull_request(checks), GRACE_OVER, checks_only=True, reviewers=set(), ignored=set())
    return WATCHER_STATES[event]


def queue_state(checks: list[dict[str, Any]]) -> str:
    pr = pull_request(checks)
    warnings: list[str] = []
    with mock.patch.object(queue_common, "gh_json", return_value={"workflow_runs": [rest_run(c) for c in checks]}):
        replaced = queue_common.superseded_runs(pr, "acme/widgets")
    state: str = queue_common.read_ci(pr, "acme/widgets", replaced, warnings, cancelled_is_failure=True).state
    assert not warnings, warnings
    return state


class RunsThatCount(unittest.TestCase):
    def test_every_reader_agrees_on_each_pair_of_runs(self) -> None:
        other_workflow, other_event = {"workflow": 2}, {"event": "push"}
        cases: list[tuple[str | None, str | None, dict[str, Any], str]] = [
            ("CANCELLED", "SUCCESS", {}, "passing"),
            ("FAILURE", "SUCCESS", {}, "passing"),
            ("FAILURE", None, {}, "pending"),
            (None, "SUCCESS", {}, "passing"),
            ("FAILURE", "SKIPPED", {}, "failing"),
            ("SKIPPED", "SUCCESS", {}, "passing"),
            ("SUCCESS", "FAILURE", {}, "failing"),
            ("SUCCESS", "CANCELLED", {}, "failing"),
            ("SUCCESS", "STARTUP_FAILURE", {}, "failing"),
            ("SUCCESS", "STALE", {}, "failing"),
            ("FAILURE", "SUCCESS", other_workflow, "failing"),
            ("FAILURE", "SUCCESS", other_event, "failing"),
        ]
        for older, newer, source, expected in cases:
            checks = [job(7001, older), job(7005, newer, **source)]
            for order in (checks, checks[::-1]):
                with self.subTest(older=older, newer=newer, source=source, first=order[0]["conclusion"]):
                    self.assertEqual(watcher_state(order), expected, "watcher")
                    self.assertEqual(stack_overview.checks(order), expected, "stack overview")
                    self.assertEqual(queue_state(order), expected, "review queue")

    def test_checks_without_a_workflow_run_always_count(self) -> None:
        external = {**job(7001, "FAILURE"), "checkSuite": {"status": "COMPLETED", "workflowRun": None}}
        rows = [external, {"context": "test", "state": "ERROR"}, job(7005, "SUCCESS")]
        self.assertEqual(pr_checks.counted_checks(rows), rows)


if __name__ == "__main__":
    unittest.main()
