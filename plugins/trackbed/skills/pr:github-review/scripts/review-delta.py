#!/usr/bin/env python3
"""Decide how much of a Pull Request a re-review needs: only what changed since your last review.

  python3 review-delta.py --repo <owner/name> --pr <number> --self <login> \
      --head <commit> --base <commit> --trunk <ref> \
      [--since <commit> | --report-head <commit> --report-time <UTC time>]

Run it inside a checkout of the Pull Request's repository. `--head` is the Pull Request head, `--base` is
the commit this Pull Request's own commits start from (the review's merge base), and `--trunk` is the branch
the stack, or the Pull Request itself, merges into. Prints one JSON document on one line and exits 0
whenever it reaches a decision; exit 2 means an invalid invocation.

Your last review is the newest review you submitted that looked at code: an approval, a change request, a
dismissed review, or a comment review with a summary body. A comment review without a body does not count,
because GitHub records every single comment and thread reply as one. `--report-head` and `--report-time`
describe an earlier local review report; when it is newer than your last GitHub review, or you have none, it
is your last review. `--since` names the reviewed commit outright and skips reading reviews from GitHub.

Scopes:

- `first`: you have not reviewed this Pull Request yet; review all of it.
- `unchanged`: no commit in this layer changed since your last review, either because nothing was pushed or
  because a rebase or restack re-applied every commit with the same patch.
- `delta`: review only the commits after `review_base`.
- `full`: the changes could not be isolated, a reviewed patch was removed or replaced, or the first commit
  changed; review all of it.

After a rebase or restack, commits are matched by `git patch-id --verbatim`, preserving semantic whitespace.
GitHub does not record the base a review saw, so the last-reviewed version of this layer is taken to start
after the newest commit below it
whose patch also existed at your last review. A commit that moved up from below that point counts as
changed; one that was the top of the layer below at your last review counts as reviewed. Every failure
falls back to `full`, never to a smaller scope.

Without `--since`, the helper reads your reviews from GitHub. It may fetch your last reviewed commit by object ID.
It never writes to GitHub and never changes branches, the index, or the working tree.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path
from typing import TypedDict

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
import review_process  # noqa: E402
from json_values import JsonShapeError, as_object, list_value  # noqa: E402
from review_process import run  # noqa: E402

SCHEMA_VERSION = 1
LOCAL_TIMEOUT = 120
NETWORK_TIMEOUT = 60
MAX_COMMITS = 500
OID_RE = review_process.object_id_pattern()
REPO_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
LOGIN_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?")
TIME_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
CODE_REVIEW_STATES = frozenset({"APPROVED", "CHANGES_REQUESTED", "DISMISSED"})
# Normalize the log output that `git patch-id` hashes, whatever the user's configuration.
PATCH_LOG = (
    "-c",
    "log.showSignature=false",
    "-c",
    "diff.noprefix=false",
    "-c",
    "diff.mnemonicPrefix=false",
    "log",
    "--no-merges",
    "-p",
    "--binary",
    "--no-color",
    "--no-ext-diff",
    "--no-textconv",
    "--format=commit %H",
)


class SelectedReview(TypedDict):
    """Your last review; `source` is `github`, `report`, or `since`, and only `github` has an ID and a state."""

    source: str
    id: object
    state: str | None
    submitted_at: str | None
    commit: str


class LayerCommit(TypedDict):
    oid: str
    subject: str
    status: str


class DroppedCommit(TypedDict):
    oid: str
    subject: str


class DeltaDecision(TypedDict):
    """The printed document; `review_base` is set only for the `delta` scope."""

    schema_version: int
    scope: str
    reason: str
    last_review: SelectedReview | None
    review_base: str | None
    commits: list[LayerCommit]
    dropped: list[DroppedCommit]
    lower_layers_changed: bool | None
    notes: list[str]


class Fallback(Exception):
    """The changes since the last review cannot be isolated; the message is the reason."""


git = partial(review_process.git, error=Fallback, timeout=LOCAL_TIMEOUT)
gh_json = partial(review_process.gh_json, error=Fallback, timeout=NETWORK_TIMEOUT)
is_ancestor = partial(review_process.is_ancestor, timeout=LOCAL_TIMEOUT)


def has_commit(oid: str) -> bool:
    return run(["git", "cat-file", "-e", f"{oid}^{{commit}}"], LOCAL_TIMEOUT).returncode == 0


def merge_base(first: str, second: str) -> str | None:
    result = run(["git", "merge-base", first, second], LOCAL_TIMEOUT)
    oid = result.stdout.decode("utf-8", "replace").strip()
    return oid if result.returncode == 0 and OID_RE.fullmatch(oid) else None


def has_merges(start: str, end: str) -> bool:
    return bool(git("rev-list", "--merges", "--max-count=1", f"{start}..{end}").strip())


def commits(start: str, end: str) -> list[tuple[str, str]]:
    """Commits after `start` up to `end`, oldest first, as (object ID, subject) pairs."""
    pairs = []
    for line in git("log", "--reverse", "--no-merges", "--format=%H%x00%s", f"{start}..{end}").splitlines():
        oid, _, subject = line.partition("\0")
        pairs.append((oid, subject))
    return pairs


def patch_ids(start: str, end: str) -> dict[str, str]:
    """Whitespace-preserving patch IDs after `start` up to `end`; empty commits have none."""
    log = git(*PATCH_LOG, f"{start}..{end}")
    if not log.strip():
        return {}
    ids = {}
    for line in git("patch-id", "--verbatim", input=log.encode("utf-8")).splitlines():
        parts = line.split()
        if len(parts) == 2:
            ids[parts[1]] = parts[0]
    return ids


def gh_items(path: str, what: str) -> list[object]:
    pages = gh_json("api", "--paginate", "--slurp", path, what=what)
    try:
        return [item for page in list_value(pages, "pages") for item in list_value(page, "page")]
    except JsonShapeError as error:
        raise Fallback(f"could not parse {what}: expected pages of lists") from error


def last_review(reviews: list[object], login: str) -> SelectedReview | None:
    """The newest submitted review by `login` that looked at code, as the fields the report shows."""
    best: SelectedReview | None = None
    newest = ""
    for item in reviews:
        review = as_object(item)
        user = as_object(review.get("user"))
        state, commit, submitted = review.get("state"), review.get("commit_id"), review.get("submitted_at")
        body = review.get("body")
        if user.get("login") != login:
            continue
        if not (isinstance(commit, str) and OID_RE.fullmatch(commit) and isinstance(submitted, str)):
            continue
        if not isinstance(state, str):
            raise Fallback("could not parse your earlier reviews: expected a string review state")
        has_summary = isinstance(body, str) and bool(body.strip())
        if state not in CODE_REVIEW_STATES and not (state == "COMMENTED" and has_summary):
            continue
        if best is None or submitted > newest:
            newest = submitted
            best = {
                "source": "github",
                "id": review.get("id"),
                "state": state,
                "submitted_at": submitted,
                "commit": commit,
            }
    return best


def decision(
    scope: str,
    reason: str,
    *,
    last_review: SelectedReview | None = None,
    review_base: str | None = None,
    commits: Sequence[LayerCommit] = (),
    dropped: Sequence[DroppedCommit] = (),
    lower_layers_changed: bool | None = None,
) -> DeltaDecision:
    return {
        "schema_version": SCHEMA_VERSION,
        "scope": scope,
        "reason": reason,
        "last_review": last_review,
        "review_base": review_base,
        "commits": list(commits),
        "dropped": list(dropped),
        "lower_layers_changed": lower_layers_changed,
        "notes": [],
    }


def entries(pairs: list[tuple[str, str]], changed: set[str]) -> list[LayerCommit]:
    return [
        {"oid": oid, "subject": subject, "status": "changed" if oid in changed else "unchanged"}
        for oid, subject in pairs
    ]


def appended(old: str, head: str, base: str) -> DeltaDecision:
    """New commits on top of the last reviewed head, with no history rewritten."""
    if has_merges(old, head):
        raise Fallback("merge commits arrived since your last review")
    new = {oid for oid, _ in commits(old, head)}
    listed = entries(commits(base, head), new)
    if old == base:
        return decision("full", "every commit in this layer is new since your last review", commits=listed)
    reason = f"{len(new)} of {len(listed)} commits in this layer are new since your last review"
    return decision("delta", reason, review_base=old, commits=listed, lower_layers_changed=False)


def rewritten(old: str, head: str, base: str, trunk: str) -> DeltaDecision:
    """Match this layer's commits to the last reviewed version of it by patch after a rebase or restack."""
    resolved = run(["git", "rev-parse", "--verify", "--quiet", f"{trunk}^{{commit}}"], LOCAL_TIMEOUT)
    trunk_oid = resolved.stdout.decode("utf-8", "replace").strip()
    if resolved.returncode != 0 or not OID_RE.fullmatch(trunk_oid):
        raise Fallback(f"the trunk `{trunk}` does not resolve to a commit")
    new_bottom, old_bottom = merge_base(head, trunk_oid), merge_base(old, trunk_oid)
    if not new_bottom or not old_bottom or not is_ancestor(new_bottom, base):
        raise Fallback("your last reviewed commit and this Pull Request share no history with the trunk")
    if has_merges(new_bottom, head) or has_merges(old_bottom, old):
        raise Fallback("the stack contains merge commits")
    old_series, lower, layer = commits(old_bottom, old), commits(new_bottom, base), commits(base, head)
    if len(old_series) + len(lower) + len(layer) > MAX_COMMITS:
        raise Fallback(f"more than {MAX_COMMITS} commits to compare")
    old_ids, new_ids = patch_ids(old_bottom, old), patch_ids(new_bottom, head)
    position = {oid: index for index, (oid, _) in enumerate(old_series)}
    old_by_patch: dict[str, list[str]] = {}
    for oid, _ in old_series:
        if oid in old_ids:
            old_by_patch.setdefault(old_ids[oid], []).append(oid)

    start = 0
    if lower:
        matches = (old_by_patch.get(new_ids.get(oid, ""), []) for oid, _ in reversed(lower))
        boundary = next((max(found, key=position.__getitem__) for found in matches if found), None)
        if boundary is None:
            raise Fallback(
                "the layers below were rewritten, so where this layer started at your last review is unknown"
            )
        start = position[boundary] + 1
    reviewed = old_series[start:]
    reviewed_patches = {old_ids[oid] for oid, _ in reviewed if oid in old_ids}
    changed = {oid for oid, _ in layer if oid in new_ids and new_ids[oid] not in reviewed_patches}
    layer_patches = {new_ids[oid] for oid, _ in layer if oid in new_ids}
    dropped: list[DroppedCommit] = [
        {"oid": oid, "subject": subject}
        for oid, subject in reviewed
        if oid in old_ids and old_ids[oid] not in layer_patches
    ]
    lower_changed = any(new_ids.get(oid) not in old_by_patch for oid, _ in lower if oid in new_ids)
    decide = partial(decision, commits=entries(layer, changed), dropped=dropped, lower_layers_changed=lower_changed)
    if dropped:
        return decide("full", "reviewed patches were removed or replaced, so the whole layer needs review")
    if not changed:
        return decide("unchanged", "every commit in this layer has the same patch as at your last review")
    first = next(index for index, (oid, _) in enumerate(layer) if oid in changed)
    if first == 0:
        reason = "the first commit in this layer changed since your last review, so the whole layer needs review"
        return decide("full", reason)
    reason = f"{len(changed)} of {len(layer)} commits in this layer changed since your last review"
    return decide("delta", reason, review_base=layer[first - 1][0])


def compare(old: str, head: str, base: str, trunk: str) -> DeltaDecision:
    """Compare the last reviewed commit with the head, fetching it if needed; raise Fallback when that is impossible."""
    if old == head:
        return decision("unchanged", "no commits were pushed since your last review", lower_layers_changed=False)
    if not has_commit(old):
        run(["git", "fetch", "--quiet", "--no-tags", "origin", old], NETWORK_TIMEOUT)
        if not has_commit(old):
            raise Fallback(f"your last reviewed commit {old[:12]} is no longer available")
    if not is_ancestor(base, head):
        raise Fallback("the review base is not an ancestor of the Pull Request head")
    if is_ancestor(old, head) and is_ancestor(base, old):
        return appended(old, head, base)
    return rewritten(old, head, base, trunk)


def resolve(args: argparse.Namespace) -> DeltaDecision:
    """Pick your last review and scope the re-review from it; anything unclear means reviewing the whole layer."""
    previous: SelectedReview | None
    if args.since:
        previous = {"source": "since", "id": None, "state": None, "submitted_at": None, "commit": args.since}
    else:
        try:
            reviews = gh_items(f"repos/{args.repo}/pulls/{args.pr}/reviews", "your earlier reviews")
            previous = last_review(reviews, args.self)
        except Fallback as error:
            return decision("full", str(error))
        if args.report_head and (previous is None or args.report_time > (previous["submitted_at"] or "")):
            previous = {
                "source": "report",
                "id": None,
                "state": None,
                "submitted_at": args.report_time,
                "commit": args.report_head,
            }
    if previous is None:
        return decision("first", "you have not reviewed this Pull Request yet")
    try:
        result = compare(previous["commit"], args.head, args.base, args.trunk)
    except Fallback as error:
        return decision("full", str(error), last_review=previous)
    result["last_review"] = previous
    return result


def oid(value: str) -> str:
    if not OID_RE.fullmatch(value):
        raise argparse.ArgumentTypeError(f"expected a full commit object ID: {value!r}")
    return value


def pattern(expression: re.Pattern[str], label: str) -> Callable[[str], str]:
    def check(value: str) -> str:
        if not expression.fullmatch(value):
            raise argparse.ArgumentTypeError(f"expected {label}: {value!r}")
        return value

    return check


def positive(value: str) -> int:
    if not value.isdigit() or int(value) < 1:
        raise argparse.ArgumentTypeError(f"expected a positive Pull Request number: {value!r}")
    return int(value)


def trunk_ref(value: str) -> str:
    if not value or value.startswith("-") or any(char.isspace() for char in value) or ".." in value:
        raise argparse.ArgumentTypeError(f"expected a branch or remote-tracking ref: {value!r}")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scope a re-review to what changed since your last review.")
    parser.add_argument("--repo", required=True, type=pattern(REPO_RE, "owner/name"))
    parser.add_argument("--pr", required=True, type=positive)
    parser.add_argument("--self", required=True, type=pattern(LOGIN_RE, "a GitHub login"))
    parser.add_argument("--head", required=True, type=oid)
    parser.add_argument("--base", required=True, type=oid)
    parser.add_argument("--trunk", required=True, type=trunk_ref)
    parser.add_argument(
        "--since", type=oid, help="the reviewed commit to compare with, instead of your last GitHub review"
    )
    parser.add_argument("--report-head", type=oid, help="the head an earlier local review report covered")
    parser.add_argument("--report-time", type=pattern(TIME_RE, "a UTC time such as 2026-10-01T10:00:00Z"))
    args = parser.parse_args(argv)
    if bool(args.report_head) != bool(args.report_time):
        parser.error("--report-head and --report-time go together")
    if args.since and args.report_head:
        parser.error("--since cannot be combined with --report-head")
    print(json.dumps(resolve(args), separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
