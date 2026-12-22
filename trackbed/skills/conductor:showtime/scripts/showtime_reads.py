"""What trackbed:conductor:showtime reads: Conductor's records, GitHub, and Git.

Nothing here writes to GitHub or changes a branch, an index, or a working tree. The only Git state these
functions update is the remote-tracking ref of the default branch and `FETCH_HEAD`. Every `gh pr` call
names the repository, because `gh` searches by the remote's name and finds nothing when the repository was
renamed after the clone.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import TypedDict
from urllib.parse import quote

PLUGIN_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(PLUGIN_SCRIPTS / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import review_process  # noqa: E402
import risk_classification  # noqa: E402
import showtime_records as shapes  # noqa: E402
import showtime_rules as rules  # noqa: E402
from json_values import (  # noqa: E402
    JsonObject,
    JsonShapeError,
    as_list,
    as_object,
    as_str,
    list_value,
    object_list_value,
    object_value,
)
from pr_checks import PR_URL_RE, conclusion_state, read_checks, summarize_states  # noqa: E402
from review_process import run as run  # noqa: E402  # re-exported for showtime.py
from review_process import tail as tail  # noqa: E402  # re-exported for showtime.py
from review_threads import THREAD_PAGE_FRAGMENT, read_review_threads  # noqa: E402

LOCAL_TIMEOUT = 60
NETWORK_TIMEOUT = 120
MAX_PULL_REQUESTS = 100
MAX_BRANCH_PULL_REQUESTS = 30
RISK_SCRIPT = PLUGIN_SCRIPTS / "risk-signals.py"
REPO_FIELDS = "nameWithOwner,url,defaultBranchRef,squashMergeAllowed,mergeCommitAllowed,rebaseMergeAllowed"
OPEN_FIELDS = (
    "number,title,url,body,headRefName,headRefOid,headRepository,baseRefName,isDraft,mergeable,mergeStateStatus"
)
PAST_FIELDS = "number,url,state,headRefOid,headRefName,headRepository"
MERGE_METHODS = (
    ("squash", "squashMergeAllowed"),
    ("merge", "mergeCommitAllowed"),
    ("rebase", "rebaseMergeAllowed"),
)
OID_RE = review_process.object_id_pattern()
REMOTE_RE = re.compile(
    r"(?:(?:https?|ssh|git)://(?:[^/@]+@)?|[^/@]+@)(?P<host>[\w.-]+)"
    r"(?::\d+/|[:/])(?P<repo>[\w.-]+/[\w.-]+?)(?:\.git)?/?"
)
DETAILS_QUERY = (
    """
query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewDecision
      author { login }
      comments(last: 100) { nodes { createdAt isMinimized author { login __typename } } }
      reviews(last: 100) { nodes { submittedAt state body author { login __typename } } }
      reviewThreads(first: 100) { ...ReviewThreadPage }
    }
  }
}
"""
    + THREAD_PAGE_FRAGMENT
)


class ShowtimeError(Exception):
    """A read failed or an input was invalid; the message says which."""


def git(*args: str) -> str:
    return review_process.git(*args, error=ShowtimeError, timeout=LOCAL_TIMEOUT)


def gh(*args: str, what: str, verb: str = "read") -> object:
    return review_process.gh_json(*args, what=what, error=ShowtimeError, timeout=NETWORK_TIMEOUT, verb=verb)


def read_json(path: Path) -> object:
    """The file's JSON, or None when it is missing or unreadable."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def records(document: JsonObject, key: str, required: Sequence[str]) -> list[JsonObject]:
    """A list of objects from the Conductor file, each holding the named non-empty strings."""
    try:
        rows = object_list_value(document.get(key), key)
    except JsonShapeError as error:
        raise ShowtimeError(f"`{key}` in the Conductor file must be a list of objects") from error
    for item in rows:
        for field in required:
            if not isinstance(item.get(field), str) or not item[field]:
                raise ShowtimeError(f"an entry of `{key}` in the Conductor file has no `{field}`")
    return rows


class Repository(TypedDict):
    """The origin repository; `selector` is the `host/owner/name` form `gh --repo` takes."""

    name_with_owner: str
    host: str
    selector: str
    default_branch: str
    merge_method: str | None


class GatedRepository(Repository):
    """The repository with the check names its rulesets and branch protection require."""

    required_checks: list[str]


class ConductorRecords(TypedDict):
    """The records the caller copied from Conductor's tools; `sections` is None when the caller sent none."""

    workspaces: list[shapes.ConductorWorkspace]
    sessions: list[shapes.ConductorSession]
    sections: list[shapes.ConductorSection] | None
    self_workspace: object


def load_conductor(path: Path) -> ConductorRecords:
    """The workspaces, chats, and sections the caller copied from Conductor's tools."""
    document = read_json(path)
    if not isinstance(document, dict):
        raise ShowtimeError(f"could not read the Conductor file `{path}` as a JSON object")
    sections: list[shapes.ConductorSection] | None = None
    if document.get("sections") is not None:
        sections = [
            {"id": as_str(row["id"]), "name": as_str(row["name"]), "kind": as_str(row["kind"])}
            for row in records(document, "sections", ("id", "name", "kind"))
        ]
    own = as_object(document.get("self")).get("workspaceId")
    return {
        "workspaces": [
            {
                "id": as_str(row["id"]),
                "name": as_str(row["name"]),
                "state": as_str(row["state"]),
                "path": row.get("path"),
                "branch": row.get("branch"),
                "failure_reason": row.get("failureReason"),
                "app_url": row.get("appUrl"),
                "section_id": row.get("sectionId"),
            }
            for row in records(document, "workspaces", ("id", "name", "state"))
        ],
        "sessions": [
            {
                "id": as_str(row["id"]),
                "workspace_id": as_str(row["workspaceId"]),
                "agent": as_str(row["agent"]),
                "state": as_str(row["state"]),
                "archived": bool(row.get("archived")),
                "last_message_at": row.get("lastMessageAt") or row.get("createdAt"),
                "app_url": row.get("appUrl"),
            }
            for row in records(document, "sessions", ("id", "workspaceId", "agent", "state"))
        ],
        "sections": sections,
        "self_workspace": own or os.environ.get("CONDUCTOR_WORKSPACE_ID"),
    }


def minutes_since(stamp: object, now: datetime) -> int:
    """Whole minutes since an ISO time; an unreadable time counts as just now, so nothing is sent on a guess."""
    try:
        then = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return 0
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)
    return max(0, int((now - then).total_seconds() // 60))


def chats_by_workspace(sessions: list[shapes.ConductorSession], now: datetime) -> dict[str, list[shapes.ChatFacts]]:
    grouped: dict[str, list[shapes.ChatFacts]] = {}
    for session in sessions:
        if session["archived"]:
            continue
        chat: shapes.ChatFacts = {
            "id": session["id"],
            "agent": session["agent"],
            "state": session["state"],
            "last_message_at": session["last_message_at"],
            "idle_minutes": minutes_since(session["last_message_at"], now),
            "app_url": session["app_url"],
        }
        grouped.setdefault(session["workspace_id"], []).append(chat)
    return grouped


def repository() -> Repository:
    # Resolve the repository from the same remote used for base and PR ref fetches.
    origin = REMOTE_RE.fullmatch(git("remote", "get-url", "origin").strip())
    if origin is None:
        raise ShowtimeError("origin does not name a GitHub repository")
    selector = f"{origin['host']}/{origin['repo']}"
    data = as_object(gh("repo", "view", selector, "--json", REPO_FIELDS, what="the origin repository"))
    name = as_str(data.get("nameWithOwner"))
    url = REMOTE_RE.fullmatch(str(data.get("url")))
    default = as_str(as_object(data.get("defaultBranchRef")).get("name"))
    if url is None or name != url["repo"] or not review_process.valid_branch(default, timeout=LOCAL_TIMEOUT):
        raise ShowtimeError("could not parse the repository")
    method = next((flag for flag, key in MERGE_METHODS if data.get(key)), None)
    return {
        "name_with_owner": name,
        "host": url["host"],
        "selector": f"{url['host']}/{name}",
        "default_branch": default,
        "merge_method": method,
    }


def required_check_names(repo: Repository) -> list[str]:
    """The check names that branch rulesets and classic branch protection require on the default branch.

    `gh pr checks --required` lists only the required checks that have reported, so a required check that
    never started would read as no requirement at all. Every name read here gates a merge and counts as
    pending until it reports. Reading classic protection needs admin access; without it GitHub itself enforces
    that protection on the merge, so a refused read adds no names.
    """
    host, name = repo["host"], repo["name_with_owner"]
    branch = quote(repo["default_branch"], safe="")
    names: set[str] = set()
    rules_read = gh(
        "api",
        "--hostname",
        host,
        f"repos/{name}/rules/branches/{branch}?per_page=100",
        what="the default branch's rules",
    )
    rules_label = "could not parse the default branch's rules"
    for rule in as_list(rules_read):
        if isinstance(rule, dict) and rule.get("type") == "required_status_checks":
            parameters = object_value(rule.get("parameters") or {}, f"{rules_label}: parameters")
            required = list_value(
                parameters.get("required_status_checks") or [], f"{rules_label}: required_status_checks"
            )
            for check in required:
                context = as_object(check).get("context")
                if isinstance(context, str):
                    names.add(context)
    classic = run(
        ["gh", "api", "--hostname", host, f"repos/{name}/branches/{branch}/protection/required_status_checks"],
        NETWORK_TIMEOUT,
    )
    if classic.returncode != 0:
        reason = tail(classic.stderr)
        if "HTTP 404" in reason or "HTTP 403" in reason:
            return sorted(names)
        raise ShowtimeError(f"could not read the default branch's protection: {reason or 'gh failed'}")
    protection_label = "could not parse the default branch's protection"
    try:
        data: object = json.loads(classic.stdout or b"null")
    except ValueError as error:
        raise ShowtimeError(protection_label) from error
    protection = as_object(data)
    contexts = protection.get("contexts")
    checks = protection.get("checks")
    contexts = [] if contexts is None else list_value(contexts, f"{protection_label}: contexts")
    checks = [] if checks is None else list_value(checks, f"{protection_label}: checks")
    names.update(context for context in contexts if isinstance(context, str))
    names.update(context for check in checks if isinstance(context := as_object(check).get("context"), str))
    return sorted(names)


def fetch_base(default_branch: str) -> str:
    """Fetch the default branch and return its remote-tracking ref."""
    ref = f"refs/remotes/origin/{default_branch}"
    refspec = f"+refs/heads/{default_branch}:{ref}"
    fetched = run(["git", "fetch", "--quiet", "--no-tags", "origin", refspec], NETWORK_TIMEOUT)
    if fetched.returncode != 0:
        raise ShowtimeError(
            f"could not fetch `{default_branch}` from origin: {tail(fetched.stderr) or 'git fetch failed'}"
        )
    return ref


def open_pull_requests(name: str) -> list[shapes.OpenPullRequest]:
    """The caller's open Pull Requests in the named repository."""
    rows = gh(
        *("pr", "list", "--repo", name, "--author", "@me", "--state", "open"),
        *("--limit", str(MAX_PULL_REQUESTS), "--json", OPEN_FIELDS),
        what="your open Pull Requests",
    )
    found: list[shapes.OpenPullRequest] = []
    for value in as_list(rows):
        row = as_object(value)
        number, head_oid = row.get("number"), str(row.get("headRefOid"))
        url = PR_URL_RE.fullmatch(str(row.get("url")))
        if url is None or not isinstance(number, int) or not OID_RE.fullmatch(head_oid):
            raise ShowtimeError("could not parse your open Pull Requests")
        found.append(
            {
                "number": number,
                "title": str(row.get("title") or ""),
                "url": url.string,
                "body": str(row.get("body") or ""),
                "head_branch": str(row.get("headRefName") or ""),
                "head_repository": head_repository(row),
                "head_oid": head_oid,
                "base": str(row.get("baseRefName") or ""),
                "draft": bool(row.get("isDraft")),
                "mergeable": str(row.get("mergeable") or "UNKNOWN"),
                "merge_state": str(row.get("mergeStateStatus") or "UNKNOWN"),
                "host": url["host"],
            }
        )
    return found


def head_repository(row: JsonObject) -> str | None:
    name = as_object(row.get("headRepository")).get("nameWithOwner")
    return name.casefold() if isinstance(name, str) else None


def past_pull_requests(name: str) -> dict[tuple[str, str, str], shapes.PastPullRequest]:
    """The caller's newest merged and closed Pull Requests, keyed by their full head identity."""
    found: dict[tuple[str, str, str], shapes.PastPullRequest] = {}
    for state in ("merged", "closed"):
        rows = gh(
            *("pr", "list", "--repo", name, "--author", "@me", "--state", state),
            *("--limit", str(MAX_PULL_REQUESTS), "--json", PAST_FIELDS),
            what=f"your {state} Pull Requests",
        )
        for row in as_list(rows):
            if not isinstance(row, dict):
                continue
            repository, branch, head = head_repository(row), row.get("headRefName"), row.get("headRefOid")
            if repository and isinstance(branch, str) and isinstance(head, str):
                found.setdefault((repository, branch, head), past_pull_request(row, head))
    return found


def past_pull_request(row: JsonObject, head: str) -> shapes.PastPullRequest:
    return {"number": row.get("number"), "url": row.get("url"), "state": row.get("state"), "head_oid": head}


def branch_pull_requests(name: str, branch: str, repository: str) -> list[shapes.PastPullRequest]:
    """The caller's merged and closed Pull Requests from one branch of the repository, merged ones first.

    The newest-first lists in `past_pull_requests` stop at a limit, so a workspace about to be sent the
    creation command is looked up by its branch too: a Pull Request that fell out of those lists must not be
    opened a second time.
    """
    rows = gh(
        *("pr", "list", "--repo", name, "--author", "@me", f"--head={branch}", "--state", "all"),
        *("--limit", str(MAX_BRANCH_PULL_REQUESTS), "--json", PAST_FIELDS),
        what=f"your Pull Requests from `{branch}`",
    )
    found: list[shapes.PastPullRequest] = []
    for row in as_list(rows):
        if not isinstance(row, dict) or row.get("state") not in ("MERGED", "CLOSED"):
            continue
        head = row.get("headRefOid")
        if head_repository(row) == repository and row.get("headRefName") == branch and isinstance(head, str):
            found.append(past_pull_request(row, head))
    return sorted(found, key=lambda past: past["state"] != "MERGED")


def contains(path: str, commit: str) -> bool:
    """Whether the workspace checkout's head contains the commit; an unknown commit counts as not contained."""
    if not OID_RE.fullmatch(commit):
        return False
    probe = ["git", "-C", path, "merge-base", "--is-ancestor", commit, "HEAD"]
    return run(probe, LOCAL_TIMEOUT).returncode == 0


def workspace_git(path: object, base_ref: str) -> shapes.CheckoutFacts:
    """The workspace checkout's head, whether it has uncommitted changes, and its commits beyond the default branch."""
    if not isinstance(path, str) or not Path(path).is_dir():
        raise ShowtimeError("the folder is missing")
    return {
        "branch": git("-C", path, "rev-parse", "--abbrev-ref", "HEAD").strip(),
        "head": git("-C", path, "rev-parse", "HEAD").strip(),
        "dirty": bool(git("-C", path, "status", "--porcelain", "--untracked-files=normal").strip()),
        "ahead": int(git("-C", path, "rev-list", "--count", f"{base_ref}..HEAD")),
    }


def ensure_commit(pr: shapes.OpenPullRequest) -> None:
    """Make the Pull Request's head commit readable here, fetching it when no worktree holds it."""
    probe = ["git", "cat-file", "-e", f"{pr['head_oid']}^{{commit}}"]
    if run(probe, LOCAL_TIMEOUT).returncode == 0:
        return
    ref = f"refs/pull/{pr['number']}/head"
    fetched = run(["git", "fetch", "--quiet", "--no-tags", "origin", ref], NETWORK_TIMEOUT)
    if run(probe, LOCAL_TIMEOUT).returncode != 0:
        reason = tail(fetched.stderr) or "the fetched ref did not contain it"
        raise ShowtimeError(f"the head commit of Pull Request #{pr['number']} could not be fetched: {reason}")


def checks_facts(number: int, name: str, required_names: Sequence[str] = ()) -> shapes.CheckFacts:
    """The state of the checks that gate a merge: the required ones, or all of them when none is required.

    A required check name with no reported run counts as pending.
    """
    every = read_checks(timeout=NETWORK_TIMEOUT, error=ShowtimeError, number=number, repo=name)
    required = (
        read_checks(timeout=NETWORK_TIMEOUT, error=ShowtimeError, number=number, repo=name, required=True)
        if every
        else []
    )
    names = set(required_names) | {str(row.get("name")) for row in required}
    classified = [(str(row.get("name")), conclusion_state(row.get("state"))) for row in every]
    gating = [(check, state) for check, state in classified if not names or check in names]
    gating_names = {check for check, _ in gating}
    missing = names - gating_names
    failing = {check for check, state in gating if state == "failing"}
    pending = {check for check, state in gating if state == "pending"} | missing
    optional = {check for check, state in classified if state == "failing"} - gating_names
    states = {state for _, state in gating}
    if missing:
        states.add("pending")
    return {
        "state": summarize_states(states),
        "required": bool(names),
        "count": len(gating),
        "failing": sorted(failing),
        "pending": sorted(pending),
        "optional_failing": sorted(optional),
    }


def review_facts(pr: shapes.OpenPullRequest, repo: Repository) -> shapes.ReviewFacts:
    """The Pull Request's open review threads and the feedback people left outside them."""
    slug = repo["name_with_owner"]
    owner, name = slug.split("/", 1)
    label = f"the reviews of Pull Request #{pr['number']}"
    data = gh(
        "api",
        "graphql",
        "--hostname",
        pr["host"],
        "-f",
        f"owner={owner}",
        "-f",
        f"name={name}",
        "-F",
        f"number={pr['number']}",
        "-f",
        f"query={DETAILS_QUERY}",
        what=label,
    )

    def nodes(key: str) -> list[JsonObject]:
        connection = object_value(node.get(key) or {}, key)
        return [item for item in list_value(connection.get("nodes") or [], "nodes") if isinstance(item, dict)]

    try:
        payload = object_value(as_object(data).get("data"), "data")
        repository = object_value(payload.get("repository"), "repository")
        node = object_value(repository.get("pullRequest"), "pullRequest")
        page = object_value(node.get("reviewThreads"), "reviewThreads")
        author = as_str(object_value(node.get("author") or {}, "author").get("login")) or None
        comments, reviews = nodes("comments"), nodes("reviews")
    except JsonShapeError as error:
        raise ShowtimeError(f"could not parse {label}") from error
    threads = read_review_threads(
        slug,
        pr["number"],
        host=pr["host"],
        timeout=NETWORK_TIMEOUT,
        error=ShowtimeError,
        first_page=page,
    )
    decision = as_str(node.get("reviewDecision")) or None
    return {
        "threads": rules.summarize_threads(threads, author),
        "feedback": rules.feedback_facts(decision, comments, reviews, author),
    }


def is_shared(path: str) -> bool:
    shared: bool = rules.is_shared_path(
        path, risk_classification.is_ci_path, risk_classification.is_manifest, risk_classification.is_lockfile
    )
    return shared


def stale_facts(pr: shapes.OpenPullRequest, base_ref: str) -> tuple[list[str], shapes.StaleFacts]:
    """The Pull Request's files, and whether a later merge to the base makes its checks stale.

    Checks run on a commit, so every commit that reached the base after the Pull Request's head commit was
    made counts as untested with it. The checks are stale when such a commit touches a file the Pull
    Request changes, CI configuration, a lockfile, or shared build tooling.
    """
    head = pr["head_oid"]
    made = git("show", "-s", "--format=%cI", head).strip()
    log = git(
        "log",
        "--first-parent",
        "--diff-merges=first-parent",
        f"--since-as-filter={made}",
        "--format=",
        "--name-only",
        "--no-renames",
        f"{head}..{base_ref}",
    )
    moved = sorted({line for line in log.splitlines() if line})
    files = sorted(
        {line for line in git("diff", "--no-renames", "--name-only", f"{base_ref}...{head}").splitlines() if line}
    )
    overlap = sorted(set(moved) & set(files))
    shared = [path for path in moved if is_shared(path)]
    return files, {"stale": bool(overlap or shared), "overlap": overlap, "shared": shared, "moved": len(moved)}


def risk_facts(pr: shapes.OpenPullRequest, base_ref: str) -> shapes.RiskFacts:
    """The deterministic risk floor of the Pull Request's diff, or the reason it could not be computed."""
    try:
        merge_base = git("merge-base", base_ref, pr["head_oid"]).strip()
    except ShowtimeError as error:
        return {"error": str(error)}
    argv = [
        sys.executable,
        str(RISK_SCRIPT),
        "--merge-base",
        merge_base,
        "--head",
        pr["head_oid"],
        "--policy-rev",
        base_ref,
    ]
    result = run(argv, LOCAL_TIMEOUT)
    if result.returncode != 0:
        return {"error": tail(result.stderr) or f"risk-signals.py exited {result.returncode}"}
    try:
        report: object = json.loads(result.stdout)
    except ValueError:
        return {"error": "risk-signals.py printed no JSON"}
    report = as_object(report)
    floor = as_str(report.get("floor"))
    if floor not in ("low", "medium", "high"):
        return {"error": "risk-signals.py printed an unexpected report"}
    try:
        signals = object_list_value(report.get("signals") or [], "signals")
    except JsonShapeError:
        return {"error": "risk-signals.py printed an unexpected report"}
    return {"floor": floor, "signals": [str(signal.get("id")) for signal in signals if signal.get("level") == "high"]}


def pr_facts(pr: shapes.OpenPullRequest, repo: GatedRepository, base_ref: str) -> shapes.PullRequestFacts:
    """Everything the rules need about one open Pull Request. The risk floor is read only once it has no blocker."""
    ensure_commit(pr)
    files, stale = stale_facts(pr, base_ref)
    facts: shapes.PullRequestFacts = {
        **pr,
        "checks": checks_facts(pr["number"], repo["selector"], repo["required_checks"]),
        "stale": stale,
        "files": files,
        "risk": None,
        **review_facts(pr, repo),
    }
    if not rules.pr_blockers(facts, repo["default_branch"]):
        facts["risk"] = risk_facts(pr, base_ref)
    return facts
