#!/usr/bin/env python3
"""Board, reply, merge, archive-check, and record-nudge helper for trackbed:conductor:showtime.

  python3 showtime.py board --conductor <file> [--state-dir <dir>] [--idle-minutes <n>] [--dry-run]
  python3 showtime.py reply --message-file <file>
  python3 showtime.py merge --conductor <fresh file> --pr <number> --head <oid> [--allow-held] [--state-dir <dir>]
  python3 showtime.py archive-check --conductor <fresh file> --workspace <id> [--state-dir <dir>]
  python3 showtime.py record-nudge --message-id <id> [--state-dir <dir>]

`board` joins the Conductor workspaces and chats the caller saved to a file with the caller's open Pull
Requests and each workspace's Git state. It places every workspace on one stage, plans at most one command
per workspace, lists the Pull Requests that may merge in order, and plans the sidebar sections. It reads
GitHub and Git; the only Git state it updates is the remote-tracking ref of the default branch and
`FETCH_HEAD`. It saves the board and the command counts under the state directory unless `--dry-run`.

`reply` reads one chat message from a file and says whether it is a decision request in the shared format,
and which exact message picks its recommended options. The message is data: it is never run.

`merge` merges one Pull Request with the repository's merge method, pinned to the head commit that the
newest saved board cleared. It refuses a Pull Request the board did not clear, a board older than fifteen
minutes, and a head that moved. It never bypasses branch protection, turns on auto-merge, or deletes a branch.

`archive-check` rechecks one workspace the newest saved board planned to archive: its chats are idle and its
checkout is still clean at the merged head on the same branch. `record-nudge` records a command Conductor
accepted, so the same problem gets at most two.

Each command prints one JSON document on one line. Exit 0 carries `"status": "ok"`. Exit 1 carries
`"status": "error"` with a `message`, or for `merge` the reason nothing merged. Exit 2 is an argparse usage
error; other invalid values exit 1 with `"status": "error"`.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import TypedDict

# Running the helper must leave the installed plugin as it was: no bytecode beside these modules.
sys.dont_write_bytecode = True
SCRIPT_PATH = Path(__file__).resolve()
sys.path[:0] = [str(SCRIPT_PATH.parent), str(SCRIPT_PATH.parents[3] / "scripts" / "lib")]
import showtime_reads as reads  # noqa: E402
import showtime_records as shapes  # noqa: E402
import showtime_requests as replies  # noqa: E402
import showtime_rules as rules  # noqa: E402
from atomic_write import AtomicWriteError, atomic_write  # noqa: E402
from json_values import (  # noqa: E402
    JsonObject,
    JsonShapeError,
    as_list,
    as_object,
    object_list_field,
    object_list_value,
    object_value,
    string_value,
)
from showtime_reads import ShowtimeError, git, read_json, run, tail  # noqa: E402

SCHEMA_VERSION = 2
MAX_BOARD_AGE = 900
MAX_MESSAGE_BYTES = 200_000
DEFAULT_IDLE_MINUTES = 10


class Board(TypedDict):
    """One pass over the workspaces; it is printed, and saved as `board.json` unless the run was dry."""

    schema_version: int
    status: str
    checked_at: str
    checked_at_epoch: int
    dry_run: bool
    idle_minutes: object
    repository: reads.GatedRepository
    base_oid: str
    workspaces: list[shapes.WorkspaceRow]
    orphans: list[shapes.OrphanRow]
    train: list[JsonObject]
    held: list[JsonObject]
    sections: JsonObject | None
    changes: list[str]
    notes: list[str]


def write_json(path: Path, document: Mapping[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, json.dumps(document, separators=(",", ":")), mode=0o600, replace_symlink=True)


def state_dir(given: str | None) -> Path:
    """Where the board and the command counts are kept: `.context/showtime` in the workspace."""
    if given:
        return Path(given)
    root = os.environ.get("CONDUCTOR_WORKSPACE_PATH") or git("rev-parse", "--show-toplevel").strip()
    return Path(root) / ".context" / "showtime"


def pr_summary(pr: shapes.OpenPullRequest | shapes.PastPullRequest) -> shapes.PullRequestSummary:
    return {"number": pr["number"], "url": pr["url"], "title": pr.get("title"), "head_oid": pr["head_oid"]}


def hold_texts(result: shapes.StageResult) -> list[str]:
    return [hold["text"] for hold in result.get("holds", [])]


def diff_boards(previous: object, rows: list[shapes.WorkspaceRow], orphans: list[shapes.OrphanRow]) -> list[str]:
    """What changed since the saved board, one line per workspace or Pull Request that moved."""
    if not isinstance(previous, dict):
        return ["First pass: there is no earlier board to compare with."]
    changes: list[str] = []
    old = {row["id"]: row for row in as_list(previous.get("workspaces")) if isinstance(row, dict) and "id" in row}
    for row in rows:
        before = old.pop(row["id"], None)
        if before is None:
            changes.append(f"`{row['name']}` is new: {row['label']}")
        elif before.get("stage") != row["stage"]:
            changes.append(f"`{row['name']}`: {before.get('label')} → {row['label']}")
    changes += [f"`{row.get('name')}` is no longer listed (archived or removed)" for row in old.values()]
    was = {
        as_object(row.get("pr")).get("number"): row for row in as_list(previous.get("orphans")) if isinstance(row, dict)
    }
    for orphan in orphans:
        number = orphan["pr"]["number"]
        before = was.pop(number, None)
        if before is None:
            changes.append(f"#{number} has no workspace: {orphan['label']}")
        elif before.get("stage") != orphan["stage"]:
            changes.append(f"#{number}: {before.get('label')} → {orphan['label']}")
    changes += [f"#{number} no longer waits without a workspace" for number in was]
    return changes


def read_nudges(where: Path) -> JsonObject:
    saved = as_object(read_json(where / "state.json"))
    return as_object(saved.get("nudges")) if saved.get("schema_version") == SCHEMA_VERSION else {}


@dataclass(frozen=True)
class Snapshot:
    """What a command read before it places anything. Only what is listed here is placed."""

    conductor: reads.ConductorRecords
    now: datetime
    idle_minutes: int
    nudges: JsonObject
    repo: reads.GatedRepository
    base_oid: str
    open_prs: list[shapes.OpenPullRequest]
    past: dict[tuple[str, str, str], shapes.PastPullRequest]
    # The Pull Requests read in full so far, by number.
    facts: dict[int, shapes.PullRequestFacts] = field(default_factory=dict)

    def facts_for(self, pr: shapes.OpenPullRequest) -> shapes.PullRequestFacts:
        number = pr["number"]
        if number not in self.facts:
            self.facts[number] = reads.pr_facts(pr, self.repo, self.base_oid)
        return self.facts[number]


@dataclass(frozen=True)
class Placement:
    """Where everything in a snapshot stands. `train` lists what may merge, in order; `held` needs a decision."""

    rows: list[shapes.WorkspaceRow]
    orphans: list[shapes.OrphanRow]
    train: list[JsonObject]
    held: list[JsonObject]
    notes: list[str]


def read_repository() -> tuple[reads.GatedRepository, str]:
    """The repository with its required checks, and the freshly fetched head of its default branch."""
    origin = reads.repository()
    repo: reads.GatedRepository = {**origin, "required_checks": reads.required_check_names(origin)}
    return repo, git("rev-parse", reads.fetch_base(repo["default_branch"])).strip()


def workspace_branch(ws: shapes.ConductorWorkspace) -> str:
    return str(ws["branch"] or "")


def repository_key(repo: reads.Repository) -> str:
    return repo["name_with_owner"].casefold()


def match_workspace_prs(
    seen: Snapshot, branch: str
) -> tuple[list[shapes.OpenPullRequest], shapes.OpenPullRequest | None]:
    """The open Pull Requests on a branch, and the one that decides its workspace's stage.

    That one comes from this repository, not a fork. One into the default branch wins, then the lowest number.
    """
    matches = [pr for pr in seen.open_prs if pr["head_branch"] == branch]
    local = [pr for pr in matches if pr["head_repository"] == repository_key(seen.repo)]
    default = seen.repo["default_branch"]
    return matches, min(local, key=lambda pr: (pr["base"] != default, pr["number"]), default=None)


def workspace_checkout(seen: Snapshot, ws: shapes.ConductorWorkspace) -> shapes.CheckoutFacts:
    checkout = reads.workspace_git(ws["path"], seen.base_oid)
    if checkout["branch"] != workspace_branch(ws):
        raise ShowtimeError("the checked-out branch differs from the Conductor workspace branch")
    return checkout


def branch_history(
    seen: Snapshot, ws: shapes.ConductorWorkspace, head: str
) -> tuple[shapes.PastPullRequest | None, shapes.PastPullRequest | None]:
    """The branch's past Pull Request at the checkout's head, and the first one whose head it does not contain."""
    history = reads.branch_pull_requests(seen.repo["selector"], workspace_branch(ws), repository_key(seen.repo))
    at_head = next((past for past in history if past["head_oid"] == head), None)
    elsewhere = next((past for past in history if not reads.contains(str(ws["path"]), past["head_oid"])), None)
    return at_head, elsewhere


def place_workspace(
    seen: Snapshot,
    ws: shapes.ConductorWorkspace,
    chats: list[shapes.ChatFacts],
    matches: list[shapes.OpenPullRequest],
    matched: shapes.OpenPullRequest | None,
) -> tuple[shapes.StageResult, shapes.PullRequestFacts | None, shapes.PastPullRequest | None]:
    """The workspace's stage, with the open and the past Pull Request that were read to decide it.

    A Pull Request or a branch history that cannot be read gets the stage `unreadable_pr`, so nothing is sent or
    merged on a guess.
    """
    facts: shapes.WorkspaceFacts = {"state": ws["state"], "failure_reason": ws["failure_reason"], "chats": chats}
    checkout: shapes.CheckoutFacts | None = None
    if ws["state"] == "ready":
        try:
            checkout = facts["git"] = workspace_checkout(seen, ws)
        except ShowtimeError as error:
            facts["git_error"] = str(error)
    pr: shapes.PullRequestFacts | None = None
    past_pr: shapes.PastPullRequest | None = None
    result: shapes.StageResult | None = None
    if matches and matched is None:
        result = rules.unreadable_pr(matches[0]["number"], "its head repository differs from the workspace origin")
    elif checkout is not None and matched is not None:
        try:
            pr = seen.facts_for(matched)
        except ShowtimeError as error:
            result = rules.unreadable_pr(matched["number"], str(error))
    elif checkout is not None:
        past_pr = seen.past.get((repository_key(seen.repo), checkout["branch"], checkout["head"]))
        if past_pr is None and checkout["ahead"] and not checkout["dirty"]:
            # About to plan the creation command: read the branch's own history, which the newest-first lists may miss.
            try:
                past_pr, facts["past_elsewhere"] = branch_history(seen, ws, checkout["head"])
            except ShowtimeError as error:
                result = rules.unreadable_history(str(error))
    if result is None:
        pace: shapes.Pace = {
            "idle_minutes": seen.idle_minutes,
            "now": int(seen.now.timestamp()),
            "nudge": seen.nudges.get(ws["id"]),
        }
        result = rules.workspace_stage(facts, pr, past_pr, seen.repo["default_branch"], pace)
    return result, pr, past_pr


def workspace_row(
    seen: Snapshot,
    ws: shapes.ConductorWorkspace,
    chats: list[shapes.ChatFacts],
    matches: list[shapes.OpenPullRequest],
    matched: shapes.OpenPullRequest | None,
) -> tuple[shapes.WorkspaceRow, shapes.PullRequestFacts | None]:
    """The workspace's row, and the facts of its open Pull Request when they were read."""
    result, pr, past_pr = place_workspace(seen, ws, chats, matches, matched)
    chat, move = rules.driving_chat(chats), result["move"]
    if move is not None and move["kind"] == "send":
        nudge = result["nudge"]
        identity = json.dumps([ws["id"], move["session_id"], chat and chat["last_message_at"], nudge])
        move["message_id"] = str(uuid.uuid5(uuid.NAMESPACE_OID, identity))
        move["nudge"] = nudge
    shown: shapes.OpenPullRequest | shapes.PastPullRequest | None = matched or (matches[0] if matches else None)
    if shown is None and result["stage"] in ("merged", "pr_closed"):
        shown = past_pr
    row: shapes.WorkspaceRow = {
        "id": ws["id"],
        "name": ws["name"],
        "branch": workspace_branch(ws),
        "app_url": ws["app_url"],
        "section_id": ws["section_id"],
        "stage": result["stage"],
        "label": rules.STAGE_LABELS[result["stage"]],
        "group": result["group"],
        "reasons": result["reasons"],
        "move": move,
        "read_tail": result["read_tail"] and chat is not None and chat["state"] == "idle",
        "chat": chat,
        "pr": pr_summary(shown) if shown else None,
        "holds": hold_texts(result),
    }
    return row, pr


def orphan_row(seen: Snapshot, pr: shapes.OpenPullRequest) -> tuple[shapes.OrphanRow, shapes.PullRequestFacts | None]:
    """The row of an open Pull Request that has no workspace, and its facts when they were read."""
    facts: shapes.PullRequestFacts | None = None
    try:
        facts = seen.facts_for(pr)
        result = rules.orphan_stage(facts, seen.repo["default_branch"])
    except ShowtimeError as error:
        result = rules.unreadable_pr(pr["number"], str(error))
    row: shapes.OrphanRow = {
        "pr": pr_summary(pr),
        "stage": result["stage"],
        "label": rules.STAGE_LABELS[result["stage"]],
        "reasons": result["reasons"],
        "holds": hold_texts(result),
    }
    return row, facts


def merge_lists(
    seen: Snapshot, placed: Sequence[tuple[shapes.PullRequestFacts, shapes.WorkspaceRow | shapes.OrphanRow, str | None]]
) -> tuple[list[JsonObject], list[JsonObject]]:
    """What may merge, in merge order, and what a hold rule keeps back. Without a merge method both are empty.

    `placed` pairs each Pull Request that was read with its row and the workspace that owns it.
    """
    if not seen.repo["merge_method"]:
        return [], []
    overlaps = rules.shared_with({number: set(facts["files"]) for number, facts in seen.facts.items()})
    ready: dict[int, JsonObject] = {}
    held: list[JsonObject] = []
    for pr, row, owner in placed:
        number = pr["number"]
        if row["stage"] == "merge_ready":
            ready[number] = {**pr_summary(pr), "workspace_id": owner, "shared_with": overlaps.get(number, [])}
        elif row["stage"] == "held":
            held.append({**pr_summary(pr), "workspace_id": owner, "holds": row["holds"]})
    return [ready[number] for number in rules.order_train(ready, overlaps)], held


def place(seen: Snapshot) -> Placement:
    """Put every workspace and open Pull Request in the snapshot on a stage, and list what may merge."""
    chats = reads.chats_by_workspace(seen.conductor["sessions"], seen.now)
    rows: list[shapes.WorkspaceRow] = []
    orphans: list[shapes.OrphanRow] = []
    placed: list[tuple[shapes.PullRequestFacts, shapes.WorkspaceRow | shapes.OrphanRow, str | None]] = []
    notes: list[str] = []
    for ws in sorted(seen.conductor["workspaces"], key=lambda item: item["name"]):
        branch = workspace_branch(ws)
        matches, matched = match_workspace_prs(seen, branch)
        if ws["id"] == seen.conductor["self_workspace"]:
            notes += [f"Pull Request #{pr['number']} belongs to this workspace and is left out." for pr in matches]
            continue
        notes += [
            f"Pull Request #{pr['number']} shares branch {branch!r} and is left out."
            for pr in matches
            if pr is not matched
        ]
        row, facts = workspace_row(seen, ws, chats.get(ws["id"], []), matches, matched)
        rows.append(row)
        if facts is not None:
            placed.append((facts, row, ws["id"]))
            if failing := facts["checks"]["optional_failing"]:
                notes.append(f"#{facts['number']}: checks that are not required are failing: {rules.listed(failing)}.")
    branches = {workspace_branch(ws) for ws in seen.conductor["workspaces"]}
    for opened in seen.open_prs:
        if opened["head_branch"] not in branches:
            orphan, facts = orphan_row(seen, opened)
            orphans.append(orphan)
            if facts is not None:
                placed.append((facts, orphan, None))
    train, held = merge_lists(seen, placed)
    return Placement(rows, orphans, train, held, notes)


def board_notes(seen: Snapshot, rows: list[shapes.WorkspaceRow]) -> list[str]:
    """What the user should know about the board as a whole."""
    by_key: dict[str, list[str]] = {}
    for row in rows:
        key = rules.issue_key(row["branch"])
        if key:
            by_key.setdefault(key, []).append(row["name"])
    notes = [
        f"{len(names)} workspaces work on {key}: {rules.listed(names)}."
        for key, names in by_key.items()
        if len(names) > 1
    ]
    if len(seen.open_prs) == reads.MAX_PULL_REQUESTS:
        notes.append(f"Only your first {reads.MAX_PULL_REQUESTS} open Pull Requests were read.")
    if seen.repo["merge_method"] is None:
        notes.append("The repository allows no merge method, so nothing can merge.")
    return notes


def make_board(args: argparse.Namespace) -> Board:
    """Place everything, and save the board and the command counts unless this is a dry run.

    A failed read of the Conductor file, the repository, or the lists raises `ShowtimeError`.
    """
    conductor = reads.load_conductor(Path(args.conductor))
    now = datetime.now(timezone.utc)
    repo, base_oid = read_repository()
    open_prs = reads.open_pull_requests(repo["selector"])
    past = reads.past_pull_requests(repo["selector"])
    where = state_dir(args.state_dir)
    nudges = read_nudges(where)
    seen = Snapshot(conductor, now, args.idle_minutes, nudges, repo, base_oid, open_prs, past)
    placed = place(seen)
    board: Board = {
        "schema_version": SCHEMA_VERSION,
        "status": "ok",
        "checked_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "checked_at_epoch": int(now.timestamp()),
        "dry_run": args.dry_run,
        "idle_minutes": args.idle_minutes,
        "repository": repo,
        "base_oid": base_oid,
        "workspaces": placed.rows,
        "orphans": placed.orphans,
        "train": placed.train,
        "held": placed.held,
        "sections": rules.plan_sections(placed.rows, conductor["sections"], lambda: str(uuid.uuid4())),
        "changes": diff_boards(read_json(where / "board.json"), placed.rows, placed.orphans),
        "notes": placed.notes + board_notes(seen, placed.rows),
    }
    if not args.dry_run:
        kept = {
            row["id"]: nudges[row["id"]]
            for row in placed.rows
            if row["stage"] in rules.NUDGE_KEEPING_STAGES and row["id"] in nudges
        }
        write_json(where / "board.json", board)
        write_json(where / "state.json", {"schema_version": SCHEMA_VERSION, "nudges": kept})
    return board


def read_reply(args: argparse.Namespace) -> JsonObject:
    path = Path(args.message_file)
    try:
        data = path.read_bytes()
    except OSError as error:
        raise ShowtimeError(f"could not read `{path}`: {error}") from error
    if len(data) > MAX_MESSAGE_BYTES:
        raise ShowtimeError(f"`{path}` is larger than {MAX_MESSAGE_BYTES} bytes")
    return {"schema_version": SCHEMA_VERSION, "status": "ok"} | replies.parse_request(data.decode("utf-8", "replace"))


def available_board(board: JsonObject) -> str | None:
    if board.get("status") != "ok" or board.get("schema_version") != SCHEMA_VERSION:
        return "there is no saved board; run `board` first"
    if int(time.time()) - rules.integer_value(board.get("checked_at_epoch") or 0, "checked_at_epoch") > MAX_BOARD_AGE:
        return "the saved board is older than fifteen minutes; run `board` again"
    return None


def cleared_entry(board: Mapping[str, object], number: int, head: str, allow_held: bool) -> JsonObject | None:
    lists = ["train", "held"] if allow_held else ["train"]
    return next(
        (
            entry
            for key in lists
            for entry in object_list_value(board.get(key), key)
            if entry["number"] == number and entry["head_oid"] == head
        ),
        None,
    )


def record_nudge(args: argparse.Namespace) -> JsonObject:
    where = state_dir(args.state_dir)
    board = as_object(read_json(where / "board.json"))
    if board.get("schema_version") != SCHEMA_VERSION:
        raise ShowtimeError("there is no saved board for this delivery")
    for row in object_list_field(board, "workspaces"):
        move = as_object(row["move"])
        if move.get("message_id") != args.message_id:
            continue
        nudges = read_nudges(where)
        workspace_id = string_value(row["id"], "id")
        previous = as_object(nudges.get(workspace_id))
        if previous.get("message_id") != args.message_id:
            nudges[workspace_id] = object_value(move["nudge"], "nudge") | {
                "message_id": args.message_id,
                "at": int(time.time()),
            }
            write_json(where / "state.json", {"schema_version": SCHEMA_VERSION, "nudges": nudges})
        return {"schema_version": SCHEMA_VERSION, "status": "ok", "message_id": args.message_id}
    raise ShowtimeError("the saved board does not contain this delivery")


def archive_check(args: argparse.Namespace) -> JsonObject:
    board = as_object(read_json(state_dir(args.state_dir) / "board.json"))
    if problem := available_board(board):
        raise ShowtimeError(problem)
    planned = next((row for row in object_list_field(board, "workspaces") if row["id"] == args.workspace), None)
    if not planned or as_object(planned["move"]).get("kind") != "archive":
        raise ShowtimeError("the saved board does not clear this workspace for archiving")
    current = reads.load_conductor(Path(args.conductor))
    workspace = next((row for row in current["workspaces"] if row["id"] == args.workspace), None)
    if not workspace or workspace["state"] != "ready" or workspace["id"] == current["self_workspace"]:
        raise ShowtimeError("the workspace is no longer available for archiving")
    if any(
        session["workspace_id"] == args.workspace and not session["archived"] and session["state"] != "idle"
        for session in current["sessions"]
    ):
        raise ShowtimeError("the workspace has a chat that is no longer idle")
    checkout = reads.workspace_git(workspace["path"], string_value(board["base_oid"], "base_oid"))
    planned_pr = object_value(planned["pr"], "pr")
    if checkout["dirty"] or checkout["head"] != planned_pr["head_oid"] or checkout["branch"] != planned["branch"]:
        raise ShowtimeError("the workspace checkout changed since the archive plan")
    return {"schema_version": SCHEMA_VERSION, "status": "ok", "workspace": args.workspace}


def recheck(conductor_file: Path, number: int, idle_minutes: int, nudges: JsonObject) -> tuple[Snapshot, Placement]:
    """Read one open Pull Request and the workspaces on its branch again, and place only those."""
    conductor = reads.load_conductor(conductor_file)
    now = datetime.now(timezone.utc)
    repo, base_oid = read_repository()
    open_prs = [pr for pr in reads.open_pull_requests(repo["selector"]) if pr["number"] == number]
    branches = {pr["head_branch"] for pr in open_prs}
    conductor["workspaces"] = [ws for ws in conductor["workspaces"] if workspace_branch(ws) in branches]
    # A workspace on an open Pull Request's branch is never placed by a past one.
    seen = Snapshot(conductor, now, idle_minutes, nudges, repo, base_oid, open_prs, past={})
    return seen, place(seen)


def merge(args: argparse.Namespace) -> tuple[JsonObject, int]:
    """Recheck one cleared Pull Request and merge it synchronously with its head pinned."""
    where = state_dir(args.state_dir)
    board = as_object(read_json(where / "board.json"))

    def refused(message: str) -> tuple[JsonObject, int]:
        return {"schema_version": SCHEMA_VERSION, "status": "refused", "pr": args.pr, "message": message}, 1

    if problem := available_board(board):
        return refused(problem)
    approved = cleared_entry(board, args.pr, args.head, args.allow_held)
    if approved is None:
        return refused(f"the saved board does not clear Pull Request #{args.pr} at `{args.head}` for merging")
    idle_minutes = rules.integer_value(board["idle_minutes"], "idle_minutes")
    fresh, placed = recheck(Path(args.conductor), args.pr, idle_minutes, read_nudges(where))
    repo = fresh.repo
    if repo != board["repository"]:
        return refused("the repository, default branch, or merge method changed")
    current = cleared_entry({"train": placed.train, "held": placed.held}, args.pr, args.head, args.allow_held)
    if current is None:
        rows: list[shapes.WorkspaceRow | shapes.OrphanRow] = [*placed.rows, *placed.orphans]
        reasons = next(
            (
                row["reasons"]
                for row in rows
                if (pr := row["pr"]) is not None and pr["number"] == args.pr and pr["head_oid"] == args.head
            ),
            ["it is no longer open at the approved head"],
        )
        return refused(f"Pull Request #{args.pr} no longer passes the merge gate: {'; '.join(reasons)}")
    if current["workspace_id"] != approved["workspace_id"] or current.get("holds") != approved.get("holds"):
        return refused("the workspace or hold reasons changed")
    base = git("ls-remote", "--exit-code", "origin", f"refs/heads/{repo['default_branch']}").split()
    if not base or base[0] != fresh.base_oid:
        return refused("the default branch moved during verification")
    if current["workspace_id"] is not None:
        workspaces = reads.load_conductor(Path(args.conductor))["workspaces"]
        workspace = next((row for row in workspaces if row["id"] == current["workspace_id"]), None)
        if workspace is None:
            return refused("the workspace disappeared during verification")
        checkout = reads.workspace_git(workspace["path"], fresh.base_oid)
        if checkout["dirty"] or checkout["head"] != args.head or checkout["branch"] != workspace["branch"]:
            return refused("the workspace checkout changed during verification")
    if problem := available_board(board):
        return refused(problem)
    # Validate the saved lists before GitHub can merge the Pull Request.
    for key in ("train", "held"):
        board[key] = [entry for entry in object_list_value(board.get(key) or [], key) if entry.get("number") != args.pr]
    method, name, host = repo["merge_method"], repo["name_with_owner"], repo["host"]
    # The synchronous endpoint cannot queue a merge or enable auto-merge.
    command = [
        "gh",
        "api",
        "--hostname",
        host,
        "--method",
        "PUT",
        f"repos/{name}/pulls/{args.pr}/merge",
        "-f",
        f"sha={args.head}",
        "-f",
        f"merge_method={method}",
    ]
    merged = run(command, reads.NETWORK_TIMEOUT)
    document = {"schema_version": SCHEMA_VERSION, "pr": args.pr, "url": current["url"], "method": method}
    try:
        response: object = json.loads(merged.stdout)
    except ValueError:
        response = None
    if merged.returncode == 0 and isinstance(response, dict) and response.get("merged") is True:
        write_json(where / "board.json", board)
        return document | {"status": "ok", "outcome": "merged"}, 0
    message = tail(merged.stderr) or (response.get("message") if isinstance(response, dict) else None)
    if not message:
        message = "GitHub did not confirm a synchronous merge"
    return document | {"status": "failed", "message": message}, 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="showtime.py", description=(__doc__ or "").split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    board = commands.add_parser("board", help="place every workspace on a stage and plan the next moves")
    board.add_argument(
        "--conductor", required=True, help="JSON file with Conductor's workspaces, sessions, and sections"
    )
    board.add_argument("--state-dir", help="where the board and command counts are kept")
    board.add_argument("--idle-minutes", type=int, default=DEFAULT_IDLE_MINUTES, help="how long a chat must be idle")
    board.add_argument("--dry-run", action="store_true", help="save nothing, so nothing can merge from this board")
    reply = commands.add_parser("reply", help="read one chat message as a decision request")
    reply.add_argument("--message-file", required=True, help="file holding the chat's last message")
    merging = commands.add_parser("merge", help="merge one Pull Request the saved board cleared")
    merging.add_argument("--conductor", required=True, help="fresh Conductor records for the merge gate")
    merging.add_argument("--pr", type=int, required=True, help="Pull Request number")
    merging.add_argument("--head", required=True, help="head commit the board saw")
    merging.add_argument("--allow-held", action="store_true", help="also accept a Pull Request the board held")
    merging.add_argument("--state-dir", help="where the board is kept")
    recording = commands.add_parser("record-nudge", help="record a command Conductor accepted")
    recording.add_argument("--message-id", required=True)
    recording.add_argument("--state-dir")
    archiving = commands.add_parser("archive-check", help="recheck one workspace approved for archiving")
    archiving.add_argument("--conductor", required=True)
    archiving.add_argument("--workspace", required=True)
    archiving.add_argument("--state-dir")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    document: Mapping[str, object]
    try:
        if args.command == "board":
            if args.idle_minutes < 0:
                raise ShowtimeError("`--idle-minutes` must not be negative")
            document, code = make_board(args), 0
        elif args.command == "reply":
            document, code = read_reply(args), 0
        elif args.command == "record-nudge":
            document, code = record_nudge(args), 0
        elif args.command == "archive-check":
            document, code = archive_check(args), 0
        else:
            if not reads.OID_RE.fullmatch(args.head):
                raise ShowtimeError("`--head` must be a full commit id")
            document, code = merge(args)
    except (ShowtimeError, AtomicWriteError, JsonShapeError) as error:
        document, code = {"schema_version": SCHEMA_VERSION, "status": "error", "message": str(error)}, 1
    print(json.dumps(document, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.exit(main())
