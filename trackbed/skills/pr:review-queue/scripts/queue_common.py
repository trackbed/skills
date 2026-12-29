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
    bool_value,
    int_value,
    list_value,
    object_list_value,
    object_value,
    string_value,
)
from pr_checks import CheckState as CheckState  # noqa: E402
from pr_checks import (  # noqa: E402
    CiCheckResult,
    Run,
    conclusion_state,
    pr_rollup,
    replaced_runs,
    rollup_check_state,
    summarize_states,
)

NETWORK_TIMEOUT = 120
SLUG_PATTERN = r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"
SLUG_RE = re.compile(SLUG_PATTERN)
SINCE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(T[0-9]{2}:[0-9]{2}(:[0-9]{2})?(Z|[+-][0-9]{2}:[0-9]{2})?)?")


class QueueError(Exception):
    """GitHub could not be read; the message says why."""


class RunLookupError(Exception):
    """The workflow runs of a head commit could not be listed; the message says why."""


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


def child(node: Mapping[str, object], field: str) -> JsonObject:
    """An object field, empty when GitHub returns null for it."""
    return object_value(node.get(field) or {}, field)


class SearchResults(NamedTuple):
    prs: list[JsonObject]
    total: int
    problem: str | None  # why GitHub's answer left results out of `prs`, apart from the limit


def search(
    query: str, fragment: str, *, page_size: int, limit: int, variables: dict[str, str] | None = None
) -> SearchResults:
    """Page through a Pull Request search using the caller's fragment named PR, until `limit` results are read."""
    declared = "".join(f", ${name}: String!" for name in variables or {})
    document = f"""query($q: String!, $after: String{declared}) {{
  search(query: $q, type: ISSUE, first: {page_size}, after: $after) {{
    issueCount pageInfo {{ hasNextPage endCursor }}
    nodes {{ ...PR }}
  }}
}}
{fragment}"""
    fields = {"q": query, **(variables or {})}
    what = f"the search `{query}`"
    prs: list[JsonObject] = []
    problem: str | None = None
    cursors: set[str] = set()
    while True:
        try:
            page = object_value(graphql(document, what, **fields)["search"], "search")
            rows = list_value(page["nodes"], "nodes")
            info = object_value(page["pageInfo"], "pageInfo")
            total = int_value(page["issueCount"], "issueCount")
            more = bool_value(info["hasNextPage"], "hasNextPage")
            readable = [row for row in rows if isinstance(row, dict) and row.get("url")]
            prs.extend(readable)
            if len(readable) < len(rows):
                problem = "GitHub returned an unreadable Pull Request (missing row or url)"
            if not more or len(prs) >= limit:
                break
            after = info["endCursor"]
            if after in (None, ""):
                problem = "missing continuation cursor"
                break
            cursor = string_value(after, "endCursor")
        except (KeyError, JsonShapeError) as error:
            raise QueueError(f"could not parse {what}") from error
        if cursor in cursors:
            problem = "repeated continuation cursor"
            break
        cursors.add(cursor)
        fields["after"] = cursor
    return SearchResults(prs, total, problem and f"could not read all results for {what}: {problem}")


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
    run_id = child(child(check, "checkSuite"), "workflowRun").get("databaseId")
    return None if run_id is None else int_value(run_id, "workflowRun.databaseId")


def stack_parent(pr: Mapping[str, object], slug: str, default_branch: str | None) -> JsonObject | None:
    """The open Pull Request in the same repository whose head branch is this one's base.

    A base that is the default branch or that branch protection or a ruleset covers is a long-lived branch, such as
    develop under a release Pull Request, not a stack.
    """
    if pr.get("baseRefName") == default_branch:
        return None
    base = child(pr, "baseRef")
    if base.get("refUpdateRule") is not None or child(base, "rules").get("totalCount"):
        return None
    candidates = child(base, "associatedPullRequests").get("nodes")
    for row in list_value([] if candidates is None else candidates, "associatedPullRequests.nodes"):
        candidate = as_object(row)
        if child(candidate, "headRepository").get("nameWithOwner") == slug:
            return candidate
    return None


def read_rollup(pr: Mapping[str, object], slug: str) -> JsonObject:
    """The head commit's check rollup, or an empty object without checks."""
    try:
        return pr_rollup(dict(pr))
    except JsonShapeError as error:
        raise QueueError(f"could not parse the check rollup of {slug}#{pr.get('number')}: {error}") from error


def superseded_runs(pr: Mapping[str, object], slug: str) -> set[int] | None:
    """The workflow run IDs that a newer run replaced, or None when the rollup is green and needs no lookup."""
    if read_rollup(pr, slug).get("state") in (None, "SUCCESS"):
        return None
    sha = pr.get("headRefOid")
    if not isinstance(sha, str):
        raise QueueError(f"could not parse the head SHA of {slug}#{pr.get('number')}")
    try:
        data = gh_json("api", f"repos/{slug}/actions/runs?head_sha={sha}&per_page=100", what="workflow runs")
        runs: list[Run] = []
        for row in object_list_value(object_value(data, "workflow runs")["workflow_runs"], "workflow_runs"):
            workflow_id = int_value(row.get("workflow_id"), "workflow run workflow_id")
            event = string_value(row.get("event"), "workflow run event")
            conclusion = row.get("conclusion")
            skipped = conclusion is not None and string_value(conclusion, "workflow run conclusion") == "skipped"
            runs.append(Run(int_value(row.get("id"), "workflow run id"), (workflow_id, event), skipped))
    except (QueueError, KeyError, JsonShapeError) as error:
        raise RunLookupError(f"cannot list workflow runs for {slug}@{sha} ({error})") from error
    return {run.id for run in replaced_runs(runs)}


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
    pr: Mapping[str, object],
    slug: str,
    replaced: Collection[int],
    warnings: list[str],
    *,
    cancelled_is_failure: bool,
) -> CiRollup:
    """Classify the head checks after filtering superseded runs, then account for checks GitHub did not return."""
    rollup = read_rollup(pr, slug)
    checks: dict[CiCheckResult, list[CheckNode]] = {"failing": [], "pending": [], "cancelled": [], "passing": []}
    superseded = 0
    try:
        contexts = child(rollup, "contexts")
        nodes = contexts.get("nodes")
        rows = list_value([] if nodes is None else nodes, "contexts.nodes")
        total = contexts.get("totalCount")
        unread = 0 if total is None else max(0, int_value(total, "contexts.totalCount") - len(rows))
        described = [cast(CheckNode, row) for row in rows if isinstance(row, dict)]
        for check in described:
            if replaced and workflow_run_id(check) in replaced:
                superseded += 1
            else:
                checks[rollup_check_state(check, cancelled_is_failure=cancelled_is_failure)].append(check)
    except JsonShapeError as error:
        raise QueueError(f"could not parse the check rollup of {slug}#{pr.get('number')}: {error}") from error
    unreadable = len(rows) - len(described)
    if unread:
        warnings.append(f"only the first {len(rows)} of {total} checks read for {slug}#{pr.get('number')}")
    if unreadable:
        warnings.append(f"could not read {unreadable} of {len(rows)} checks for {slug}#{pr.get('number')}")
    states = {result for result, entries in checks.items() if entries}
    reported = conclusion_state(rollup.get("state"), cancelled_is_failure=cancelled_is_failure)
    # Only the aggregate covers a check that GitHub did not describe, so trust it over the checks that were read. It
    # can still count a superseded failure, but a false red is safer than hiding a real one.
    if unread or unreadable:
        states.add(reported)
    return CiRollup(
        summarize_states(states),
        reported == "failing",
        checks["failing"],
        checks["pending"],
        checks["cancelled"],
        superseded,
        unread,
    )
