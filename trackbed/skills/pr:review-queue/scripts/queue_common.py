"""GitHub search and CI rollup shared by the reviewer and author queues."""

from __future__ import annotations

import re
import sys
from collections.abc import Collection, Mapping
from functools import partial
from pathlib import Path
from typing import NamedTuple, TypedDict, cast

PLUGIN_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(PLUGIN_SCRIPTS / "lib"))
import review_process  # noqa: E402
from json_values import (  # noqa: E402
    JsonObject,
    JsonShapeError,
    as_object,
    list_value,
    object_list_value,
    object_value,
)
from pr_checks import CheckState as CheckState  # noqa: E402
from pr_checks import (  # noqa: E402
    CiCheckResult,
    conclusion_state,
    pr_rollup,
    rollup_check_state,
    summarize_states,
)

NETWORK_TIMEOUT = 120
SLUG_PATTERN = r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"
SLUG_RE = re.compile(SLUG_PATTERN)
SINCE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(T[0-9]{2}:[0-9]{2}(:[0-9]{2})?(Z|[+-][0-9]{2}:[0-9]{2})?)?")


class QueueError(Exception):
    """GitHub could not be read; the message says why."""


class UsageError(Exception):
    """The invocation cannot run; exit 2."""


class CheckNode(TypedDict, total=False):
    """A head check: a CheckRun has a `name` and a `conclusion`, and a StatusContext a `context` and a `state`."""

    name: str | None
    context: str | None
    status: str
    conclusion: str | None
    state: str
    startedAt: str | None
    createdAt: str | None
    checkSuite: object


gh_json = partial(review_process.gh_json, error=QueueError, timeout=NETWORK_TIMEOUT)


def graphql(query: str, what: str, **fields: str | int) -> JsonObject:
    """The response's `data` object; raise QueueError naming `what` when GitHub returns none."""
    argv = ["api", "graphql", "-f", f"query={query}"]
    for key, value in fields.items():
        argv += ["-F" if isinstance(value, int) else "-f", f"{key}={value}"]
    data = as_object(gh_json(*argv, what=what)).get("data")
    if not isinstance(data, dict):
        raise QueueError(f"could not parse {what}")
    return data


def search(
    query: str,
    fragment: str,
    warnings: list[str],
    *,
    page_size: int,
    limit: int,
    reviewer: str | None = None,
) -> list[JsonObject]:
    """Page through a Pull Request search using the caller's fragment named PR."""
    reviewer_var = ", $me: String!" if reviewer is not None else ""
    document = f"""query($q: String!, $after: String{reviewer_var}) {{
  search(query: $q, type: ISSUE, first: {page_size}, after: $after) {{
    issueCount pageInfo {{ hasNextPage endCursor }}
    nodes {{ ...PR }}
  }}
}}
{fragment}"""
    nodes: list[JsonObject] = []
    fields = {"q": query}
    if reviewer is not None:
        fields["me"] = reviewer
    what = f"the search `{query}`"
    pages_read = 0
    cursors: set[str] = set()
    while True:
        try:
            page = object_value(graphql(document, what, **fields)["search"], "search")
            pages_read += 1
            rows = list_value(page["nodes"], "nodes")
            info = object_value(page["pageInfo"], "pageInfo")
            count = page["issueCount"]
            more = info["hasNextPage"]
            if not isinstance(more, bool) or not isinstance(count, int):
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
            if reviewer is None and after in (None, ""):
                break
            if not isinstance(after, str) or not after:
                raise QueueError(f"could not parse {what}: missing continuation cursor")
            if reviewer is None:
                if after in cursors:
                    warnings.append(f"could not read all results for {what}: repeated continuation cursor")
                    break
                cursors.add(after)
            fields["after"] = after
        except (KeyError, JsonShapeError) as error:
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
    """The signed-in user's login, or QueueError when gh cannot read it."""
    user = gh_json("api", "user", what="the GitHub login")
    if not isinstance(user, dict) or not isinstance(user.get("login"), str) or not user["login"]:
        raise QueueError("could not parse the GitHub login")
    login: str = user["login"]
    return login


def check_name(check: CheckNode) -> str | None:
    name = check.get("name")
    return name if name is not None else check.get("context")


def workflow_run_id(check: CheckNode) -> int | None:
    """The check's Actions run ID, or None outside Actions; raise JsonShapeError for a malformed one."""
    suite = object_value(check.get("checkSuite") or {}, "checkSuite")
    run = object_value(suite.get("workflowRun") or {}, "workflowRun")
    run_id = run.get("databaseId")
    if run_id is not None and not isinstance(run_id, int):
        raise JsonShapeError("workflowRun.databaseId is not an integer")
    return run_id


def read_rollup(pr: Mapping[str, object], slug: str) -> JsonObject:
    """The head commit's check rollup, or an empty object without checks."""
    try:
        return pr_rollup(dict(pr))
    except JsonShapeError as error:
        raise QueueError(f"could not parse the check rollup of {slug}#{pr['number']}: {error}") from error


def superseded_runs(
    pr: Mapping[str, object], slug: str, warnings: list[str], *, reviewer: bool = False
) -> set[int] | None:
    """Return the older run IDs to discard, or None when no lookup succeeded."""
    if read_rollup(pr, slug).get("state") in (None, "SUCCESS"):
        return None
    # A newer run replaces older runs of the same workflow and event unless it was skipped.
    sha = pr.get("headRefOid")
    if not isinstance(sha, str):
        raise QueueError(f"could not parse the head SHA of {slug}#{pr['number']}")
    try:
        data = gh_json("api", f"repos/{slug}/actions/runs?head_sha={sha}&per_page=100", what="workflow runs")
        rows = object_value(data, "workflow runs")["workflow_runs"]
        runs = (
            object_list_value(rows, "workflow_runs")
            if reviewer
            else [row for row in list_value(rows, "workflow_runs") if isinstance(row, dict)]
        )
        newest: dict[tuple[int, str], int] = {}
        run_ids: list[tuple[int, tuple[int, str]]] = []
        for row in runs:
            run_id, workflow_id, event = row.get("id"), row.get("workflow_id"), row.get("event")
            if not isinstance(run_id, int) or not isinstance(workflow_id, int) or not isinstance(event, str):
                raise JsonShapeError("workflow run has an invalid id, workflow_id, or event")
            conclusion = row.get("conclusion")
            if conclusion is not None and not isinstance(conclusion, str):
                raise JsonShapeError("workflow run conclusion is not a string or null")
            group = (workflow_id, event)
            run_ids.append((run_id, group))
            if conclusion != "skipped":
                newest[group] = max(run_id, newest.get(group, run_id))
        return {run_id for run_id, group in run_ids if run_id < newest.get(group, run_id)}
    except (QueueError, KeyError, JsonShapeError) as error:
        consequence = "" if reviewer else "; superseded checks still count"
        warnings.append(f"cannot list workflow runs for {slug}@{sha} ({error}){consequence}")
        return None


class CiRollup(NamedTuple):
    """The checks that count, by result.

    `reported_failure` is GitHub's own aggregate, which can fail on a check beyond the first page. `superseded` counts
    the discarded checks of replaced runs, and `unread` the checks beyond that page.
    """

    state: CheckState
    reported_failure: bool
    failing: list[CheckNode]
    running: list[CheckNode]
    cancelled: list[CheckNode]
    superseded: int
    unread: int


def read_ci(
    node: Mapping[str, object], slug: str, replaced: Collection[int], warnings: list[str], *, reviewer: bool = False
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
    every = [cast(CheckNode, check) for check in rows if isinstance(check, dict)]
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
    checks: dict[CiCheckResult, list[CheckNode]] = {"failing": [], "pending": [], "cancelled": [], "passing": []}
    for check in every:
        if replaced:
            try:
                if workflow_run_id(check) in replaced:
                    continue
            except JsonShapeError as error:
                raise QueueError(
                    f"could not parse workflow run metadata of {slug}#{node['number']}: {error}"
                ) from error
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
