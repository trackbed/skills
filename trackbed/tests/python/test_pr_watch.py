"""Behavioral tests for the Pull Request watcher.

Every `gh` call the watcher makes is answered by an in-memory host, and its clock is a fake one that sleep moves
forward, so no test needs a network, a GitHub account, or real time. The host refuses any command it does not
know and any GraphQL mutation, which keeps the watcher's read-only promise under test.
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
import unittest
from collections.abc import Sequence
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest import mock

if __package__:
    from .script_loader import load_script
else:
    from script_loader import load_script

SCRIPT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "pr-watch.py"
pr_watch = load_script("pr_watch", SCRIPT_PATH)
# The watcher reads GraphQL through the shared runner, so the host answers there too.
review_process = sys.modules["review_process"]

HEAD = "a" * 40
OLD = "b" * 40
AUTHOR = "octocat"
RABBIT = {"__typename": "Bot", "login": "coderabbitai"}
COPILOT = {"__typename": "Bot", "login": "copilot-pull-request-reviewer"}
PERSON = {"__typename": "User", "login": "a-developer"}
OWNER = {"__typename": "User", "login": AUTHOR}


def run_check(name: str, status: str = "COMPLETED", conclusion: str | None = "SUCCESS", app: str = "github-actions"):
    return {"__typename": "CheckRun", "name": name, "status": status, "conclusion": conclusion,
            "checkSuite": {"app": {"slug": app}}}  # fmt: skip


def job(
    name: str, run: int, conclusion: str | None = "SUCCESS", *, finished: bool = True, workflow: int = 1,
    event: str = "pull_request",
) -> dict[str, Any]:  # fmt: skip
    """A GitHub Actions job of the given workflow run; the run itself has finished unless told otherwise."""
    check = run_check(name, "COMPLETED" if conclusion else "IN_PROGRESS", conclusion)
    check["checkSuite"].update(
        status="COMPLETED" if finished else "IN_PROGRESS",
        workflowRun={"databaseId": run, "event": event, "workflow": {"databaseId": workflow}},
    )
    return check


def status(context: str, state: str, creator: str = "vercel[bot]") -> dict[str, Any]:
    return {"__typename": "StatusContext", "context": context, "state": state, "creator": {"login": creator}}


def rabbit_check(conclusion: str | None = "SUCCESS", status: str = "COMPLETED") -> dict[str, Any]:
    return run_check("CodeRabbit", status, conclusion, app="coderabbitai")


GREEN = run_check("test")
RUNNING = run_check("test", "IN_PROGRESS", None)
FAILING = run_check("test", conclusion="FAILURE")
CANCELLED = run_check("test", conclusion="CANCELLED")


def thread(first: dict[str, Any] | None, last: dict[str, Any] | None, *, resolved: bool = False, id: str = "T_1"):
    return {"id": id, "isResolved": resolved,
            "first": {"nodes": [{"author": first}]}, "last": {"nodes": [{"author": last}]}}  # fmt: skip


def review(author: dict[str, Any], commit: str = HEAD) -> dict[str, Any]:
    return {"author": author, "commit": {"oid": commit}}


def pull_request(
    *,
    state: str = "OPEN",
    mergeable: str = "MERGEABLE",
    checks: Sequence[dict[str, Any]] = (GREEN,),
    reviews: Sequence[dict[str, Any]] = (),
    requested: Sequence[dict[str, Any]] = (),
    threads: Sequence[dict[str, Any]] = (),
    behind: int = 0,
) -> dict[str, Any]:
    return {
        "state": state,
        "mergeable": mergeable,
        "headRefOid": HEAD,
        "author": {"login": AUTHOR},
        "headRef": {"compare": {"aheadBy": behind}},
        "commits": {"nodes": [{"commit": {"statusCheckRollup": {"contexts": {"nodes": list(checks)}}}}]},
        "reviewRequests": {"nodes": [{"requestedReviewer": who} for who in requested]},
        "reviews": {"nodes": list(reviews)},
        "reviewThreads": {"nodes": list(threads)},
    }


def decide(
    pr: dict[str, Any], waited: int = 30, *, checks_only: bool = False, reviewers=(), ignored=(), until_finished=False
) -> str:
    event, _ = pr_watch.decide(
        pr,
        waited,
        checks_only=checks_only,
        reviewers=set(reviewers),
        ignored=set(ignored),
        until_finished=until_finished,
    )
    return event


class DecideCase(unittest.TestCase):
    """Which event one read of the Pull Request produces; an empty event means keep waiting."""

    def test_green_and_reviewed_is_ready(self) -> None:
        pr = pull_request(checks=[GREEN, status("deploy", "SUCCESS"), rabbit_check()])
        self.assertEqual(decide(pr, reviewers={"coderabbitai"}), "ready")
        self.assertEqual(decide(pull_request(), reviewers=()), "ready")

    def test_closed_merged_and_conflict_come_first(self) -> None:
        self.assertEqual(decide(pull_request(state="MERGED", checks=[FAILING])), "merged")
        self.assertEqual(decide(pull_request(state="CLOSED")), "closed")
        self.assertEqual(decide(pull_request(mergeable="CONFLICTING", checks=[FAILING])), "conflict")
        self.assertEqual(decide(pull_request(mergeable="CONFLICTING"), checks_only=True), "conflict")

    def test_failed_checks_are_red_and_skipped_ones_pass(self) -> None:
        checks = [FAILING, run_check("lint", conclusion="TIMED_OUT"), status("ci/legacy", "ERROR"), GREEN]
        self.assertEqual(decide(pull_request(checks=checks)), "red test, lint, ci/legacy")
        checks = [run_check("docs", conclusion="SKIPPED"), run_check("size", conclusion="NEUTRAL")]
        self.assertEqual(decide(pull_request(checks=checks)), "ready")

    def test_running_checks_are_waited_on(self) -> None:
        self.assertEqual(decide(pull_request(checks=[GREEN, RUNNING])), "")
        self.assertEqual(decide(pull_request(checks=[status("ci", "PENDING")])), "")
        self.assertEqual(decide(pull_request(checks=[status("ci", "EXPECTED")])), "")

    def test_a_cancelled_check_is_waited_on_during_the_grace_period_only(self) -> None:
        pr = pull_request(checks=[CANCELLED])
        self.assertEqual(decide(pr, 30), "")
        self.assertEqual(decide(pr, 200), "red test")

    def test_a_check_that_passed_in_a_newer_run_is_not_red(self) -> None:
        for older in ("CANCELLED", "FAILURE"):
            with self.subTest(older=older):
                pr = pull_request(checks=[job("test", 7001, older), job("test", 7005)])
                self.assertEqual(decide(pr, 200), "ready")
                self.assertEqual(decide(pr, 200, checks_only=True), "ready")

    def test_a_newer_run_of_another_workflow_or_event_replaces_nothing(self) -> None:
        for other in ({"workflow": 2}, {"event": "push"}):
            with self.subTest(other=other):
                pr = pull_request(checks=[job("test", 7001, "FAILURE"), job("test", 7005, **other)])
                self.assertEqual(decide(pr, 200), "red test")

    def test_a_newer_run_hides_a_failure_only_by_reporting_that_check(self) -> None:
        failed = job("test", 7001, "FAILURE")
        skipped_run = [failed, job("test", 7005, "SKIPPED")]
        skipped_job = [failed, job("test", 7005, "SKIPPED"), job("label", 7005)]
        missing_job = [failed, job("label", 7005)]
        for checks in (skipped_run, skipped_job, missing_job):
            with self.subTest(checks=checks):
                self.assertEqual(decide(pull_request(checks=checks), 200), "red test")
        passed_between = [failed, job("test", 7005), job("test", 7009, "SKIPPED"), job("label", 7009)]
        self.assertEqual(decide(pull_request(checks=passed_between), 200), "ready")
        failed_again = [job("test", 7001), job("test", 7005, "FAILURE")]
        self.assertEqual(decide(pull_request(checks=failed_again), 200), "red test")

    def test_a_replaced_run_is_waited_on_until_the_newer_run_finishes(self) -> None:
        # GitHub adds a job's check only once the jobs it needs are done, so `test` is still missing here.
        for older in ("CANCELLED", "FAILURE", "SUCCESS"):
            with self.subTest(older=older):
                pr = pull_request(checks=[job("test", 7001, older), job("build", 7005, finished=False)])
                self.assertEqual(decide(pr, 200), "")
                self.assertEqual(decide(pr, 200, checks_only=True, until_finished=True), "")

    def test_no_checks_mean_a_repository_without_ci_after_the_grace_period(self) -> None:
        self.assertEqual(decide(pull_request(checks=[]), 5), "")
        self.assertEqual(decide(pull_request(checks=[]), 200), "ready")

    def test_threads_waiting_on_the_author(self) -> None:
        threads = [
            thread(RABBIT, RABBIT, id="T_wait"),
            thread(RABBIT, OWNER, id="T_answered"),
            thread(RABBIT, RABBIT, resolved=True, id="T_resolved"),
            thread(PERSON, PERSON, id="T_person"),
            thread(None, None, id="T_ghost"),
        ]
        pr = pull_request(checks=[GREEN, rabbit_check()], threads=threads)
        self.assertEqual(decide(pr, reviewers={"coderabbitai"}), "threads 1")
        self.assertEqual(decide(pr, reviewers={"coderabbitai"}, ignored={"T_wait"}), "ready")

    def test_threads_are_sent_while_ci_runs_but_not_while_a_reviewer_reviews(self) -> None:
        threads = [thread(RABBIT, RABBIT)]
        pr = pull_request(checks=[RUNNING, rabbit_check()], threads=threads)
        self.assertEqual(decide(pr, reviewers={"coderabbitai"}), "threads 1")
        pr = pull_request(checks=[GREEN, rabbit_check(None, "IN_PROGRESS")], threads=threads)
        self.assertEqual(decide(pr, reviewers={"coderabbitai"}), "")

    def test_pending_reviewer_check_overrides_completed_evidence(self) -> None:
        pending = rabbit_check(None, "IN_PROGRESS")
        for threads in ([], [thread(RABBIT, RABBIT)]):
            reviewed = pull_request(checks=[GREEN, pending], reviews=[review(RABBIT)], threads=threads)
            succeeded = pull_request(checks=[GREEN, rabbit_check(), pending], threads=threads)
            self.assertEqual(decide(reviewed, 200), "")
            self.assertEqual(decide(succeeded, 200, reviewers={"coderabbitai"}), "")

    def test_threads_do_not_bypass_a_missing_reviewer(self) -> None:
        pr = pull_request(threads=[thread(COPILOT, COPILOT)], reviews=[review(COPILOT)])
        self.assertEqual(decide(pr, 179, reviewers={"coderabbitai"}), "")
        self.assertEqual(decide(pr, 180, reviewers={"coderabbitai"}), "unreviewed coderabbitai")

    def test_a_reviewer_check_is_review_progress_not_ci(self) -> None:
        pr = pull_request(checks=[GREEN, rabbit_check("FAILURE")])
        self.assertEqual(decide(pr, 30, reviewers={"coderabbitai"}), "")
        self.assertEqual(decide(pr, 200, reviewers={"coderabbitai"}), "unreviewed coderabbitai")
        skipped = pull_request(checks=[GREEN, rabbit_check("SKIPPED")])
        self.assertEqual(decide(skipped, 200, reviewers={"coderabbitai"}), "unreviewed coderabbitai")
        self.assertEqual(
            decide(pull_request(checks=[GREEN, rabbit_check("NEUTRAL")]), reviewers={"coderabbitai"}), "ready"
        )

    def test_a_reviewer_status_counts_by_its_creator(self) -> None:
        checks = [GREEN, status("CodeRabbit", "PENDING", creator="coderabbitai[bot]")]
        self.assertEqual(decide(pull_request(checks=checks), 200, reviewers={"coderabbitai"}), "")
        checks = [GREEN, status("CodeRabbit", "SUCCESS", creator="coderabbitai[bot]")]
        self.assertEqual(decide(pull_request(checks=checks), 200, reviewers={"coderabbitai"}), "ready")

    def test_a_review_on_the_head_commit_counts_and_an_older_one_does_not(self) -> None:
        self.assertEqual(decide(pull_request(reviews=[review(COPILOT)])), "ready")
        old = pull_request(reviews=[review(COPILOT, OLD)])
        self.assertEqual(decide(old, 30), "")
        self.assertEqual(decide(old, 200), "unreviewed copilot-pull-request-reviewer")

    def test_a_requested_reviewer_is_still_reviewing(self) -> None:
        pr = pull_request(requested=[COPILOT])
        self.assertEqual(decide(pr, 200), "")
        self.assertEqual(decide(pull_request(requested=[PERSON]), 200), "ready")

    def test_reviewers_from_recent_pull_requests_are_expected_but_never_the_author(self) -> None:
        self.assertEqual(decide(pull_request(), 200, reviewers={"coderabbitai"}), "unreviewed coderabbitai")
        self.assertEqual(decide(pull_request(), 200, reviewers={AUTHOR}), "ready")

    def test_behind_comes_once_checks_and_reviews_are_done_and_after_threads(self) -> None:
        self.assertEqual(decide(pull_request(behind=2)), "behind 2")
        self.assertEqual(decide(pull_request(checks=[RUNNING], behind=2)), "")
        self.assertEqual(decide(pull_request(threads=[thread(RABBIT, RABBIT)], behind=2)), "threads 1")
        self.assertEqual(decide(pull_request(behind=2), 200, reviewers={"coderabbitai"}), "behind 2")

    def test_checks_only_counts_every_check_and_nothing_else(self) -> None:
        reviewing = pull_request(checks=[GREEN, rabbit_check(None, "IN_PROGRESS")])
        self.assertEqual(decide(reviewing, 200, checks_only=True, reviewers={"coderabbitai"}), "")
        failed = pull_request(checks=[GREEN, rabbit_check("FAILURE")])
        self.assertEqual(decide(failed, 200, checks_only=True, reviewers={"coderabbitai"}), "red CodeRabbit")
        other = pull_request(threads=[thread(RABBIT, RABBIT)], behind=3, requested=[COPILOT])
        self.assertEqual(decide(other, 200, checks_only=True, reviewers={"coderabbitai"}), "ready")

    def test_github_actions_reviews_never_turn_its_ci_checks_into_review_progress(self) -> None:
        actions = {"__typename": "Bot", "login": "github-actions"}
        checks = [GREEN, run_check("lint", conclusion="FAILURE"), run_check("build", "IN_PROGRESS", None)]
        self.assertEqual(decide(pull_request(checks=checks), 200, reviewers={"github-actions"}), "red lint")
        pr = pull_request(checks=[GREEN, run_check("build", "IN_PROGRESS", None)], reviews=[review(actions, OLD)])
        self.assertEqual(decide(pr, 200), "")

    def test_until_finished_holds_red_until_no_check_runs(self) -> None:
        running = pull_request(checks=[FAILING, rabbit_check(None, "IN_PROGRESS")])
        self.assertEqual(decide(running, 200, checks_only=True, until_finished=True), "")
        self.assertEqual(decide(running, 200, checks_only=True), "red test")
        done = pull_request(checks=[FAILING, rabbit_check()])
        self.assertEqual(decide(done, 200, checks_only=True, until_finished=True), "red test")
        self.assertEqual(
            decide(pull_request(checks=[CANCELLED]), 200, checks_only=True, until_finished=True), "red test"
        )

    def test_check_names_stay_on_one_line(self) -> None:
        pr = pull_request(checks=[run_check("evil\nready (after 1s)", conclusion="FAILURE")])
        event, line = pr_watch.decide(pr, 30, checks_only=False, reviewers=set(), ignored=set())
        self.assertEqual(event, "red evil ready (after 1s)")
        self.assertEqual(line, "evil ready (after 1s)=FAILURE")


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class FakeHost:
    """Answers the watcher's `gh` calls from a queue of Pull Request reads and records each call."""

    def __init__(self) -> None:
        self.view: Any = {"url": "https://github.com/acme/demo/pull/7", "number": 7, "baseRefName": "main"}
        self.view_exit = 0
        self.recent: Any = {"data": {"repository": {"pullRequests": {"nodes": [
            {"reviews": {"nodes": [{"author": RABBIT}, {"author": PERSON}]}},
        ]}}}}  # fmt: skip
        self.polls: list[Any] = []
        self.calls: list[list[str]] = []

    def __call__(
        self, argv: Sequence[str], timeout: float, input: bytes | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        command = list(argv)
        self.calls.append(command)
        code, out, err = self.answer(command)
        return subprocess.CompletedProcess(command, code, out.encode(), err.encode())

    def answer(self, argv: list[str]) -> tuple[int, str, str]:
        match argv:
            case ["gh", "pr", "view", "--json", "url,number,baseRefName"]:
                return self.view_exit, json.dumps(self.view), "no pull requests found for branch"
            case ["gh", "api", "graphql", "--hostname", "github.com", "-f", query, *fields]:
                assert "mutation" not in query
                assert "owner=acme" in fields and "name=demo" in fields
                if "pullRequests(first: 10" in query:
                    return 0, json.dumps(self.recent), ""
                assert fields[-4:] == ["-F", "number=7", "-f", "base=main"], fields
                answer = self.polls.pop(0) if len(self.polls) > 1 else self.polls[0]
                if isinstance(answer, tuple):
                    return answer
                return 0, json.dumps({"data": {"repository": {"pullRequest": answer}}}), ""
        return 97, "", "unexpected command: " + " ".join(argv)


class WatchCase(unittest.TestCase):
    def setUp(self) -> None:
        self.host = FakeHost()
        self.clock = Clock()
        for target, value in ((pr_watch, self.host), (review_process, self.host)):
            patcher = mock.patch.object(target, "run", value)
            patcher.start()
            self.addCleanup(patcher.stop)
        for name in ("monotonic", "sleep"):
            patcher = mock.patch.object(pr_watch.time, name, getattr(self.clock, name))
            patcher.start()
            self.addCleanup(patcher.stop)

    def watch(self, *argv: str) -> tuple[int, list[str]]:
        out = io.StringIO()
        with redirect_stdout(out):
            code = pr_watch.main(list(argv))
        return code, out.getvalue().splitlines()

    def test_polls_every_twenty_seconds_until_an_event(self) -> None:
        self.host.polls = [
            pull_request(checks=[RUNNING]),
            pull_request(checks=[RUNNING]),
            pull_request(checks=[FAILING, GREEN]),
        ]
        code, lines = self.watch()
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["red test (after 40s)", "test=FAILURE; test=SUCCESS"])

    def test_the_check_line_lists_the_run_that_counts(self) -> None:
        self.host.polls = [pull_request(checks=[job("test", 7001, "FAILURE"), job("test", 7005)])]
        self.assertEqual(self.watch("--checks-only"), (0, ["ready (after 0s)", "test=SUCCESS"]))
        query = " ".join(self.host.calls[-1])
        for field in ("workflowRun { databaseId event workflow { databaseId } }", "checkSuite { status "):
            self.assertIn(field, query)

    def test_waits_for_a_reviewer_from_recent_pull_requests(self) -> None:
        self.host.polls = [
            pull_request(checks=[GREEN, rabbit_check(None, "QUEUED")]),
            pull_request(checks=[GREEN, rabbit_check()]),
        ]
        self.assertEqual(self.watch(), (0, ["ready (after 20s)", "test=SUCCESS; CodeRabbit=SUCCESS"]))

    def test_a_reviewer_that_never_comes_is_unreviewed_after_the_grace_period(self) -> None:
        self.host.polls = [pull_request()]
        self.assertEqual(self.watch(), (0, ["unreviewed coderabbitai (after 180s)", "test=SUCCESS"]))

    def test_checks_only_skips_reviewer_discovery(self) -> None:
        self.host.polls = [pull_request()]
        self.assertEqual(self.watch("--checks-only"), (0, ["ready (after 0s)", "test=SUCCESS"]))
        self.assertFalse(any("pullRequests(first: 10" in " ".join(call) for call in self.host.calls))

    def test_until_finished_waits_out_running_checks_before_red(self) -> None:
        self.host.polls = [
            pull_request(checks=[FAILING, rabbit_check(None, "IN_PROGRESS")]),
            pull_request(checks=[FAILING, rabbit_check()]),
        ]
        self.assertEqual(
            self.watch("--checks-only", "--until-finished"),
            (0, ["red test (after 20s)", "test=FAILURE; CodeRabbit=SUCCESS"]),
        )

    def test_ignored_threads_are_passed_through(self) -> None:
        self.host.polls = [pull_request(checks=[GREEN, rabbit_check()], threads=[thread(RABBIT, RABBIT, id="PRRT_x1")])]
        self.assertEqual(self.watch("--ignore-thread", "PRRT_x1")[1][0], "ready (after 0s)")

    def test_times_out_with_the_last_check_line(self) -> None:
        self.host.polls = [pull_request(checks=[RUNNING])]
        code, lines = self.watch("--timeout", "120")
        self.assertEqual((code, lines), (0, ["timeout (after 120s)", "test=PENDING"]))

    def test_partial_check_list_cannot_finish_a_wait(self) -> None:
        pr = pull_request(checks=[GREEN] * 100, reviews=[review(RABBIT)])
        contexts = pr["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]
        contexts["pageInfo"] = {"hasNextPage": True}
        self.host.polls = [pr]
        for flags in ((), ("--checks-only", "--until-finished")):
            code, lines = self.watch(*flags)
            self.assertEqual(code, 1)
            self.assertIn("more than 100 check contexts", lines[0])
            self.assertIn("hasNextPage", " ".join(self.host.calls[-1]))
        contexts["pageInfo"]["hasNextPage"] = False
        self.assertEqual(self.watch()[1][0], "ready (after 0s)")

    def test_each_request_uses_only_the_remaining_time(self) -> None:
        self.host.polls = [pull_request(checks=[GREEN, rabbit_check()])]
        budgets = []

        def slow(argv: Sequence[str], timeout: float) -> subprocess.CompletedProcess[bytes]:
            budgets.append(timeout)
            self.clock.sleep(min(50, timeout))
            return self.host(argv, timeout)

        with mock.patch.object(pr_watch, "run", slow), mock.patch.object(review_process, "run", slow):
            self.assertEqual(self.watch("--timeout", "120")[1][0], "timeout (after 120s)")
            self.assertEqual(budgets, [60, 60, 20])
            budgets.clear()
            self.assertEqual(self.watch("--timeout", "15")[1][0], "timeout (after 15s)")
            self.assertEqual(budgets, [15])

    def test_foreground_restarts_preserve_grace_but_reset_the_deadline(self) -> None:
        self.host.polls = [pull_request()]
        self.assertEqual(self.watch("--timeout", "120")[1][0], "timeout (after 120s)")
        resume = ("--timeout", "120", "--elapsed", "120")
        self.assertEqual(self.watch(*resume)[1][0], "unreviewed coderabbitai (after 60s)")
        self.host.polls = [pull_request(checks=[])]
        self.assertEqual(self.watch("--checks-only", *resume)[1][0], "ready (after 60s)")

    def test_the_last_read_ends_within_the_timeout(self) -> None:
        self.host.polls = [pull_request(checks=[RUNNING])]
        self.assertEqual(self.watch()[1][0], "timeout (after 1800s)")
        self.assertEqual(self.watch("--timeout", "60")[1][0], "timeout (after 60s)")

    def test_a_read_failure_is_retried_and_three_in_a_row_are_an_error(self) -> None:
        failure = (1, "", "HTTP 502: Bad Gateway")
        self.host.polls = [failure, failure, pull_request(), failure]
        self.assertEqual(self.watch("--checks-only")[1][0], "ready (after 40s)")
        self.host.polls = [pull_request(checks=[RUNNING]), failure, failure, failure]
        code, lines = self.watch("--checks-only")
        self.assertEqual(code, 1)
        self.assertEqual(
            lines, ["error could not read the Pull Request: HTTP 502: Bad Gateway (after 60s)", "test=PENDING"]
        )

    def test_graphql_errors_count_as_read_failures(self) -> None:
        self.host.polls = [(0, json.dumps({"errors": [{"message": "Something\nwent wrong"}]}), "")]
        code, lines = self.watch()
        self.assertEqual(
            (code, lines[0]), (1, "error could not read the Pull Request: Something went wrong (after 40s)")
        )

    def test_no_pull_request_is_an_error_after_three_reads(self) -> None:
        self.host.view_exit = 1
        code, lines = self.watch()
        self.assertEqual(code, 1)
        reason = "could not read a Pull Request for the current branch: no pull requests found for branch"
        self.assertEqual(lines, [f"error {reason} (after 40s)", ""])
        self.assertEqual(len(self.host.calls), 3)

    def test_failed_setup_reads_are_retried(self) -> None:
        self.host.polls = [pull_request(checks=[GREEN, rabbit_check()])]
        original = self.host.answer
        failures = {"view": 1, "recent": 1}

        def recover(argv: list[str]) -> tuple[int, str, str]:
            kind = "view" if argv[:3] == ["gh", "pr", "view"] else "recent"
            if (kind == "view" or "pullRequests(first: 10" in " ".join(argv)) and failures[kind]:
                failures[kind] -= 1
                return 1, "", "HTTP 502: Bad Gateway"
            return original(argv)

        with mock.patch.object(self.host, "answer", recover):
            self.assertEqual(self.watch(), (0, ["ready (after 40s)", "test=SUCCESS; CodeRabbit=SUCCESS"]))

    def test_rejects_invalid_arguments(self) -> None:
        for argv in (
            ["--timeout", "0"],
            ["--timeout", "soon"],
            ["--elapsed", "-1"],
            ["--ignore-thread", "a b"],
            ["7"],
            ["--until-finished"],
        ):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
                pr_watch.main(argv)
            self.assertEqual(raised.exception.code, 2, argv)


if __name__ == "__main__":
    unittest.main()
