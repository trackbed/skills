#!/usr/bin/env python3
"""Read a Pull Request's context and complete review feedback as JSON.

The full read returns pr, inline_comments, reviews, issue_comments, and threads.
It preserves bodies and emits no JSON on failure. Exit 3 identifies a GraphQL thread read
failure. Workflows that allow unknown resolution can retry with --rest-only,
which returns null for threads. Other read failures exit 1.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from typing import TypedDict

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import review_process  # noqa: E402
from json_values import JsonObject  # noqa: E402
from review_threads import read_review_threads  # noqa: E402

NETWORK_TIMEOUT = 30
PR_FIELDS = (
    "number,url,title,body,state,author,baseRefName,headRefName,headRefOid,"
    "isCrossRepository,additions,deletions,changedFiles,reviewDecision,reviewRequests"
)
PR_URL = re.compile(r"https://([A-Za-z0-9.-]+)/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pull/([1-9][0-9]*)")
# gh --include prefixes each JSON body with the HTTP status and headers.
# The next header can follow the previous body directly, and line endings vary.
REST_HEADERS = re.compile(rb"HTTP/\d+(?:\.\d+)? (\d{3})(?: [^\r\n]*)?\r?\n((?:[^\r\n:]+:[^\r\n]*\r?\n)*)\r?\n")
LINK_FIELD = re.compile(rb"^Link:([^\r\n]*)", re.IGNORECASE | re.MULTILINE)
NEXT_LINK = re.compile(
    rb'(?:^|,)[ \t]*<[^>]+>[ \t]*;[ \t]*rel[ \t]*=[ \t]*(?:"next"|next)(?=[ \t]*(?:[,;]|$))', re.IGNORECASE
)


class FeedbackError(Exception):
    """PR context or REST feedback is unavailable."""


class ThreadError(FeedbackError):
    """GraphQL thread feedback is unavailable."""


class _PullRequestContext(TypedDict):
    pr: JsonObject


class PullRequestFeedback(_PullRequestContext, total=False):
    """The printed document. Only a context-only read omits the feedback; null threads mean an unknown state."""

    inline_comments: list[JsonObject]
    reviews: list[JsonObject]
    issue_comments: list[JsonObject]
    threads: list[JsonObject] | None


read_json = partial(review_process.gh_json, error=FeedbackError, timeout=NETWORK_TIMEOUT)


def read_pr(selector: str | None, *, include_base_oid: bool) -> tuple[JsonObject, str, str, int]:
    fields = f"{PR_FIELDS},baseRefOid" if include_base_oid else PR_FIELDS
    args = ["pr", "view", "--json", fields]
    if selector:
        args += ["--", selector]
    pr = read_json(*args, what="Pull Request context")
    if isinstance(pr, dict) and isinstance(pr.get("url"), str):
        match = PR_URL.fullmatch(pr["url"])
        if match and type(pr.get("number")) is int and pr["number"] == int(match[3]):
            return pr, match[1], match[2], int(match[3])
    raise FeedbackError("could not parse the Pull Request URL and number from GitHub")


def read_rest(host: str, endpoint: str) -> list[JsonObject]:
    response = review_process.run(
        ["gh", "api", "--hostname", host, "--paginate", "--include", f"{endpoint}?per_page=100"], NETWORK_TIMEOUT
    )
    if response.returncode != 0:
        detail = review_process.tail(response.stderr) or f"gh exited {response.returncode}"
        raise FeedbackError(f"could not read {endpoint}: {detail}")

    prefix, *pages = REST_HEADERS.split(response.stdout)
    if prefix or not pages:
        raise FeedbackError(f"could not parse all pages of {endpoint}")
    final_headers = pages[-2]
    rows: list[JsonObject] = []
    for offset in range(0, len(pages), 3):
        status, _, body = pages[offset : offset + 3]
        number = offset // 3 + 1
        if status != b"200":
            raise FeedbackError(f"could not read {endpoint}: page {number} returned HTTP {status.decode('ascii')}")
        try:
            page = json.loads(body)
        except ValueError as problem:
            raise FeedbackError(f"could not parse page {number} of {endpoint}: {problem}") from problem
        if not isinstance(page, list) or not all(isinstance(row, dict) for row in page):
            raise FeedbackError(f"could not parse page {number} of {endpoint}: expected a list of objects")
        rows.extend(page)
    if any(NEXT_LINK.search(value) for value in LINK_FIELD.findall(final_headers)):
        raise FeedbackError(f"could not read all pages of {endpoint}: final page advertises a continuation")
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--context-only", action="store_true", help="Read PR metadata only.")
    mode.add_argument(
        "--rest-only", action="store_true", help="Read context and REST feedback with unknown thread state."
    )
    parser.add_argument(
        "--include-base-oid", action="store_true", help="Include the base commit used for diff anchors."
    )
    parser.add_argument("pr", nargs="?", help="PR number or URL. Defaults to the current branch's PR.")
    args = parser.parse_args(argv)

    try:
        pr, host, repo, number = read_pr(args.pr, include_base_oid=args.include_base_oid)
        result: PullRequestFeedback = {"pr": pr}
        if not args.context_only:
            result["inline_comments"] = read_rest(host, f"repos/{repo}/pulls/{number}/comments")
            result["reviews"] = read_rest(host, f"repos/{repo}/pulls/{number}/reviews")
            result["issue_comments"] = read_rest(host, f"repos/{repo}/issues/{number}/comments")
            result["threads"] = (
                None
                if args.rest_only
                else read_review_threads(
                    repo, number, host=host, timeout=NETWORK_TIMEOUT, error=ThreadError, feedback=True
                )
            )
    except FeedbackError as problem:
        print(problem, file=sys.stderr)
        return 3 if isinstance(problem, ThreadError) else 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
