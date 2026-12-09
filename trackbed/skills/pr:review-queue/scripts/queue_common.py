"""GitHub search and CI rollup shared by the reviewer and author queues."""

from __future__ import annotations

import re
import sys
from collections.abc import Collection
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

PLUGIN_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(PLUGIN_SCRIPTS / "lib"))
import review_process  # noqa: E402
from json_values import JsonObject, JsonShapeError, list_value, object_list_value, object_value  # noqa: E402
from pr_checks import (  # noqa: E402
    CheckResult,
    conclusion_state,
    pr_rollup,
    rollup_check_state,
    summarize_states,
)
from pr_checks import CheckState as CheckState  # noqa: E402

Json = dict[str, Any]

NETWORK_TIMEOUT = 120
SLUG_PATTERN = r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"
SLUG_RE = re.compile(SLUG_PATTERN)
SINCE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(T[0-9]{2}:[0-9]{2}(:[0-9]{2})?(Z|[+-][0-9]{2}:[0-9]{2})?)?")


class QueueError(Exception):
    """GitHub could not be read; the message says why."""


class UsageError(Exception):
    """The invocation cannot run; exit 2."""


gh_json = partial(review_process.gh_json, error=QueueError, timeout=NETWORK_TIMEOUT)


def graphql(query: str, what: str, **fields: str | int) -> Json:
    argv = ["api", "graphql", "-f", f"query={query}"]
    for key, value in fields.items():
        argv += ["-F" if isinstance(value, int) else "-f", f"{key}={value}"]
    data = gh_json(*argv, what=what)
    if not isinstance(data, dict) or not isinstance(data.get("data"), dict):
        raise QueueError(f"could not parse {what}")
    result: Json = data["data"]
    return result


def search(
    query: str,
    fragment: str,
    warnings: list[str],
    *,
    page_size: int,
    limit: int,
    reviewer: str | None = None,
) -> list[Json]:
    """Page through a Pull Request search using the caller's fragment named PR."""
    reviewer_var = ", $me: String!" if reviewer is not None else ""
    document = f"""query($q: String!, $after: String{reviewer_var}) {{
  search(query: $q, type: ISSUE, first: {page_size}, after: $after) {{
    issueCount pageInfo {{ hasNextPage endCursor }}
    nodes {{ ...PR }}
  }}
}}
{fragment}"""
    nodes: list[Json] = []
    fields = {"q": query}
    if reviewer is not None:
        fields["me"] = reviewer
    what = f"the search `{query}`"
    pages_read = 0
    cursors: set[str] = set()
    while True:
        try:
            page = graphql(document, what, **fields)["search"]
            pages_read += 1
            rows = page["nodes"]
            info = page["pageInfo"]
            count = page["issueCount"]
            more = info["hasNextPage"]
            if not isinstance(rows, list) or not isinstance(more, bool) or not isinstance(count, int):
                raise QueueError(f"could not parse {what}")
            prs = [node for node in rows if isinstance(node, dict) and node.get("url")]
            if reviewer is not None and len(prs) != len(rows):
                raise QueueError(f"could not read {what}: GitHub returned an unreadable Pull Request")
            nodes.extend(prs)
            if reviewer is not None and pages_read == 1 and count > limit:
                warnings.append(f"only the first {limit} of {count} results for: {query}")
            if not more:
                break
            # Count pages for reviewer mode and usable results for author mode.
            if reviewer is None and len(nodes) >= limit:
                break
            if reviewer is not None and pages_read * page_size >= limit:
                break
            after = info["endCursor"] if reviewer is None else info.get("endCursor")
            if reviewer is None and not after:
                break
            if not isinstance(after, str) or not after:
                raise QueueError(f"could not parse {what}: missing continuation cursor")
            if reviewer is None:
                if after in cursors:
                    warnings.append(f"could not read all results for {what}: repeated continuation cursor")
                    break
                cursors.add(after)
            fields["after"] = after
        except (KeyError, TypeError) as error:
            raise QueueError(f"could not parse {what}") from error
    if reviewer is None and count > len(nodes):
        warnings.append(f"only the first {len(nodes)} of {count} results read for: {query}")
    return nodes


def current_repository() -> tuple[str | None, str]:
    """The current directory's GitHub repository, or None and gh's reason."""
    result = review_process.run(
        ["gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"], NETWORK_TIMEOUT
    )
    slug = result.stdout.decode("utf-8", "replace").strip()
    if result.returncode != 0:
        return None, review_process.tail(result.stderr) or f"gh exited {result.returncode}"
    if not SLUG_RE.fullmatch(slug):
        return None, "gh did not return an OWNER/NAME repository"
    return slug, ""


def github_login() -> str:
    user = gh_json("api", "user", what="the GitHub login")
    if not isinstance(user, dict) or not isinstance(user.get("login"), str) or not user["login"]:
        raise QueueError("could not parse the GitHub login")
    login: str = user["login"]
    return login


def check_name(check: Json) -> str | None:
    name: str | None = check.get("name")
    return name if name is not None else check.get("context")


def workflow_run_id(check: Json) -> int | None:
    run_id: int | None = ((check.get("checkSuite") or {}).get("workflowRun") or {}).get("databaseId")
    return run_id


def read_rollup(pr: Json, slug: str) -> JsonObject:
    try:
        return pr_rollup(pr)
    except JsonShapeError as error:
        raise QueueError(f"could not parse the check rollup of {slug}#{pr['number']}: {error}") from error


def superseded_runs(pr: Json, slug: str, warnings: list[str], *, reviewer: bool = False) -> set[int] | None:
    """Return the older run IDs to discard, or None when no lookup succeeded."""
    if read_rollup(pr, slug).get("state") in (None, "SUCCESS"):
        return None
    # A newer run replaces older runs of the same workflow and event unless it was skipped.
    sha = pr["headRefOid"]
    try:
        data = gh_json("api", f"repos/{slug}/actions/runs?head_sha={sha}&per_page=100", what="workflow runs")
        rows = object_value(data, "workflow runs")["workflow_runs"]
        runs: list[Json] = (
            object_list_value(rows, "workflow_runs")
            if reviewer
            else [row for row in list_value(rows, "workflow_runs") if isinstance(row, dict)]
        )
        newest: dict[tuple[int, str], int] = {}
        for row in runs:
            group = (row["workflow_id"], row["event"])
            if row.get("conclusion") != "skipped":
                newest[group] = max(row["id"], newest.get(group, row["id"]))
        return {row["id"] for row in runs if row["id"] < newest.get((row["workflow_id"], row["event"]), row["id"])}
    except (QueueError, KeyError, TypeError, JsonShapeError) as error:
        consequence = "" if reviewer else "; superseded checks still count"
        warnings.append(f"cannot list workflow runs for {slug}@{sha} ({error}){consequence}")
        return None


class CiRollup(NamedTuple):
    state: CheckState
    reported_failure: bool
    failing: list[Json]
    running: list[Json]
    cancelled: list[Json]
    superseded: int
    unread: int


def read_ci(
    node: Json, slug: str, replaced: Collection[int], warnings: list[str], *, reviewer: bool = False
) -> CiRollup:
    """Classify the head checks after filtering superseded runs, then account for unread checks."""
    rollup = read_rollup(node, slug)
    try:
        contexts = object_value(rollup.get("contexts") or {}, "contexts")
        raw_nodes = contexts.get("nodes") or []
        unclassified_nodes = reviewer and isinstance(raw_nodes, dict)
        if reviewer and isinstance(raw_nodes, dict):
            rows = list(raw_nodes.values())
        elif not reviewer and isinstance(raw_nodes, (dict, str)):
            rows = []
        else:
            rows = list_value(raw_nodes, "contexts.nodes")
    except JsonShapeError as error:
        raise QueueError(f"could not parse the check rollup of {slug}#{node['number']}: {error}") from error
    every = [check for check in rows if isinstance(check, dict)]
    # Reviewer snapshots count null page entries as read even though they have no check details.
    rows_read = len(rows) if reviewer else len(every)
    total = contexts.get("totalCount")
    unread = 0
    if total is not None and (reviewer or total != 0):
        if not isinstance(total, int):
            raise QueueError(f"could not parse the check count of {slug}#{node['number']}")
        unread = total - rows_read
        warning_limit = 100 if reviewer else rows_read
        if total > warning_limit:
            warnings.append(f"only the first {warning_limit} of {total} checks read for {slug}#{node['number']}")
    state = rollup.get("state")
    checks: dict[CheckResult, list[Json]] = {"failing": [], "pending": [], "cancelled": [], "passing": []}
    for check in every:
        if workflow_run_id(check) not in replaced:
            # The shell annotator classified only list-shaped check nodes.
            result = "passing" if unclassified_nodes else rollup_check_state(check, cancelled_is_failure=not reviewer)
            checks[result].append(check)
    states = {result for result, entries in checks.items() if entries}
    if reviewer and rows_read > len(every):
        states.add("passing")
    reported = conclusion_state(state, cancelled_is_failure=not reviewer)
    # The aggregate can report a failure or pending check outside the first page.
    if unread > 0 and reported in ("failing", "pending"):
        states.add(reported)
    return CiRollup(
        summarize_states(states),
        reported == "failing",
        checks["failing"],
        checks["pending"],
        checks["cancelled"],
        len(every) - sum(map(len, checks.values())),
        unread,
    )
