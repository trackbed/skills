#!/usr/bin/env python3
"""Measure a Pull Request stack for a stack-level review: layer sizes, shared files, and database changes.

  python3 stack-overview.py --repo <owner/name> --context <file|->

`--context` is the JSON that `scripts/resolve-stack-context.py` prints for any layer of the stack, read from
a file or, with `-`, from standard input. The overview covers a linear stack whose layers all have open Pull
Requests. It fetches the trunk and each layer's `pull/<number>/head` from `origin`, then reads only local Git
objects. It never writes to GitHub and never changes branches, the index, or the working tree.

Prints one JSON document on one line. Exit 1 means the stack cannot be measured, and stderr says why. Exit 2
means an invalid invocation.

Each layer is measured as GitHub shows it: from the merge base with its parent layer's head (the trunk for
the bottom layer) to its own head. Changed lines fall into five groups:

- `production`: source files that are not tests;
- `tests`: test files and directories;
- `database`: migrations and schema files;
- `generated`: lockfiles and paths that the trunk's `.github/pr-risk.json` lists under `generated_paths`;
- `other`: documentation, data, configuration, fixtures, and snapshots.

Files are grouped by the same classifier `trackbed:pr:triage-risk` uses. Only the trunk's risk policy can mark a
file generated, so a layer cannot hide code by giving it a generated-looking name.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from functools import partial
from pathlib import Path, PurePosixPath
from typing import TypedDict, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
import review_process  # noqa: E402
import risk_classification as classification  # noqa: E402
from json_values import (  # noqa: E402
    JsonObject,
    JsonShapeError,
    as_list,
    as_object,
    as_str,
    list_value,
    object_list_value,
    object_value,
    string_list_field,
)
from pr_checks import (  # noqa: E402
    CHECK_RUN_FRAGMENT,
    CheckState,
    counted_checks,
    pr_rollup,
    rollup_check_state,
    summarize_states,
)
from review_process import run, tail  # noqa: E402

SCHEMA_VERSION = 1
LOCAL_TIMEOUT = 120
NETWORK_TIMEOUT = 180
MAX_HOT_FILES = 15
GROUPS = ("production", "tests", "database", "generated", "other")
# Files these groups share between layers make a later layer build on an earlier one.
STRUCTURAL_GROUPS = frozenset({"production", "database"})
PR_FIELDS = "number,title,url,state,isDraft,headRefName,headRefOid,baseRefName,reviewDecision"
CHECKS_QUERY = (
    """
query($owner: String!, $name: String!, $number: Int!, $endCursor: String) {
  repository(owner: $owner, name: $name) { pullRequest(number: $number) {
    commits(last: 1) { nodes { commit { statusCheckRollup { contexts(first: 100, after: $endCursor) {
      pageInfo { hasNextPage endCursor }
      nodes { ...CountedCheckRun ... on StatusContext { context state } }
    } } } } }
  } }
}
"""
    + CHECK_RUN_FRAGMENT
)
DIFF_OPTIONS = ("--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", "-z")
OID_RE = review_process.object_id_pattern()
REPO_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
LEADING_NUMBER_RE = re.compile(r"\d+")


class OverviewPullRequest(TypedDict):
    """The `PR_FIELDS` of an open layer and its `checks`; `pull_request` checks only the number, head, and branches."""

    number: int
    title: object
    url: object
    state: str
    isDraft: object
    headRefName: str
    headRefOid: str
    baseRefName: str
    reviewDecision: object
    checks: CheckState


class DatabaseFile(TypedDict):
    path: str
    status: str


class StackOverviewLayer(TypedDict):
    """One measured layer, numbered from 1 at the bottom; `added` and `deleted` count lines per file group."""

    position: int
    pr: int
    title: str
    url: str | None
    branch: str
    head: str
    draft: bool
    review_decision: object
    checks: str
    needs_restack: bool
    commits: int
    files: int
    added: dict[str, int]
    deleted: dict[str, int]
    database_files: list[DatabaseFile]
    extended_by: list[int]


class LayerChange(TypedDict):
    position: int
    added: int
    deleted: int


class HotFile(TypedDict):
    path: str
    layers: list[LayerChange]
    end_lines: int | None
    created_in_stack: bool
    churn: int | None


class CollisionTarget(TypedDict, total=False):
    trunk_path: str
    other_position: int
    other_path: str


class NumberCollision(CollisionTarget):
    """A migration number already taken: by `trunk_path`, or by `other_path` in layer `other_position`."""

    position: int
    path: str


class MisorderedMigration(TypedDict):
    """`after` is the higher-numbered migration that a lower layer already added."""

    position: int
    path: str
    after: str


class DatabaseChanges(TypedDict):
    trunk_added_since_base: list[str]
    number_collisions: list[NumberCollision]
    out_of_order: list[MisorderedMigration]


class StackTotals(TypedDict):
    added: dict[str, int]
    deleted: dict[str, int]


class StackOverview(TypedDict):
    schema_version: int
    trunk: str
    trunk_tip: str
    stack_base: str
    size: int
    reviewed_position: int
    layers: list[StackOverviewLayer]
    totals: StackTotals
    hot_files: list[HotFile]
    database: DatabaseChanges
    notes: list[str]


class StackError(Exception):
    """The stack cannot be measured; the message says why."""


git = partial(review_process.git, error=StackError, timeout=LOCAL_TIMEOUT)
gh_json = partial(review_process.gh_json, error=StackError, timeout=LOCAL_TIMEOUT)
is_ancestor = partial(review_process.is_ancestor, timeout=LOCAL_TIMEOUT)
valid_branch = partial(review_process.valid_branch, timeout=LOCAL_TIMEOUT)


def has_object(spec: str) -> bool:
    return run(["git", "cat-file", "-e", spec], LOCAL_TIMEOUT).returncode == 0


def read_context(source: str) -> JsonObject:
    try:
        text = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
        context: object = json.loads(text)
    except (OSError, ValueError) as error:
        raise StackError(f"could not read the stack context: {error}") from error
    if not isinstance(context, dict):
        raise StackError("could not read the stack context: expected a JSON object")
    return context


def stack_layers(context: JsonObject) -> tuple[str, list[int], int]:
    """The trunk, each layer's Pull Request number from the bottom up, and the reviewed layer's position."""
    notes = string_list_field(context, "notes")
    truncated = next((note for note in notes if note.startswith("stopped after ")), None)
    if truncated:
        raise StackError(f"the stack context is incomplete: {truncated}")
    trunk, position, own = context.get("trunk"), context.get("position"), context.get("pr")
    if (
        context.get("state") != "stacked"
        or not isinstance(position, int)
        or not isinstance(trunk, str)
        or not valid_branch(trunk)
    ):
        summary = context.get("summary") or context.get("reason") or "the stack context is incomplete"
        raise StackError(f"this is not a stack whose layers are all known: {summary}")
    head = {"branch": context.get("head"), "pr": as_object(own).get("number")}
    below, above = context.get("downstack"), context.get("upstack")
    numbers = []
    for entry in [*as_list(below), head, *as_list(above)]:
        number = entry.get("pr") if isinstance(entry, dict) else None
        if not isinstance(number, int) or number < 1:
            branch = entry.get("branch") if isinstance(entry, dict) else entry
            raise StackError(f"layer `{branch}` has no open Pull Request; every layer needs one to be measured")
        numbers.append(number)
    return trunk, numbers, position


def pull_request(repo: str, number: int) -> OverviewPullRequest:
    """Read one layer's Pull Request; raise StackError unless it is open with a valid head and branches."""
    data = as_object(
        gh_json("pr", "view", str(number), "--repo", repo, "--json", PR_FIELDS, what=f"Pull Request #{number}")
    )
    head_oid = as_str(data.get("headRefOid"))
    if (
        data.get("number") != number
        or not OID_RE.fullmatch(head_oid)
        or not valid_branch(data.get("headRefName"))
        or not valid_branch(data.get("baseRefName"))
    ):
        raise StackError(f"could not parse Pull Request #{number}")
    if data.get("state") != "OPEN":
        raise StackError(f"Pull Request #{number} is {str(data.get('state')).lower()}, not open")
    # `fetch` rejects a head that moves after this read, so the checks belong to the commit that is measured.
    return cast(OverviewPullRequest, {**data, "checks": checks(check_rows(repo, number))})


def check_chain(trunk: str, pulls: list[OverviewPullRequest]) -> None:
    for index, pull in enumerate(pulls):
        expected = trunk if index == 0 else pulls[index - 1]["headRefName"]
        if pull["baseRefName"] != expected:
            raise StackError(
                f"#{pull['number']} targets `{pull['baseRefName']}`, not `{expected}`, "
                "so the layers do not form one linear stack"
            )


def fetch(trunk: str, pulls: list[OverviewPullRequest]) -> str:
    """Fetch the trunk and every layer head; return the trunk's tip."""
    refspecs = [f"+refs/heads/{trunk}:refs/remotes/origin/{trunk}", *(f"pull/{p['number']}/head" for p in pulls)]
    result = run(["git", "fetch", "--quiet", "--no-tags", "origin", *refspecs], NETWORK_TIMEOUT)
    if result.returncode != 0:
        raise StackError(f"could not fetch the stack from origin: {tail(result.stderr) or 'git fetch failed'}")
    try:
        records = Path(git("rev-parse", "--git-path", "FETCH_HEAD").strip()).read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise StackError(f"could not read the fetched heads: {error}") from error
    fetched = {}
    for record in records:
        oid, _, description = record.split("\t", 2)
        ref = description.partition(" of ")[0]
        fetched[ref] = oid
    for pull in pulls:
        if fetched.get(f"'refs/pull/{pull['number']}/head'") != pull["headRefOid"]:
            raise StackError(f"#{pull['number']} moved while it was fetched; run the overview again")
    return git("rev-parse", "--verify", f"refs/remotes/origin/{trunk}^{{commit}}").strip()


def check_rows(repo: str, number: int) -> list[JsonObject]:
    """Every check run and commit status on a Pull Request's head commit."""
    owner, name = repo.split("/", 1)
    fields = ("-f", f"query={CHECKS_QUERY}", "-f", f"owner={owner}", "-f", f"name={name}", "-F", f"number={number}")
    what = f"the checks of Pull Request #{number}"
    rows: list[JsonObject] = []
    for page in object_list_value(gh_json("api", "graphql", "--paginate", "--slurp", *fields, what=what), what):
        repository = as_object(as_object(page.get("data")).get("repository"))
        rollup = pr_rollup(object_value(repository.get("pullRequest"), what))
        contexts = object_value(rollup.get("contexts") or {}, what)
        rows += [row for row in list_value(contexts.get("nodes") or [], what) if isinstance(row, dict)]
    return rows


def checks(rows: list[JsonObject]) -> CheckState:
    """One state for a Pull Request's checks: `failing`, `pending`, `passing`, or `none`.

    Only the run of a check that counts is read, so a run cancelled because a newer one replaced it does not fail
    the layer.
    """
    return summarize_states(rollup_check_state(row) for row in counted_checks(rows))


def group_of(path: str, policy: classification.Policy) -> str:
    """The group in GROUPS that a changed file's lines count toward."""
    kind = classification.classify_kind(path, policy)
    if kind in ("lockfile", "generated"):
        return "generated"
    if kind == "test":
        return "tests"
    if kind == "docs":
        return "other"
    if "path:database" in classification.code_path_signals(path):
        return "database"
    if classification.is_source_path(path):
        return "production"
    return "other"


def numstat(base: str, head: str) -> dict[str, tuple[int, int]]:
    """Added and deleted lines per changed path; binary files count as zero lines."""
    counts = {}
    for record in git("diff", "--numstat", *DIFF_OPTIONS, base, head).split("\0"):
        parts = record.split("\t", 2)
        if len(parts) == 3:
            added, deleted, path = parts
            counts[path] = (int(added) if added.isdigit() else 0, int(deleted) if deleted.isdigit() else 0)
    return counts


def statuses(base: str, head: str) -> dict[str, str]:
    tokens = git("diff", "--name-status", *DIFF_OPTIONS, base, head).split("\0")
    return {path: status for status, path in zip(tokens[0::2], tokens[1::2]) if path}


def line_count(commit: str, path: str) -> int | None:
    """The file's lines at a commit, or None when it is missing there or binary."""
    result = run(["git", "cat-file", "-p", f"{commit}:{path}"], LOCAL_TIMEOUT)
    if result.returncode != 0 or b"\0" in result.stdout:
        return None
    data = result.stdout
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


def numbered(path: str) -> tuple[str, int] | None:
    """A migration's directory and leading number, such as (`drizzle`, 125) for `drizzle/0125_x.sql`."""
    pure = PurePosixPath(path)
    match = LEADING_NUMBER_RE.match(pure.name)
    return (str(pure.parent), int(match.group())) if match else None


def measure_layer(
    position: int, pull: OverviewPullRequest, parent: str, policy: classification.Policy
) -> tuple[StackOverviewLayer, dict[str, tuple[int, int]]]:
    """Measure one layer from its merge base with the parent layer's head; also return the line counts per file.

    `extended_by` stays empty until `link_layers` has seen every layer.
    """
    head = pull["headRefOid"]
    base = git("merge-base", parent, head).strip()
    counts, changed = numstat(base, head), statuses(base, head)
    added, deleted = dict.fromkeys(GROUPS, 0), dict.fromkeys(GROUPS, 0)
    database: list[DatabaseFile] = []
    for path, (plus, minus) in counts.items():
        group = group_of(path, policy)
        added[group] += plus
        deleted[group] += minus
        if group == "database":
            database.append({"path": path, "status": changed.get(path, "M")})
    url = pull.get("url")
    layer: StackOverviewLayer = {
        "position": position,
        "pr": pull["number"],
        "title": as_str(pull.get("title")),
        "url": url if isinstance(url, str) else None,
        "branch": pull["headRefName"],
        "head": head,
        "draft": pull.get("isDraft") is True,
        "review_decision": pull.get("reviewDecision") or None,
        "checks": pull["checks"],
        "needs_restack": position > 1 and not is_ancestor(parent, head),
        "commits": int(git("rev-list", "--count", f"{base}..{head}").strip() or 0),
        "files": len(counts),
        "added": added,
        "deleted": deleted,
        "database_files": database,
        "extended_by": [],
    }
    return layer, counts


def hot_files(
    layers: list[StackOverviewLayer],
    counts: list[dict[str, tuple[int, int]]],
    stack_base: str,
    policy: classification.Policy,
) -> list[HotFile]:
    """Files that two or more layers change, the most shared first, with their size at the top of the stack."""
    touched: dict[str, list[LayerChange]] = {}
    for layer, layer_counts in zip(layers, counts):
        for path, (plus, minus) in layer_counts.items():
            touched.setdefault(path, []).append({"position": layer["position"], "added": plus, "deleted": minus})
    shared = [
        (path, entries)
        for path, entries in touched.items()
        if len(entries) > 1 and group_of(path, policy) != "generated"
    ]
    shared.sort(key=lambda item: (-len(item[1]), -sum(entry["added"] for entry in item[1]), item[0]))
    top = layers[-1]["head"]
    hot: list[HotFile] = []
    for path, entries in shared[:MAX_HOT_FILES]:
        created = not has_object(f"{stack_base}:{path}")
        hot.append(
            {
                "path": path,
                "layers": entries,
                "end_lines": line_count(top, path),
                "created_in_stack": created,
                # Lines a later layer deleted from a file this stack created: code written and then rewritten.
                "churn": sum(entry["deleted"] for entry in entries[1:]) if created else None,
            }
        )
    return hot


def link_layers(
    layers: list[StackOverviewLayer], counts: list[dict[str, tuple[int, int]]], policy: classification.Policy
) -> None:
    """Record which later layers change the production or database files each layer changed."""
    structural = [
        {path for path in layer_counts if group_of(path, policy) in STRUCTURAL_GROUPS} for layer_counts in counts
    ]
    for index, layer in enumerate(layers):
        layer["extended_by"] = [
            later["position"]
            for later, paths in zip(layers[index + 1 :], structural[index + 1 :])
            if paths & structural[index]
        ]


def database_changes(
    layers: list[StackOverviewLayer], stack_base: str, trunk_tip: str, policy: classification.Policy
) -> DatabaseChanges:
    """Database files the trunk gained since the stack branched, and numbering clashes in the stack."""
    trunk_added = [
        path
        for path, status in statuses(stack_base, trunk_tip).items()
        if status == "A" and group_of(path, policy) == "database"
    ]
    trunk_numbers = {key: path for path in trunk_added if (key := numbered(path))}
    collisions: list[NumberCollision] = []
    out_of_order: list[MisorderedMigration] = []
    highest: dict[str, tuple[int, int, str]] = {}
    stack_numbers: dict[tuple[str, int], tuple[int, str]] = {}
    for layer in layers:
        added = [entry["path"] for entry in layer["database_files"] if entry["status"] == "A"]
        for path in sorted(added, key=lambda item: numbered(item) or ("", 0)):
            key = numbered(path)
            if key is None:
                continue
            if key in trunk_numbers:
                collisions.append({"position": layer["position"], "path": path, "trunk_path": trunk_numbers[key]})
            if key in stack_numbers:
                other_position, other_path = stack_numbers[key]
                collisions.append(
                    {
                        "position": layer["position"],
                        "path": path,
                        "other_position": other_position,
                        "other_path": other_path,
                    }
                )
            else:
                stack_numbers[key] = (layer["position"], path)
            directory, number = key
            previous = highest.get(directory)
            if previous and number < previous[0] and previous[1] < layer["position"]:
                out_of_order.append({"position": layer["position"], "path": path, "after": previous[2]})
            if previous is None or number > previous[0]:
                highest[directory] = (number, layer["position"], path)
    return {
        "trunk_added_since_base": trunk_added,
        "number_collisions": collisions,
        "out_of_order": out_of_order,
    }


def overview(repo: str, context: JsonObject) -> StackOverview:
    """Fetch the stack's heads and measure every layer; raise StackError when the stack is not linear and open."""
    trunk, numbers, position = stack_layers(context)
    pulls = [pull_request(repo, number) for number in numbers]
    check_chain(trunk, pulls)
    trunk_tip = fetch(trunk, pulls)
    root = git("rev-parse", "--show-toplevel").strip()
    policy = classification.load_policy(root, trunk_tip)
    notes = (
        [f"the trunk's risk policy is invalid and was ignored: {policy.error}"] if policy.status == "invalid" else []
    )
    stack_base = git("merge-base", trunk_tip, pulls[0]["headRefOid"]).strip()
    layers, counts = [], []
    parent = trunk_tip
    for index, pull in enumerate(pulls, start=1):
        layer, layer_counts = measure_layer(index, pull, parent, policy)
        layers.append(layer)
        counts.append(layer_counts)
        parent = layer["head"]
    link_layers(layers, counts, policy)
    totals: StackTotals = {
        "added": {group: sum(layer["added"][group] for layer in layers) for group in GROUPS},
        "deleted": {group: sum(layer["deleted"][group] for layer in layers) for group in GROUPS},
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "trunk": trunk,
        "trunk_tip": trunk_tip,
        "stack_base": stack_base,
        "size": len(layers),
        "reviewed_position": position,
        "layers": layers,
        "totals": totals,
        "hot_files": hot_files(layers, counts, stack_base, policy),
        "database": database_changes(layers, stack_base, trunk_tip, policy),
        "notes": notes,
    }


def repository(value: str) -> str:
    if not REPO_RE.fullmatch(value):
        raise argparse.ArgumentTypeError(f"expected owner/name: {value!r}")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure a Pull Request stack for a stack-level review.")
    parser.add_argument("--repo", required=True, type=repository)
    parser.add_argument("--context", required=True, help="stack context JSON file, or - for standard input")
    args = parser.parse_args(argv)
    try:
        result = overview(args.repo, read_context(args.context))
    except (StackError, JsonShapeError, classification.TriageError) as error:
        print(f"stack overview: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
