#!/usr/bin/env python3
"""Keep the clock and work ledger of one sustained run.

Only this script writes `state.json`. It takes every time from the system
clock and refuses to close a run whose budget is unused, unless `--early`
names a cause that the ledger supports.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN / "scripts" / "lib"))
import sustained_run as library  # noqa: E402

STAGES = {
    "investigate": "first evidence for each question",
    "reproduce": "repeat the findings that matter from their source",
    "broaden": "cases, sources, or areas not covered yet",
    "challenge": "counterexamples and attempts to break the conclusion",
    "alternatives": "other explanations or approaches",
    "refine": "improve the deliverable",
    "verify": "check the deliverable independently",
}
MIN_BUDGET, MAX_BUDGET = 10 * 60, 24 * 3600
DRY_PASSES = 3


class RunError(Exception):
    """A request the ledger does not support."""


def parse_duration(text: str) -> int:
    match = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?", text.strip().lower())
    if not match or not any(match.groups()):
        raise RunError(f"use a duration such as 12h, 90m, or 1h30m, not {text!r}")
    seconds = int(match[1] or 0) * 3600 + int(match[2] or 0) * 60
    if not MIN_BUDGET <= seconds <= MAX_BUDGET:
        raise RunError("the budget must be between 10m and 24h")
    return seconds


def text(value: str, name: str, limit: int = 1000) -> str:
    value = " ".join(value.split())
    if not value or len(value) > limit:
        raise RunError(f"{name} must hold 1 to {limit} characters")
    return value


def sessions() -> list[str]:
    """Return the ID of the session that runs this script, or nothing when its host sets none.

    A host started from the other one's shell inherits that session's variable too. Only the converted Codex plugin
    has a Codex manifest, so this copy's own files tell which of the two IDs is current.
    """
    codex = (PLUGIN / ".codex-plugin" / "plugin.json").is_file()
    session = os.environ.get(library.CODEX_SESSION if codex else library.CLAUDE_SESSION)
    return [session] if session else []


def refuse_second_run(directory: str, chosen: str | None = None) -> None:
    """Refuse when this session owns an active run other than the chosen one."""
    mine = set(sessions())
    for path, state in library.list_runs(directory):
        if path != chosen and state["status"] == "active" and mine & set(state["sessions"]):
            raise RunError(f"this session already owns the active run {os.path.basename(path)}")


def project_root() -> Path:
    """Return the enclosing Git worktree, or the current directory outside one."""
    current = Path.cwd().resolve()
    return next((path for path in (current, *current.parents) if (path / ".git").exists()), current)


def save(path: str, state: library.State, now: float, progress: bool = False) -> None:
    state["updated_at"] = now
    # The Stop hook counts blocks between changes of this number, so bookkeeping alone must not raise it.
    state["progress"] += progress
    library.write_object(os.path.join(path, library.STATE_FILE), state)


def select(run: str | None, command: str) -> tuple[str, library.State]:
    """Pick the named run, else this session's active run.

    Without one, `status` and `resume` fall back to the only active run, then to the newest run. `resume` first
    falls back to this session's own finished run, so that repeating it never takes over another session's run.
    The other commands change only a run of this session, unless the host sets no session variable.
    """
    directory = library.runs_directory(os.getcwd())
    runs = library.list_runs(directory) if directory else []
    if run:
        runs = [entry for entry in runs if os.path.basename(entry[0]) == run]
    else:
        mine = set(sessions())
        active = [entry for entry in runs if entry[1]["status"] == "active"]
        owned = [entry for entry in runs if mine & set(entry[1]["sessions"])]
        own_active = [entry for entry in owned if entry[1]["status"] == "active"]
        if own_active:
            runs = own_active
        elif command == "resume":
            runs = owned[:1] or active or runs[:1]
        elif command == "status":
            runs = active or runs[:1]
        elif active and mine:
            raise RunError("this session owns no active run; `resume` takes over one that another session started")
        else:
            runs = active
    if not runs:
        raise RunError("no matching sustained run in this workspace")
    if len(runs) > 1:
        raise RunError("several runs are active; pass --run " + " or ".join(os.path.basename(p) for p, _ in runs))
    return runs[0]


def close_item(state: library.State, identifier: int, status: str, result: str, now: float) -> library.Item:
    for item in state["items"]:
        if item["id"] == identifier:
            if item["status"] != "open":
                raise RunError(f"item {identifier} is already {item['status']}")
            item["status"], item["result"], item["closed_at"] = status, result, now
            return item
    raise RunError(f"no item {identifier}")


def dry_passes(state: library.State) -> int:
    """Count discovery passes since the last one that found work or the last closed item."""
    count = 0
    closed = max((item["closed_at"] or 0 for item in state["items"]), default=0)
    for entry in reversed(state["discovery"]):
        if entry["found"] or entry["at"] < closed:
            break
        count += 1
    return count


def missing_stages(state: library.State) -> list[str]:
    closed = {item["stage"] for item in state["items"] if item["status"] != "open"}
    return [stage for stage in STAGES if stage not in closed]


def report(path: str, state: library.State, now: float) -> dict[str, object]:
    times = library.clock(state, now)
    hook = library.read_counters(path)
    counts = {status: sum(i["status"] == status for i in state["items"]) for status in ("open", "done", "dropped")}
    wait = library.open_wait(state)
    checked = max([state["started_at"], *(entry["at"] for entry in state["checkpoints"])])
    released = hook["released"] and hook["last_at"] >= state["updated_at"]
    active = state["status"] == "active"
    return {
        "run": os.path.basename(path),
        "directory": path,
        "status": state["status"],
        "outcome": state["outcome"],
        "task": state["task"],
        "limits": state["limits"],
        "started": time.strftime("%Y-%m-%d %H:%M:%S %z", time.localtime(state["started_at"])),
        "budget": library.duration(state["budget_seconds"]),
        "time": {name: library.duration(seconds) for name, seconds in times.items()},
        "time_note": "worked is the time the run was open, not proof of activity; automated is part of worked",
        "budget_used": library.budget_used(state, now),
        "waiting": wait and {"kind": wait["kind"], "reason": wait["reason"]},
        "checkpoint_due": active and now - checked >= library.checkpoint_interval(state),
        "last_checkpoint": state["checkpoints"][-1] if state["checkpoints"] else None,
        "items": counts,
        "open_items": [
            {key: item[key] for key in ("id", "stage", "title", "why")}
            for item in state["items"]
            if item["status"] == "open"
        ],
        "stages_without_closed_items": missing_stages(state),
        "dry_discovery_passes": dry_passes(state),
        "early_stops_refused": hook["blocks"],
        "needs_resume": active and (released or library.is_silent(state, hook, now)),
    }


def start(args: argparse.Namespace, now: float) -> tuple[str, library.State]:
    budget = parse_duration(args.budget)
    slug = args.name
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", slug):
        raise RunError("--name takes lowercase letters, digits, and hyphens")
    task = text(args.task, "--task", 4000)
    limits = text(args.limits, "--limits") if args.limits else "none stated"
    context = project_root() / ".context"
    directory = context / "sustained-runs"
    ignore = directory / ".gitignore"
    for target in (context, directory, ignore):
        if target.is_symlink():
            raise RunError(f"{target} must not be a symbolic link")
    directory.mkdir(parents=True, exist_ok=True)
    refuse_second_run(str(directory))
    # The ledger can hold private task details, so Git must ignore it in every repository.
    ignore.write_text("*\n", encoding="utf-8")
    path = directory / f"{time.strftime('%Y%m%d-%H%M%S', time.localtime(now))}-{slug}"
    path.mkdir(mode=0o700)
    state: library.State = {
        "schema": 1,
        "status": "active",
        "outcome": None,
        "task": task,
        "limits": limits,
        "sessions": sessions(),
        "started_at": now,
        "updated_at": now,
        "finished_at": None,
        "budget_seconds": budget,
        "progress": 0,
        "items": [],
        "waits": [],
        "discovery": [],
        "checkpoints": [],
    }
    save(str(path), state, now)
    return str(path), state


def resume(path: str, state: library.State, now: float) -> None:
    refuse_second_run(os.path.dirname(path), path)
    wait = library.open_wait(state)
    hook = library.read_counters(path)
    since = library.last_activity(state, hook)
    if wait and wait["kind"] == "blocked":
        wait["end"] = now
    else:
        # A session that the host will wake stays silent as designed, so only a longer gap is an interruption.
        waiting = wait and hook["waiting"] and hook["last_at"] >= state["updated_at"]
        if now - since > (library.silence_limit(state, hook) if waiting else library.RESUME_GAP):
            if wait:
                wait["end"] = since
            state["waits"].append({"kind": "interrupted", "reason": "session not running", "start": since, "end": now})
    state["sessions"] = sessions()
    save(path, state, now)
    hook["idle"], hook["released"], hook["waiting"] = 0, False, False
    library.write_object(os.path.join(path, library.HOOK_FILE), hook)


def finish(path: str, state: library.State, args: argparse.Namespace, now: float) -> None:
    summary = text(args.summary, "--summary", 2000)
    still_open = [item["id"] for item in state["items"] if item["status"] == "open"]
    if not library.budget_used(state, now):
        remaining = library.duration(library.clock(state, now)["remaining"])
        if not args.early:
            raise RunError(f"{remaining} remain; continue, or pass --early with the cause")
        if args.early in ("exhausted", "blocked") and still_open:
            raise RunError(f"items {still_open} are open; close each one, or drop it with the reason")
        wait = library.open_wait(state)
        if args.early == "blocked" and not (wait and wait["kind"] == "blocked"):
            raise RunError("record what blocks the run with `wait blocked` first")
        if args.early == "exhausted":
            missing, dry = missing_stages(state), dry_passes(state)
            if missing:
                raise RunError(f"no closed item covers these stages: {', '.join(missing)}")
            if dry < DRY_PASSES:
                raise RunError(f"{dry} of {DRY_PASSES} discovery passes in a row found nothing; try another angle")
    elif args.early:
        raise RunError("the budget is used; finish without --early")
    wait = library.open_wait(state)
    if wait:
        wait["end"] = now
    state["status"] = "finished"
    state["finished_at"] = now
    state["outcome"] = {"cause": args.early or "budget used", "summary": summary, "items_left_open": still_open}
    save(path, state, now, progress=True)


def change(path: str, state: library.State, args: argparse.Namespace, now: float) -> None:
    """Apply one ledger command to an active run."""
    if state["status"] != "active":
        raise RunError(f"run {os.path.basename(path)} is {state['status']}")
    if args.command == "resume":
        return resume(path, state, now)
    hook = library.read_counters(path)
    if library.is_silent(state, hook, now):
        # Saving would overwrite the time of the last activity, and the gap would count as worked.
        gap = library.duration(now - library.last_activity(state, hook))
        raise RunError(f"nothing was recorded for {gap}; run `resume` first, which takes that gap out of the time")
    if args.command == "finish":
        return finish(path, state, args, now)
    progress = args.command != "checkpoint"
    if args.command == "add":
        state["items"].append(
            {
                "id": len(state["items"]) + 1,
                "stage": args.stage,
                "title": text(args.title, "the title", 200),
                "why": text(args.why, "--why", 500),
                "status": "open",
                "result": None,
                "evidence": [],
                "added_at": now,
                "closed_at": None,
            }
        )
    elif args.command == "done":
        evidence = [text(entry, "--evidence", 500) for entry in args.evidence]
        close_item(state, args.item, "done", text(args.result, "--result"), now)["evidence"] = evidence
    elif args.command == "drop":
        close_item(state, args.item, "dropped", text(args.reason, "--reason"), now)
    elif args.command == "discover":
        angle = text(args.angle, "--angle", 300)
        found = sorted(set(args.found))
        unknown = set(found) - {item["id"] for item in state["items"]}
        if unknown:
            raise RunError(f"no item {min(unknown)}; add what the pass found before recording it")
        if not found and angle.casefold() in (entry["angle"].casefold() for entry in state["discovery"]):
            raise RunError("an earlier pass used this angle; try a different one")
        state["discovery"].append({"angle": angle, "found": found, "at": now})
    elif args.command == "wait":
        if library.open_wait(state):
            raise RunError("a wait is already open; close it with wait-end")
        reason = text(args.reason, "--reason")
        state["waits"].append({"kind": args.kind, "reason": reason, "start": now, "end": None})
    elif args.command == "wait-end":
        wait = library.open_wait(state)
        if not wait:
            raise RunError("no wait is open")
        wait["end"] = now
    elif args.command == "checkpoint":
        entry: library.Checkpoint = {
            "at": now,
            "note": text(args.note, "--note", 2000),
            "next": text(args.next, "--next", 500),
        }
        state["checkpoints"].append(entry)
    save(path, state, now, progress)


def parser() -> argparse.ArgumentParser:
    main_parser = argparse.ArgumentParser(description=__doc__)
    main_parser.add_argument("--run", help="run name, when several are active")
    commands = main_parser.add_subparsers(dest="command", required=True)

    command = commands.add_parser("start", help="start the clock")
    command.add_argument("--budget", required=True)
    command.add_argument("--name", required=True)
    command.add_argument("--task", required=True)
    command.add_argument("--limits", help="spending, permission, and confidentiality limits the user stated")

    commands.add_parser("status", help="print the clock, backlog, and gaps")
    commands.add_parser("resume", help="continue an interrupted run in this session")

    command = commands.add_parser("add", help="add a backlog item")
    command.add_argument("title")
    command.add_argument("--stage", required=True, choices=STAGES)
    command.add_argument("--why", required=True, help="what the result could change")

    command = commands.add_parser("done", help="close an item with its evidence")
    command.add_argument("item", type=int)
    command.add_argument("--result", required=True)
    command.add_argument("--evidence", required=True, action="append", help="path, URL, or command")

    command = commands.add_parser("drop", help="close an item that is not worth doing")
    command.add_argument("item", type=int)
    command.add_argument("--reason", required=True)

    command = commands.add_parser("discover", help="record a search for more work, after adding what it found")
    command.add_argument("--angle", required=True)
    command.add_argument("--found", type=int, action="append", default=[], help="id of an item this pass added")

    command = commands.add_parser("wait", help="record blocked time or an automated job")
    command.add_argument("kind", choices=("blocked", "automated"))
    command.add_argument("--reason", required=True)
    commands.add_parser("wait-end", help="end the open wait")

    command = commands.add_parser("checkpoint", help="record an assessment")
    command.add_argument("--note", required=True)
    command.add_argument("--next", required=True)

    command = commands.add_parser("finish", help="close the run")
    command.add_argument("--summary", required=True)
    command.add_argument("--early", choices=("exhausted", "blocked", "limit", "user"))
    return main_parser


def main() -> int:
    args = parser().parse_args()
    now = time.time()
    try:
        if args.command == "start":
            path, state = start(args, now)
        else:
            path, state = select(args.run, args.command)
            # Repeating `resume` on a finished run only reports it.
            if args.command != "status" and not (args.command == "resume" and state["status"] == "finished"):
                change(path, state, args, now)
    except KeyError as error:
        print(f"error: the ledger lacks {error}; it was edited or damaged", file=sys.stderr)
        return 1
    except (RunError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    result = report(path, state, now)
    if args.command in ("start", "resume"):
        # The hook can still be untrusted or unregistered. Only a refused stop proves that it runs.
        result["stop_hook"] = "will match this session if the host runs it" if state["sessions"] else "cannot match"
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
