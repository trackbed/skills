#!/usr/bin/env python3
"""Report what the current branch's open Pull Request still needs before it is in shape.

  python3 shape-snapshot.py

Reads the Pull Request for the current branch with `gh`, fetches its target branch from `origin`, and reads
its checks and review threads. It never writes to GitHub and never changes a branch, the index, or the working
tree; the only Git state it updates is the remote-tracking ref of the target branch.

Prints one JSON document on one line. Exit 0 carries `"status": "ok"`. Exit 1 means the Pull Request could not
be read: the document carries `"status": "error"` and a `message`. Exit 2 means an invalid invocation.

The three needs:

- `rebase`: the target branch has commits the checked-out branch lacks.
- `ci`: a check that was not skipped failed, was cancelled, or has not finished.
- `ai_feedback`: an unresolved inline review thread whose reviewer comments all come from bot or app accounts,
  with no reply from the Pull Request author after the latest of them.

`local.relation` says how the checkout relates to the Pull Request head. The needs describe the Pull Request
only when it is `equal`, because the rebase count is measured from the checkout.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from typing import TypedDict

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
import review_process  # noqa: E402
from json_values import JsonObject, as_object, as_str  # noqa: E402
from pr_checks import (  # noqa: E402
    PR_URL_RE,
    CiCheckResult,
    bucket_state,
    conclusion_bucket,
    read_checks,
    summarize_states,
)
from review_process import run, tail  # noqa: E402
from review_threads import classify_thread, read_review_threads  # noqa: E402

SCHEMA_VERSION = 1
LOCAL_TIMEOUT = 60
NETWORK_TIMEOUT = 120
PR_FIELDS = "number,url,state,isDraft,baseRefName,headRefName,headRefOid,author"
OID_RE = review_process.object_id_pattern()


class ShapePullRequest(TypedDict):
    """The open Pull Request of the current branch; `host`, `owner`, and `name` are left out of the output."""

    number: int
    url: str
    state: str
    draft: bool
    base: str
    head: str
    head_oid: str
    author: str | None
    host: str
    owner: str
    name: str


class BaseState(TypedDict):
    ref: str
    behind: int


class ShapeError(Exception):
    """The Pull Request could not be read; the message says why."""


git = partial(review_process.git, error=ShapeError, timeout=LOCAL_TIMEOUT)
is_ancestor = partial(review_process.is_ancestor, timeout=LOCAL_TIMEOUT)
valid_branch = partial(review_process.valid_branch, timeout=LOCAL_TIMEOUT)


def pull_request() -> ShapePullRequest:
    """The open Pull Request for the current branch, with the repository parsed from its URL."""
    result = run(["gh", "pr", "view", "--json", PR_FIELDS], LOCAL_TIMEOUT)
    if result.returncode != 0:
        reason = tail(result.stderr) or f"gh exited {result.returncode}"
        raise ShapeError(f"could not read a Pull Request for the current branch: {reason}")
    try:
        data = as_object(json.loads(result.stdout or b"null"))
    except ValueError as error:
        raise ShapeError(f"could not parse the Pull Request: {error}") from error
    raw_url = as_str(data.get("url"))
    url = PR_URL_RE.fullmatch(raw_url)
    head_oid = as_str(data.get("headRefOid"))
    head, base = as_str(data.get("headRefName")), as_str(data.get("baseRefName"))
    if url is None:
        raise ShapeError("could not parse the Pull Request for the current branch")
    number = int(url["number"])
    if (
        data.get("number") != number
        or not OID_RE.fullmatch(head_oid)
        or not valid_branch(head)
        or not valid_branch(base)
    ):
        raise ShapeError("could not parse the Pull Request for the current branch")
    if data.get("state") != "OPEN":
        raise ShapeError(f"Pull Request #{data['number']} is {str(data.get('state')).lower()}, not open")
    author = as_object(data.get("author")).get("login")
    return {
        "number": number,
        "url": raw_url,
        "state": "OPEN",
        "draft": bool(data.get("isDraft")),
        "base": base,
        "head": head,
        "head_oid": head_oid,
        "author": author if isinstance(author, str) else None,
        "host": url["host"],
        "owner": url["owner"],
        "name": url["name"],
    }


def local_state(pr_head: str) -> JsonObject:
    """How the checkout relates to the Pull Request head: equal, ahead, behind, diverged, or unknown."""
    head = git("rev-parse", "HEAD").strip()
    if head == pr_head:
        relation = "equal"
    elif run(["git", "cat-file", "-e", f"{pr_head}^{{commit}}"], LOCAL_TIMEOUT).returncode != 0:
        relation = "unknown"
    elif is_ancestor(pr_head, head):
        relation = "ahead"
    elif is_ancestor(head, pr_head):
        relation = "behind"
    else:
        relation = "diverged"
    return {
        "branch": git("branch", "--show-current").strip() or None,
        "head_oid": head,
        "relation": relation,
        "dirty": bool(git("status", "--porcelain").strip()),
    }


def base_state(base: str) -> BaseState:
    """Fetch the target branch and count its commits the checkout lacks."""
    ref = f"refs/remotes/origin/{base}"
    fetched = run(["git", "fetch", "--quiet", "--no-tags", "origin", f"+refs/heads/{base}:{ref}"], NETWORK_TIMEOUT)
    if fetched.returncode != 0:
        raise ShapeError(f"could not fetch `{base}` from origin: {tail(fetched.stderr) or 'git fetch failed'}")
    return {"ref": f"origin/{base}", "behind": int(git("rev-list", "--count", f"HEAD..{ref}"))}


def checks_state() -> JsonObject:
    rows = read_checks(timeout=LOCAL_TIMEOUT, error=ShapeError)
    counts = {"pass": 0, "skipping": 0, "fail": 0, "cancel": 0, "pending": 0}
    states: set[CiCheckResult] = set()
    failing: list[JsonObject] = []
    pending: list[JsonObject] = []
    for row in rows:
        bucket = conclusion_bucket(row.get("state"))
        state = bucket_state(bucket)
        counts[bucket] += 1
        states.add(state)
        if state == "passing":
            continue
        entry = {key: row.get(key) for key in ("name", "workflow", "link")} | {"bucket": bucket}
        (failing if state == "failing" else pending).append(entry)
    return {"state": summarize_states(states), "counts": counts, "failing": failing, "pending": pending}


def summarize_threads(threads: list[JsonObject], pr_author: str | None) -> JsonObject:
    ai_threads: list[JsonObject] = []
    counts = {"human_threads": 0, "answered_threads": 0}
    for thread in threads:
        kind, entry = classify_thread(thread, pr_author)
        if entry is not None:
            ai_threads.append(entry)
        elif kind in ("human", "answered"):
            counts[f"{kind}_threads"] += 1
    return {"ai_threads": ai_threads, **counts}


def snapshot() -> JsonObject:
    pr = pull_request()
    local = local_state(pr["head_oid"])
    base = base_state(pr["base"])
    checks = checks_state()
    repo = f"{pr['owner']}/{pr['name']}"
    threads = read_review_threads(repo, pr["number"], host=pr["host"], timeout=LOCAL_TIMEOUT, error=ShapeError)
    review = summarize_threads(threads, pr["author"])
    needs = {
        "rebase": base["behind"] > 0,
        "ci": checks["state"] in ("failing", "pending"),
        "ai_feedback": bool(review["ai_threads"]),
    }
    public = ("number", "url", "state", "draft", "base", "head", "head_oid", "author")
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "ok",
        "pr": {key: value for key, value in pr.items() if key in public},
        "local": local,
        "base": base,
        "checks": checks,
        "review": review,
        "needs": needs,
        "in_shape": not any(needs.values()),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.parse_args(argv)
    try:
        document, code = snapshot(), 0
    except ShapeError as error:
        document, code = {"schema_version": SCHEMA_VERSION, "status": "error", "message": str(error)}, 1
    print(json.dumps(document, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.exit(main())
