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
import sys
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
from github_review import (  # noqa: E402
    LOGIN_RE,
    OID_RE,
    REPO_RE,
    Blocked,
    check_postable,
    inline_comments,
    pattern,
    positive,
    submit_review,
)
from json_values import JsonObject, as_str, list_value, object_value, string_field  # noqa: E402

NOTICE_PREFIX = "> 🤖 **Automated "
INCOMPLETE_MARKER = "<!-- trackbed:auto-review incomplete -->"
# Verdict -> the review event to submit and the state GitHub reports for it.
EVENTS = {
    "approve": ("APPROVE", "APPROVED"),
    "comment": ("COMMENT", "COMMENTED"),
    "request-changes": ("COMMENT", "COMMENTED"),
}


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
    notice = comment_notice(login)
    comments = [{**item, "body": f"{item['body']}\n\n{notice}"} for item in inline_comments(review)]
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


def resolve(args: argparse.Namespace) -> JsonObject:
    try:
        if args.command == "check":
            return {
                "ready": True,
                "full_review": needs_full_review(check_postable(args.repo, args.pr, args.self, args.head, args.base)),
                "submit_status": "not submitted — automatic submission not attempted yet",
            }
        try:
            review = object_value(json.loads(sys.stdin.buffer.read()), "review")
            payload = build_payload(
                review, login=args.self, head=args.head, verdict=args.verdict, incomplete=args.incomplete
            )
        except ValueError as error:
            raise Blocked("payload validation failed") from error
        check_postable(args.repo, args.pr, args.self, args.head, args.base)
    except Blocked as reason:
        return {"ready": False, "submit_status": f"not submitted — {reason}"}
    event, expected = EVENTS[args.verdict]
    outcome = submit_review(args.repo, args.pr, payload, expected)
    if outcome["submit_status"] == f"submitted — {expected}":
        outcome["submit_status"] = f"submitted — {expected} (automatic)"
    return {
        **outcome,
        "event": event,
        "body": payload["body"],
        "comment_notice": comment_notice(args.self),
        "comments": len(list_value(payload["comments"], "comments")),
    }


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
