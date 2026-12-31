"""The checks before, and the single write of, a submitted GitHub review.

Shared by `post-auto-review.py` (trackbed:pr:github-review --auto) and `finished-reviews.py`
(trackbed:pr:review-queue). Each caller decides what authorizes the write and what the review says.
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Callable
from functools import partial

import review_process
from json_values import (
    JsonObject,
    JsonShapeError,
    as_list,
    as_object,
    as_str,
    list_value,
    object_list_field,
    object_value,
)
from review_process import run, tail

NETWORK_TIMEOUT = 60
MAX_REASON = 500
OID_RE = review_process.object_id_pattern()
REPO_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
# Enterprise-managed accounts have an underscore in their login.
LOGIN_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9_-]*[A-Za-z0-9])?")
REJECTED_RE = re.compile(r"\(HTTP (4\d\d)\)")
CODE_REVIEW_STATES = frozenset({"APPROVED", "CHANGES_REQUESTED", "DISMISSED"})


class Blocked(Exception):
    """Nothing was posted; the message is the reason."""


gh_json = partial(review_process.gh_json, error=Blocked, timeout=NETWORK_TIMEOUT)


def inline_comments(review: JsonObject) -> list[JsonObject]:
    """The review's inline comments, or Blocked when GitHub could not anchor one of them."""
    comments: list[JsonObject] = []
    for item in object_list_field(review, "comments"):
        path, line, text = as_str(item.get("path")), item.get("line"), as_str(item.get("body")).strip()
        if not path or type(line) is not int or line < 1 or item.get("side") != "RIGHT" or not text:
            raise Blocked("payload validation failed")
        comments.append({"path": path, "line": line, "side": "RIGHT", "body": text})
    return comments


def check_postable(repo: str, pr: int, login: str, head: str, base: str) -> list[JsonObject]:
    """Raise Blocked unless one new review of `head` can be submitted now; return the login's earlier reviews."""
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
    return mine


def rejection_reason(stdout: bytes) -> str:
    """The specific errors in GitHub's response, which `gh api` prints only to standard output."""
    try:
        errors = as_list(as_object(json.loads(stdout)).get("errors"))
    except ValueError:
        return ""
    reasons = [item if isinstance(item, str) else json.dumps(item, ensure_ascii=False) for item in errors]
    return " ".join("; ".join(reasons).split())[:MAX_REASON]


def submit_review(repo: str, pr: int, payload: JsonObject, expected: str) -> JsonObject:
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
    return {"submit_status": f"submitted — {expected}", "url": url}


def pattern(expression: re.Pattern[str], label: str) -> Callable[[str], str]:
    """An argparse type that accepts only a full match of `expression`."""

    def validate(value: str) -> str:
        if not expression.fullmatch(value):
            raise argparse.ArgumentTypeError(f"expected {label}: {value!r}")
        return value

    return validate


def positive(value: str) -> int:
    if not value.isdigit() or int(value) < 1:
        raise argparse.ArgumentTypeError(f"expected a positive Pull Request number: {value!r}")
    return int(value)
