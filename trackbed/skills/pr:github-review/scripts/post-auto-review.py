#!/usr/bin/env python3
"""Post a finished review without a confirmation, marked as automated and not personally reviewed.

  python3 post-auto-review.py check --repo <owner/name> --pr <number> --self <login> --head <commit> \
      --base <branch>
  python3 post-auto-review.py post --repo <owner/name> --pr <number> --self <login> --head <commit> \
      --base <branch> --verdict <approve|comment|request-changes> [--incomplete] < review.json

trackbed:pr:github-review runs this only when the user's own message has `--auto`. `check` runs before the
review starts, so a review that could not be posted is never started. `post` repeats the same checks, then
submits one review. Its stdin is `{"body": str, "comments": [{"path", "line", "side", "body"}]}`.

Every posted text says that an AI agent wrote it and that the account's owner has not personally reviewed it:
the review body opens with that notice, and each inline comment ends with it. This script adds the notices, so
pass the drafts without them.

Only an `approve` verdict approves. `comment` and `request-changes` both submit a comment review; for
`request-changes`, the notice adds that the agent recommends changes before merging.

`--incomplete` says that part of the review failed or was not covered. Such a review cannot approve, and its body
ends with a hidden marker. While your newest automated review has that marker, `check` prints `full_review: true`:
the next automatic review must cover the whole Pull Request, even when the local report is gone.

Nothing is posted when the Pull Request is your own, not open, no longer at `--head`, or no longer targets
`--base`, because a new target branch can add commits nobody reviewed; when you have a pending review on it; or
when you already submitted a review of `--head`. A comment review without a body does not count, because GitHub
records every single comment and thread reply as one.

Prints one JSON document on one line and exits 0 whenever it reaches an outcome; exit 2 means an invalid
invocation. `ready` says whether a review can be posted (`check`). `submit_status` starts with `submitted`,
`not submitted`, `write outcome unknown`, or `unexpected state`. Never retry after the last two: GitHub may
have accepted the review.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
import review_process  # noqa: E402
from json_values import (  # noqa: E402
    JsonObject,
    JsonShapeError,
    as_list,
    as_object,
    as_str,
    list_value,
    object_list_field,
    object_value,
    string_field,
)
from review_process import run, tail  # noqa: E402

NETWORK_TIMEOUT = 60
MAX_REASON = 500
OID_RE = review_process.object_id_pattern()
REPO_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
# Enterprise-managed accounts have an underscore in their login.
LOGIN_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9_-]*[A-Za-z0-9])?")
REJECTED_RE = re.compile(r"\(HTTP (4\d\d)\)")
NOTICE_PREFIX = "> 🤖 **Automated "
INCOMPLETE_MARKER = "<!-- trackbed:auto-review incomplete -->"
CODE_REVIEW_STATES = frozenset({"APPROVED", "CHANGES_REQUESTED", "DISMISSED"})
# Verdict -> the review event to submit and the state GitHub reports for it.
EVENTS = {
    "approve": ("APPROVE", "APPROVED"),
    "comment": ("COMMENT", "COMMENTED"),
    "request-changes": ("COMMENT", "COMMENTED"),
}


class Blocked(Exception):
    """Nothing was posted; the message is the reason."""


gh_json = partial(review_process.gh_json, error=Blocked, timeout=NETWORK_TIMEOUT)


def review_notice(login: str, verdict: str) -> str:
    if verdict == "approve":
        return (
            f"{NOTICE_PREFIX}approval.** An AI agent reviewed this Pull Request and approved it from {login}'s "
            f"account. {login} has not personally reviewed the comments or this approval."
        )
    notice = (
        f"{NOTICE_PREFIX}review.** An AI agent reviewed this Pull Request and posted the result from {login}'s "
        f"account. {login} has not personally reviewed the comments."
    )
    if verdict == "request-changes":
        notice += " The agent recommends changes before merging."
    return notice


def comment_notice(login: str) -> str:
    return f"*🤖 Automated AI review comment, posted from {login}'s account. {login} has not personally reviewed it.*"


def build_payload(review: JsonObject, *, login: str, head: str, verdict: str, incomplete: bool) -> JsonObject:
    """The create-review request, with the notice on the body and on every inline comment."""
    if incomplete and verdict == "approve":
        raise Blocked("an incomplete review cannot approve")
    body = string_field(review, "body").strip()
    if not body:
        raise Blocked("prepared review body is empty")
    comments: list[JsonObject] = []
    for item in object_list_field(review, "comments"):
        path, line, text = as_str(item.get("path")), item.get("line"), as_str(item.get("body")).strip()
        if not path or type(line) is not int or line < 1 or item.get("side") != "RIGHT" or not text:
            raise Blocked("payload validation failed")
        comments.append({"path": path, "line": line, "side": "RIGHT", "body": f"{text}\n\n{comment_notice(login)}"})
    return {
        "commit_id": head,
        "event": EVENTS[verdict][0],
        "body": f"{review_notice(login, verdict)}\n\n{body}" + (f"\n\n{INCOMPLETE_MARKER}" if incomplete else ""),
        "comments": comments,
    }


def needs_full_review(mine: list[JsonObject]) -> bool:
    """Whether the newest automated review among `mine` left part of the Pull Request uncovered."""
    automated = [item for item in mine if as_str(item.get("body")).startswith(NOTICE_PREFIX)]
    if not automated:
        return False
    newest = max(automated, key=lambda item: as_str(item.get("submitted_at")))
    return as_str(newest.get("body")).rstrip().endswith(INCOMPLETE_MARKER)


def check(repo: str, pr: int, login: str, head: str, base: str) -> bool:
    """Raise Blocked unless one new review of `head` can be submitted now; return whether it must be a full one."""
    number = str(pr)
    pages = gh_json("api", "--paginate", "--slurp", f"repos/{repo}/pulls/{number}/reviews", what="existing reviews")
    try:
        reviews = [
            object_value(item, "review") for page in list_value(pages, "pages") for item in list_value(page, "page")
        ]
    except JsonShapeError as error:
        raise Blocked(f"could not read existing reviews: {error}") from error
    # Read the Pull Request last, so a push or a new target branch during the paginated read above is still seen.
    fields = "author,state,headRefOid,baseRefName"
    context = as_object(gh_json("pr", "view", number, "--repo", repo, "--json", fields, what="the Pull Request"))
    author = as_str(as_object(context.get("author")).get("login"))
    state, current = as_str(context.get("state")), as_str(context.get("headRefOid"))
    target = as_str(context.get("baseRefName"))
    if not author or not state or not current or not target:
        raise Blocked("could not read the Pull Request's author, state, head, and base")
    if author.casefold() == login.casefold():
        raise Blocked("this is your own PR")
    if state != "OPEN":
        raise Blocked(f"the PR is {state.lower()}")
    if current != head:
        raise Blocked("PR head moved")
    if target != base:
        raise Blocked("PR base changed")
    mine = [item for item in reviews if as_str(as_object(item.get("user")).get("login")).casefold() == login.casefold()]
    if any(item.get("state") == "PENDING" for item in mine):
        raise Blocked("pending review already exists")
    for item in mine:
        if item.get("commit_id") == head and (
            item.get("state") in CODE_REVIEW_STATES or as_str(item.get("body")).strip()
        ):
            raise Blocked("you already reviewed this head")
    return needs_full_review(mine)


def rejection_reason(stdout: bytes) -> str:
    """The specific errors in GitHub's response, which `gh api` prints only to standard output."""
    try:
        errors = as_list(as_object(json.loads(stdout)).get("errors"))
    except ValueError:
        return ""
    reasons = [item if isinstance(item, str) else json.dumps(item, ensure_ascii=False) for item in errors]
    return " ".join("; ".join(reasons).split())[:MAX_REASON]


def submit(repo: str, pr: int, payload: JsonObject, expected: str) -> JsonObject:
    """Send the review once and describe what GitHub answered."""
    result = run(
        ["gh", "api", "-X", "POST", f"repos/{repo}/pulls/{pr}/reviews", "--input", "-"],
        NETWORK_TIMEOUT,
        json.dumps(payload).encode("utf-8"),
    )
    if result.returncode != 0:
        detail = tail(result.stderr)
        rejected = REJECTED_RE.search(detail)
        # A client error other than a timeout means GitHub refused the request; anything else is uncertain.
        if rejected and rejected.group(1) != "408":
            reason = rejection_reason(result.stdout)
            detail += f" — {reason}" if reason else ""
            return {"submit_status": f"not submitted — GitHub rejected the review: {detail}"}
        return {"submit_status": "write outcome unknown — GitHub API request failed; inspect GitHub"}
    try:
        response = as_object(json.loads(result.stdout))
    except ValueError:
        response = {}
    url = as_str(response.get("html_url"))
    if response.get("state") != expected:
        return {"submit_status": "unexpected state — inspect GitHub", "url": url}
    return {"submit_status": f"submitted — {expected} (automatic)", "url": url}


def resolve(args: argparse.Namespace) -> JsonObject:
    try:
        if args.command == "check":
            return {
                "ready": True,
                "full_review": check(args.repo, args.pr, args.self, args.head, args.base),
                "submit_status": "not submitted — automatic submission not attempted yet",
            }
        try:
            review = object_value(json.loads(sys.stdin.buffer.read()), "review")
            payload = build_payload(
                review, login=args.self, head=args.head, verdict=args.verdict, incomplete=args.incomplete
            )
        except ValueError as error:
            raise Blocked("payload validation failed") from error
        check(args.repo, args.pr, args.self, args.head, args.base)
    except Blocked as reason:
        return {"ready": False, "submit_status": f"not submitted — {reason}"}
    event, expected = EVENTS[args.verdict]
    outcome = submit(args.repo, args.pr, payload, expected)
    return {
        **outcome,
        "event": event,
        "body": payload["body"],
        "comment_notice": comment_notice(args.self),
        "comments": len(list_value(payload["comments"], "comments")),
    }


def pattern(expression: re.Pattern[str], label: str) -> Callable[[str], str]:
    def validate(value: str) -> str:
        if not expression.fullmatch(value):
            raise argparse.ArgumentTypeError(f"expected {label}: {value!r}")
        return value

    return validate


def positive(value: str) -> int:
    if not value.isdigit() or int(value) < 1:
        raise argparse.ArgumentTypeError(f"expected a positive Pull Request number: {value!r}")
    return int(value)


def main(argv: Sequence[str] | None = None) -> int:
    target = argparse.ArgumentParser(add_help=False)
    target.add_argument("--repo", required=True, type=pattern(REPO_RE, "owner/name"))
    target.add_argument("--pr", required=True, type=positive)
    target.add_argument("--self", required=True, type=pattern(LOGIN_RE, "a GitHub login"))
    target.add_argument("--head", required=True, type=pattern(OID_RE, "a full commit object ID"))
    target.add_argument("--base", required=True, help="the target branch the review compared against")
    parser = argparse.ArgumentParser(description="Post a finished review, marked as automated, without a confirmation.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", parents=[target], help="say whether a review could be posted now")
    post = commands.add_parser("post", parents=[target], help="post the review on stdin")
    post.add_argument("--verdict", required=True, choices=sorted(EVENTS))
    post.add_argument("--incomplete", action="store_true", help="part of the review failed or was not covered")
    print(json.dumps(resolve(parser.parse_args(argv)), ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
