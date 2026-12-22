"""Behavioral tests for the script that posts a GitHub review without a confirmation.

Every GitHub call runs against a fake `gh` placed first on PATH that replays configured responses and logs
each call with its stdin, so a test can prove what was posted and that nothing else was.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest import mock

if __package__:
    from .script_loader import load_script
else:
    from script_loader import load_script

SCRIPT_PATH = Path(__file__).resolve().parents[2] / "skills" / "pr:github-review" / "scripts" / "post-auto-review.py"
post_auto_review = load_script("post_auto_review", SCRIPT_PATH)

HEAD = "a" * 40
OTHER = "b" * 40
VIEW_CALL = "pr view 12 --repo acme/demo --json author,state,headRefOid,baseRefName"
REVIEWS_CALL = "api --paginate --slurp repos/acme/demo/pulls/12/reviews"
POST_CALL = "api -X POST repos/acme/demo/pulls/12/reviews --input -"
REVIEW_URL = "https://github.com/acme/demo/pull/12#pullrequestreview-91"
COMMENT = {"path": "src/a.ts", "line": 3, "side": "RIGHT", "body": "What happens when `items` is empty?"}
FAKE_GH = """#!{python}
import json, os, sys
key = " ".join(sys.argv[1:])
data = sys.stdin.read() if key.endswith("--input -") else ""
with open(os.environ["FAKE_GH_LOG"], "a", encoding="utf-8") as handle:
    handle.write(json.dumps([key, data]) + "\\n")
with open(os.environ["FAKE_GH_RESPONSES"], encoding="utf-8") as handle:
    responses = json.load(handle)
response = responses.get(key, {{"stderr": "unexpected gh call: " + key, "exit": 97}})
# `then` replaces later responses, for a Pull Request that changes while the script runs.
with open(os.environ["FAKE_GH_RESPONSES"], "w", encoding="utf-8") as handle:
    json.dump({{**responses, **response.get("then", {{}})}}, handle)
sys.stdout.write(response.get("stdout", ""))
sys.stderr.write(response.get("stderr", ""))
sys.exit(response.get("exit", 0))
"""


def review(state: str, commit: str = HEAD, login: str = "octocat", body: str = "") -> dict[str, Any]:
    return {"id": 5, "state": state, "commit_id": commit, "user": {"login": login}, "body": body}


class PostAutoReviewCase(unittest.TestCase):
    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        tmp = Path(workspace.name)
        fake_gh = tmp / "gh"
        fake_gh.write_text(FAKE_GH.format(python=sys.executable), encoding="utf-8")
        fake_gh.chmod(0o755)
        self.log = tmp / "gh.log"
        self.responses_file = tmp / "responses.json"
        environment = {
            "PATH": f"{tmp}{os.pathsep}{os.environ.get('PATH', '')}",
            "FAKE_GH_LOG": str(self.log),
            "FAKE_GH_RESPONSES": str(self.responses_file),
        }
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.responses: dict[str, dict[str, Any]] = {}
        self.pull_request()
        self.reviews()
        self.answer("APPROVED")

    def pull_request(self, author: str = "hubot", state: str = "OPEN", head: str = HEAD, base: str = "main") -> None:
        value = {"author": {"login": author}, "state": state, "headRefOid": head, "baseRefName": base}
        self.responses[VIEW_CALL] = {"stdout": json.dumps(value)}

    def reviews(self, *items: dict[str, Any]) -> None:
        self.responses[REVIEWS_CALL] = {"stdout": json.dumps([[], list(items)])}

    def answer(self, state: str) -> None:
        self.responses[POST_CALL] = {"stdout": json.dumps({"id": 91, "state": state, "html_url": REVIEW_URL})}

    def run_script(self, *args: str, stdin: str = "", login: str = "octocat") -> dict[str, Any]:
        self.log.write_text("", encoding="utf-8")
        self.responses_file.write_text(json.dumps(self.responses), encoding="utf-8")
        target = ["--repo", "acme/demo", "--pr", "12", "--self", login, "--head", HEAD, "--base", "main"]
        output = io.StringIO()
        stream = io.TextIOWrapper(io.BytesIO(stdin.encode("utf-8")), encoding="utf-8")
        with mock.patch.object(sys, "stdin", stream), redirect_stdout(output):
            self.assertEqual(post_auto_review.main([args[0], *target, *args[1:]]), 0)
        self.assertEqual(output.getvalue().count("\n"), 1)
        result: dict[str, Any] = json.loads(output.getvalue())
        return result

    def post(self, verdict: str = "approve", login: str = "octocat", **fields: Any) -> dict[str, Any]:
        document = {"body": "No problems found in the rest.", "comments": [COMMENT], **fields}
        return self.run_script("post", "--verdict", verdict, stdin=json.dumps(document), login=login)

    def calls(self) -> list[list[str]]:
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def posted(self) -> list[dict[str, Any]]:
        return [json.loads(data) for key, data in self.calls() if key == POST_CALL]

    def assert_blocked(self, result: dict[str, Any], reason: str) -> None:
        self.assertEqual(result, {"ready": False, "submit_status": f"not submitted — {reason}"})
        self.assertEqual(self.posted(), [])


class DisclosureTest(PostAutoReviewCase):
    def test_approval_and_every_comment_say_the_user_has_not_reviewed_them(self) -> None:
        second = {**COMMENT, "line": 9, "body": "Is the second fallback still needed?"}
        result = self.post(comments=[COMMENT, second])
        (payload,) = self.posted()
        self.assertEqual((payload["event"], payload["commit_id"]), ("APPROVE", HEAD))
        self.assertTrue(payload["body"].startswith("> 🤖 **Automated approval.** An AI agent reviewed"))
        self.assertIn("octocat has not personally reviewed the comments or this approval.", payload["body"])
        self.assertTrue(payload["body"].endswith("\n\nNo problems found in the rest."))
        self.assertEqual([item["line"] for item in payload["comments"]], [3, 9])
        for index, draft in enumerate((COMMENT, second)):
            item = payload["comments"][index]
            self.assertTrue(item["body"].startswith(f"{draft['body']}\n\n"))
            self.assertTrue(item["body"].endswith("octocat has not personally reviewed it.*"))
        self.assertEqual(result["submit_status"], "submitted — APPROVED (automatic)")
        self.assertEqual((result["url"], result["comments"]), (REVIEW_URL, 2))
        self.assertEqual(result["body"], payload["body"])
        self.assertTrue(payload["comments"][0]["body"].endswith(result["comment_notice"]))

    def test_approval_without_comments_still_carries_the_notice(self) -> None:
        self.post(comments=[])
        (payload,) = self.posted()
        self.assertEqual(payload["comments"], [])
        self.assertIn("has not personally reviewed", payload["body"])

    def test_only_an_approve_verdict_approves(self) -> None:
        self.answer("COMMENTED")
        recommendation = "The agent recommends changes before merging."
        for verdict, recommends in (("comment", False), ("request-changes", True)):
            with self.subTest(verdict=verdict):
                result = self.post(verdict)
                (payload,) = self.posted()
                self.assertEqual(payload["event"], "COMMENT")
                self.assertIn("octocat has not personally reviewed the comments.", payload["body"])
                self.assertEqual(recommendation in payload["body"], recommends)
                self.assertEqual(result["submit_status"], "submitted — COMMENTED (automatic)")

    def test_notices_never_mention_the_account_as_a_github_login(self) -> None:
        self.post(login="octo_corp")
        (payload,) = self.posted()
        self.assertIn("from octo_corp's account", payload["body"])
        self.assertNotIn("@", payload["body"] + payload["comments"][0]["body"])


class GuardTest(PostAutoReviewCase):
    def test_check_reads_only(self) -> None:
        self.assertIs(self.run_script("check")["ready"], True)
        self.assertEqual([key for key, _ in self.calls()], [REVIEWS_CALL, VIEW_CALL])

    def test_unsafe_pull_requests_are_refused_by_both_commands(self) -> None:
        cases: list[tuple[dict[str, str], str]] = [
            ({"author": "Octocat"}, "this is your own PR"),
            ({"state": "MERGED"}, "the PR is merged"),
            ({"state": "CLOSED"}, "the PR is closed"),
            ({"head": OTHER}, "PR head moved"),
            ({"base": "release"}, "PR base changed"),
        ]
        for fields, reason in cases:
            with self.subTest(reason=reason):
                self.pull_request(**fields)
                self.assert_blocked(self.run_script("check"), reason)
                self.assert_blocked(self.post(), reason)

    def test_a_pull_request_that_changes_while_reviews_are_read_blocks(self) -> None:
        cases: list[tuple[dict[str, str], str]] = [
            ({"head": OTHER}, "PR head moved"),
            ({"base": "release"}, "PR base changed"),
            ({"state": "MERGED"}, "the PR is merged"),
        ]
        for fields, reason in cases:
            with self.subTest(reason=reason):
                self.pull_request(**fields)
                changed = self.responses[VIEW_CALL]
                self.pull_request()
                self.responses[REVIEWS_CALL] = {"stdout": "[[]]", "then": {VIEW_CALL: changed}}
                self.assert_blocked(self.post(), reason)

    def test_an_existing_review_of_this_head_or_a_pending_review_blocks(self) -> None:
        reviewed, pending = "you already reviewed this head", "pending review already exists"
        for item, reason in (
            (review("PENDING", OTHER), pending),
            (review("APPROVED"), reviewed),
            (review("CHANGES_REQUESTED", login="OctoCat"), reviewed),
            (review("DISMISSED"), reviewed),
            (review("COMMENTED", body="Looks fine."), reviewed),
        ):
            with self.subTest(state=item["state"]):
                self.reviews(item)
                self.assert_blocked(self.run_script("check"), reason)
                self.assert_blocked(self.post(), reason)

    def test_reviews_that_do_not_cover_this_head_do_not_block(self) -> None:
        self.reviews(
            review("CHANGES_REQUESTED", OTHER),
            review("COMMENTED"),
            review("APPROVED", login="hubot"),
            review("PENDING", login="hubot"),
        )
        self.assertEqual(self.post()["submit_status"], "submitted — APPROVED (automatic)")

    def test_an_incomplete_review_is_marked_and_cannot_approve(self) -> None:
        self.answer("COMMENTED")
        result = self.run_script(
            "post", "--verdict", "comment", "--incomplete", stdin=json.dumps({"body": "The UI was not reviewed."})
        )
        (payload,) = self.posted()
        self.assertTrue(payload["body"].endswith(f"\n\n{post_auto_review.INCOMPLETE_MARKER}"))
        self.assertEqual(result["submit_status"], "submitted — COMMENTED (automatic)")
        result = self.run_script("post", "--verdict", "approve", "--incomplete", stdin=json.dumps({"body": "Fine."}))
        self.assert_blocked(result, "an incomplete review cannot approve")

    def test_the_newest_automated_review_decides_whether_the_next_one_is_full(self) -> None:
        marker = post_auto_review.INCOMPLETE_MARKER
        notice = post_auto_review.review_notice("octocat", "comment")

        def dated(day: int, body: str, login: str = "octocat") -> dict[str, Any]:
            item = review("COMMENTED", OTHER, login=login, body=body)
            return {**item, "submitted_at": f"2026-12-{day:02}T10:00:00Z"}

        incomplete = dated(2, f"{notice}\n\nText\n\n{marker}\n")
        cases: list[tuple[str, list[dict[str, Any]], bool]] = [
            ("no reviews", [], False),
            ("incomplete", [incomplete], True),
            ("older complete one listed last", [incomplete, dated(1, f"{notice}\n\nText")], True),
            ("newer complete one", [incomplete, dated(3, f"{notice}\n\nText")], False),
            ("newer personal one", [incomplete, dated(3, "Looks fine.")], True),
            ("quoted marker", [dated(2, f"{notice}\n\nQuoted {marker} text")], False),
            ("someone else's", [dated(2, f"{notice}\n\n{marker}", login="hubot")], False),
        ]
        for name, items, expected in cases:
            with self.subTest(name):
                self.reviews(*items)
                self.assertIs(self.run_script("check")["full_review"], expected)

    def test_unreadable_github_state_blocks(self) -> None:
        failure = {"stderr": "gh: Bad Gateway (HTTP 502)", "exit": 1}
        cases: list[tuple[str, dict[str, Any], str]] = [
            (VIEW_CALL, failure, "could not read the Pull Request:"),
            (VIEW_CALL, {"stdout": "{}"}, "could not read the Pull Request's author"),
            (REVIEWS_CALL, failure, "could not read existing reviews:"),
            (REVIEWS_CALL, {"stdout": '{"message": "x"}'}, "could not read existing reviews:"),
        ]
        for call, response, reason in cases:
            with self.subTest(call=call, response=response), mock.patch.dict(self.responses, {call: response}):
                result = self.post()
                self.assertTrue(result["submit_status"].startswith(f"not submitted — {reason}"), result)
                self.assertEqual(self.posted(), [])

    def test_invalid_reviews_never_reach_github(self) -> None:
        changes: list[dict[str, Any]] = [
            {"path": ""},
            {"line": 0},
            {"line": True},
            {"line": "3"},
            {"side": "LEFT"},
            {"body": " "},
        ]
        invalid: list[tuple[dict[str, Any], str]] = [
            ({"body": "  "}, "prepared review body is empty"),
            ({"body": None}, "payload validation failed"),
            ({"comments": {}}, "payload validation failed"),
            ({"comments": ["text"]}, "payload validation failed"),
            *(({"comments": [COMMENT, {**COMMENT, **change}]}, "payload validation failed") for change in changes),
        ]
        for fields, reason in invalid:
            with self.subTest(fields=fields):
                self.assert_blocked(self.post(**fields), reason)
                self.assertEqual(self.calls(), [])
        for text in ("", "not json", "[]"):
            with self.subTest(stdin=text):
                result = self.run_script("post", "--verdict", "approve", stdin=text)
                self.assert_blocked(result, "payload validation failed")


class OutcomeTest(PostAutoReviewCase):
    def test_the_last_check_runs_right_before_the_only_write(self) -> None:
        self.post()
        self.assertEqual([key for key, _ in self.calls()], [REVIEWS_CALL, VIEW_CALL, POST_CALL])

    def test_refusals_and_uncertain_outcomes_are_told_apart_and_never_retried(self) -> None:
        unknown = "write outcome unknown — GitHub API request failed; inspect GitHub"
        rejection = "gh: Unprocessable Entity (HTTP 422)"
        unexpected = "unexpected state — inspect GitHub"
        cases: list[tuple[dict[str, Any], str]] = [
            ({"stderr": rejection, "exit": 1}, f"not submitted — GitHub rejected the review: {rejection}"),
            (
                {
                    "stderr": rejection,
                    "stdout": json.dumps({"errors": ["Line could not be resolved", {"code": "invalid"}]}),
                    "exit": 1,
                },
                f"not submitted — GitHub rejected the review: {rejection} — "
                'Line could not be resolved; {"code": "invalid"}',
            ),
            (
                {"stderr": rejection, "stdout": "not json", "exit": 1},
                f"not submitted — GitHub rejected the review: {rejection}",
            ),
            ({"stderr": "gh: Request Timeout (HTTP 408)", "exit": 1}, unknown),
            ({"stderr": "gh: Bad Gateway (HTTP 502)", "exit": 1}, unknown),
            ({"stderr": "connection reset", "exit": 1}, unknown),
            ({"stdout": json.dumps({"state": "PENDING", "html_url": REVIEW_URL})}, unexpected),
            ({"stdout": "not json"}, unexpected),
        ]
        for response, expected in cases:
            with self.subTest(response=response):
                self.responses[POST_CALL] = response
                self.assertEqual(self.post()["submit_status"], expected)
                self.assertEqual(len(self.posted()), 1)

    def test_invalid_invocations_exit_2(self) -> None:
        target = {"--repo": "acme/demo", "--pr": "12", "--self": "octocat", "--head": HEAD, "--base": "main"}
        for change in ({"--repo": "acme"}, {"--pr": "0"}, {"--self": "octo cat"}, {"--head": "abc123"}):
            argv = [part for pair in {**target, **change}.items() for part in pair]
            with self.subTest(change=change), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as stopped:
                    post_auto_review.main(["check", *argv])
                self.assertEqual(stopped.exception.code, 2)

    def test_command_line_entry_point(self) -> None:
        self.responses_file.write_text(json.dumps(self.responses), encoding="utf-8")
        command = [sys.executable, str(SCRIPT_PATH), "check", "--repo", "acme/demo", "--pr", "12"]
        command += ["--self", "octocat", "--head", HEAD, "--base", "main"]
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        self.assertIs(json.loads(result.stdout)["ready"], True)


if __name__ == "__main__":
    unittest.main()
