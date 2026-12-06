from __future__ import annotations

import io
import json
import re
import subprocess
import unittest
from collections.abc import Sequence
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

if __package__:
    from .script_loader import load_script
else:
    from script_loader import load_script

feedback = load_script("pr_review_feedback", Path(__file__).resolve().parents[2] / "scripts/pr-review-feedback.py")
URL = "https://github.example/team/project/pull/17"
PR = {"number": 17, "url": URL, "reviewDecision": "APPROVED"}
FAILED_PAGE = subprocess.CompletedProcess(["gh"], 1, b'{"data":{"partial":true}}', b"later page failed")
LONG_BODY = "Full review body " * 1000


def rest_pages(*bodies: bytes, newline: bytes = b"\r\n") -> subprocess.CompletedProcess[bytes]:
    headers = b"HTTP/2.0 200 OK\nContent-Type: application/json" + newline * 2
    return subprocess.CompletedProcess(["gh"], 0, b"".join(headers + body for body in bodies), b"")


def page(nodes: Sequence[object], cursor: str | None = None) -> dict[str, object]:
    return {"nodes": list(nodes), "pageInfo": {"hasNextPage": cursor is not None, "endCursor": cursor}}


def threads(nodes: Sequence[object], cursor: str | None = None) -> dict[str, object]:
    return {"data": {"repository": {"pullRequest": {"reviewThreads": page(nodes, cursor)}}}}


class PrReviewFeedbackTest(unittest.TestCase):
    def run_feedback(self, *responses: object, args: list[str] | None = None) -> tuple[int, str, str, list[list[str]]]:
        results = []
        for response in responses:
            if isinstance(response, subprocess.CompletedProcess):
                results.append(response)
            else:
                body = json.dumps(response).encode()
                results.append(
                    rest_pages(body)
                    if isinstance(response, list)
                    else subprocess.CompletedProcess(["gh"], 0, body, b"")
                )
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch("review_process.run", side_effect=results) as run, redirect_stdout(stdout), redirect_stderr(stderr):
            code = feedback.main(args if args is not None else ["--", URL])
        return code, stdout.getvalue(), stderr.getvalue(), [call.args[0] for call in run.call_args_list]

    def test_reads_all_thread_and_comment_pages_and_preserves_rest_anchor_and_bodies(self) -> None:
        first_comments = [{"id": f"comment-{i}"} for i in range(100)]
        last_comment = {"id": "comment-100", "body": LONG_BODY, "isMinimized": True, "minimizedReason": "outdated"}
        thread = {"id": "thread-1", "isResolved": True, "comments": page(first_comments, "comment-cursor")}
        other = {"id": "thread-2", "isResolved": False, "comments": page([{"id": "other-comment"}])}
        inline = {"node_id": "comment-100", "original_line": 12, "body": LONG_BODY}
        code, out, err, calls = self.run_feedback(
            PR,
            [{"node_id": "comment-0"}, inline],
            [{"body": LONG_BODY, "state": "APPROVED"}],
            [{"body": LONG_BODY}],
            threads([thread], "thread-cursor"),
            threads([other]),
            {"data": {"node": {"comments": page([last_comment])}}},
        )
        self.assertEqual(code, 0, err)
        result = json.loads(out)
        self.assertEqual(result["pr"], PR)
        self.assertEqual(result["threads"][0]["comments"]["nodes"], [*first_comments, last_comment])
        self.assertEqual(result["threads"][1]["id"], "thread-2")
        self.assertEqual(result["inline_comments"], [{"node_id": "comment-0"}, inline])
        self.assertEqual(result["reviews"], [{"body": LONG_BODY, "state": "APPROVED"}])
        self.assertEqual(result["issue_comments"], [{"body": LONG_BODY}])
        self.assertEqual(calls[0][-2:], ["--", URL])
        self.assertIn("reviewDecision", calls[0][4].split(","))
        self.assertTrue(all("--hostname" in call and "github.example" in call for call in calls[1:]))
        self.assertEqual(
            [call[-1] for call in calls[1:4]],
            [
                "repos/team/project/pulls/17/comments?per_page=100",
                "repos/team/project/pulls/17/reviews?per_page=100",
                "repos/team/project/issues/17/comments?per_page=100",
            ],
        )
        self.assertTrue(all({"--paginate", "--include"} <= set(call) and "--slurp" not in call for call in calls[1:4]))
        self.assertIn("cursor=thread-cursor", calls[5])
        self.assertIn("cursor=comment-cursor", calls[6])
        self.assertIn("thread=thread-1", calls[6])
        thread_query, next_thread_query, comment_query = [
            next(arg for arg in call if arg.startswith("query=")) for call in calls[4:]
        ]
        for query in (thread_query, next_thread_query):
            self.assertRegex(query, r"reviewThreads\s*\([^)]*after\s*:\s*\$cursor")
            thread_fragment = query.split("fragment ReviewThreadPage", 1)[1].split("fragment ReviewCommentPage", 1)[0]
            thread_fields = set(re.findall(r"\w+", thread_fragment))
            self.assertTrue({"pageInfo", "hasNextPage", "endCursor", "id", "isResolved", "isOutdated"} <= thread_fields)
            self.assertTrue({"path", "line", "diffSide", "startDiffSide", "startLine"} <= thread_fields)
            self.assertTrue(
                {"originalLine", "originalStartLine", "subjectType", "resolvedBy", "login"} <= thread_fields
            )
        self.assertRegex(comment_query, r"comments\s*\([^)]*after\s*:\s*\$cursor")
        for query in (thread_query, next_thread_query, comment_query):
            comment_fields = set(re.findall(r"\w+", query.split("fragment ReviewCommentPage", 1)[1]))
            self.assertTrue({"pageInfo", "hasNextPage", "endCursor", "id", "body", "minimizedReason"} <= comment_fields)
            self.assertTrue({"isMinimized", "state", "author", "login", "__typename"} <= comment_fields)

    def test_full_read_continues_past_the_lightweight_page_limit(self) -> None:
        thread_pages = []
        for index in range(21):
            comments = page([{"id": f"comment-{index}"}])
            thread = {"id": f"thread-{index}", "isResolved": False, "comments": comments}
            thread_pages.append(threads([thread], f"cursor-{index}" if index < 20 else None))
        code, out, err, calls = self.run_feedback(PR, [], [], [], *thread_pages)
        self.assertEqual(code, 0, err)
        self.assertEqual([thread["id"] for thread in json.loads(out)["threads"]], [f"thread-{i}" for i in range(21)])
        self.assertIn("cursor=cursor-19", calls[-1])

    def test_full_read_rejects_unknown_resolution_state(self) -> None:
        for state in ({}, {"isResolved": None}, {"isResolved": "false"}):
            with self.subTest(state=state):
                thread = {"id": "thread-1", "comments": page([{"id": "comment-1"}]), **state}
                code, out, err, _ = self.run_feedback(PR, [], [], [], threads([thread]))
                self.assertEqual(code, 3)
                self.assertEqual(out, "")
                self.assertIn("invalid resolution state", err)

    def test_failed_second_graphql_page_has_no_partial_output(self) -> None:
        incomplete_thread = {"id": "thread-1", "isResolved": False, "comments": page([], "comment-cursor")}
        for first_page, label in (
            (threads([], "thread-cursor"), "review threads"),
            (threads([incomplete_thread]), "comments on review thread thread-1"),
        ):
            with self.subTest(label=label):
                code, out, err, calls = self.run_feedback(PR, [], [], [], first_page, FAILED_PAGE)
                self.assertEqual(code, 3)
                self.assertEqual(out, "")
                self.assertIn(label, err)
                self.assertIn("later page failed", err)
                self.assertEqual(len(calls), 6)

    def test_malformed_later_graphql_page_has_no_partial_output(self) -> None:
        incomplete_thread = {"id": "thread-1", "isResolved": False, "comments": page([], "comment-cursor")}
        for first_page, malformed_page in (
            (threads([], "thread-cursor"), threads([None])),
            (threads([incomplete_thread]), {"data": {"node": {"comments": page([None])}}}),
        ):
            with self.subTest(first_page=first_page):
                code, out, err, _ = self.run_feedback(PR, [], [], [], first_page, malformed_page)
                self.assertEqual(code, 3)
                self.assertEqual(out, "")
                self.assertIn("could not parse", err)

    def test_graphql_error_with_partial_data_fails(self) -> None:
        code, out, err, _ = self.run_feedback(PR, [], [], [], {**threads([]), "errors": [{"message": "partial"}]})
        self.assertEqual(code, 3)
        self.assertEqual(out, "")
        self.assertIn("could not parse", err)

    def test_failed_or_malformed_rest_page_has_no_partial_output(self) -> None:
        failed_later_page = subprocess.CompletedProcess(["gh"], 1, rest_pages(b"[]").stdout, b"later page failed")
        bad_status = rest_pages(b"[]", b"[]")
        bad_status.stdout = bad_status.stdout.replace(b"200 OK\n", b"503 Unavailable\n", 1)
        for response in (
            FAILED_PAGE,
            failed_later_page,
            bad_status,
            subprocess.CompletedProcess(["gh"], 0, b"[]", b""),
            rest_pages(b"null"),
            rest_pages(b'{"message":"bad page"}'),
            rest_pages(b"[null]"),
        ):
            with self.subTest(response=response):
                code, out, err, calls = self.run_feedback(PR, [], response)
                self.assertEqual(code, 1)
                self.assertEqual(out, "")
                self.assertIn("repos/team/project/pulls/17/reviews", err)
                self.assertEqual(len(calls), 3)

    def test_malformed_rest_page_cannot_merge_with_the_next_page(self) -> None:
        for newline in (b"\r\n", b"\n"):
            with self.subTest(newline=newline):
                response = rest_pages(b'[{"id":1}', b'[{"id":2}]', newline=newline)
                code, out, err, calls = self.run_feedback(PR, response)
                self.assertEqual(code, 1)
                self.assertEqual(out, "")
                self.assertIn("could not parse page 1", err)
                self.assertEqual(len(calls), 2)

    def test_empty_first_rest_page_preserves_the_next_page(self) -> None:
        comment = {"body": "First line\nHTTP/2.0 200 OK\nContent-Type: application/json\n\nLast line"}
        for newline in (b"\r\n", b"\n"):
            with self.subTest(newline=newline):
                response = rest_pages(b"[]", json.dumps([comment], indent=2).encode() + b"\n", newline=newline)
                code, out, err, _ = self.run_feedback(PR, response, [], [], threads([]))
                self.assertEqual(code, 0, err)
                self.assertEqual(json.loads(out)["inline_comments"], [comment])

    def test_rest_read_requires_a_terminal_page_and_preserves_page_order(self) -> None:
        first = rest_pages(b'[{"id":1}]\n').stdout.replace(
            b"Content-Type: application/json",
            b'Content-Type: application/json\r\nLink: </first>; rel="first"\r\nLink: </second>; rel="next"',
        )
        incomplete = subprocess.CompletedProcess(["gh"], 0, first, b"")
        code, out, err, calls = self.run_feedback(PR, incomplete)
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("final page advertises a continuation", err)
        self.assertEqual(len(calls), 2)

        complete = subprocess.CompletedProcess(["gh"], 0, first + rest_pages(b'[{"id":2}]', newline=b"\n").stdout, b"")
        code, out, err, _ = self.run_feedback(PR, complete, [], [], threads([]))
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["inline_comments"], [{"id": 1}, {"id": 2}])

    def test_rest_only_returns_unknown_thread_state(self) -> None:
        code, out, err, calls = self.run_feedback(PR, [], [], [], args=["--rest-only", "--", URL])
        self.assertEqual(code, 0, err)
        self.assertEqual(
            json.loads(out), {"pr": PR, "threads": None, "inline_comments": [], "reviews": [], "issue_comments": []}
        )
        self.assertFalse(any("graphql" in call for call in calls))

    def test_context_only_looks_up_the_current_branch_by_default(self) -> None:
        code, out, err, calls = self.run_feedback(PR, args=["--context-only"])
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"pr": PR})
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1:4], ["pr", "view", "--json"])
        self.assertEqual(len(calls[0]), 5)
        fields = set(calls[0][4].split(","))
        self.assertTrue({"body", "headRefOid", "headRefName", "reviewRequests"} <= fields)
        self.assertNotIn("baseRefOid", fields)

    def test_reviewer_context_can_request_the_base_commit(self) -> None:
        context = {**PR, "baseRefOid": "a" * 40}
        code, out, err, calls = self.run_feedback(context, args=["--context-only", "--include-base-oid", "--", URL])
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"pr": context})
        self.assertIn("baseRefOid", calls[0][4].split(","))

    def test_invalid_pr_context_stops_before_feedback(self) -> None:
        code, out, err, calls = self.run_feedback({**PR, "number": 18})
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("Pull Request URL and number", err)
        self.assertEqual(len(calls), 1)
