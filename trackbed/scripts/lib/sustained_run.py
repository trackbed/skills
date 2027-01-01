"""State and clock of a sustained run, shared by its helper and the Stop hook.

`skills/workflow:sustain-work/scripts/run.py` writes `state.json`. The
`sustained-run` hook only reads it, and keeps its own counters in `hook.json`
so that the two never overwrite each other.

The hook imports this module, so it must run on Python 3.8.
"""

from __future__ import annotations

import json
import os
import tempfile
from typing import TypedDict, cast

RUNS_DIR = os.path.join(".context", "sustained-runs")
STATE_FILE = "state.json"
HOOK_FILE = "hook.json"
# A state file is a few hundred short records. Anything larger is not one.
MAX_STATE_BYTES = 4 * 1024 * 1024
# Finishing within this share of the budget counts as using it.
FINISH_TOLERANCE = 0.05
# Longer silence after the end of a turn is time the session was not running.
RESUME_GAP = 10 * 60
# Session variables each host sets for the commands it runs. A host started from
# the other one's shell inherits both, so a run records every value it sees.
SESSION_VARIABLES = ("CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID")


class Item(TypedDict):
    id: int
    stage: str
    title: str
    why: str
    status: str
    result: str | None
    evidence: list[str]
    added_at: float
    closed_at: float | None


class Wait(TypedDict):
    kind: str
    reason: str
    start: float
    end: float | None


class Discovery(TypedDict):
    angle: str
    found: list[int]
    at: float


class Checkpoint(TypedDict):
    note: str
    next: str
    at: float


class Outcome(TypedDict):
    cause: str
    summary: str
    items_left_open: list[int]


class State(TypedDict):
    schema: int
    status: str
    outcome: Outcome | None
    task: str
    limits: str
    sessions: list[str]
    started_at: float
    updated_at: float
    finished_at: float | None
    budget_seconds: int
    progress: int
    items: list[Item]
    waits: list[Wait]
    discovery: list[Discovery]
    checkpoints: list[Checkpoint]


class HookCounters(TypedDict):
    marker: str
    idle: int
    blocks: int
    released: bool
    waiting: bool
    last_at: float


def read_object(path: str) -> dict[str, object]:
    """Read a JSON object from a regular file, or return an empty one."""
    try:
        if os.path.islink(path) or not os.path.isfile(path) or os.path.getsize(path) > MAX_STATE_BYTES:
            return {}
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError, RecursionError):
        return {}
    return cast("dict[str, object]", data) if isinstance(data, dict) else {}


def write_object(path: str, data: State | HookCounters) -> None:
    """Replace a JSON file in one step, so a reader never sees half of it."""
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".write-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def runs_directory(start: str) -> str | None:
    """Find the runs directory of `start` or its nearest parent, up to the Git root."""
    current = os.path.realpath(start)
    while True:
        context = os.path.join(current, ".context")
        candidate = os.path.join(current, RUNS_DIR)
        if os.path.isdir(candidate) and not os.path.islink(context) and not os.path.islink(candidate):
            return candidate
        parent = os.path.dirname(current)
        if parent == current or os.path.exists(os.path.join(current, ".git")):
            return None
        current = parent


def read_counters(run: str) -> HookCounters:
    """Read what the Stop hook counted, or zeros when it has not blocked yet."""
    empty: HookCounters = {
        "marker": "",
        "idle": 0,
        "blocks": 0,
        "released": False,
        "waiting": False,
        "last_at": 0.0,
    }
    saved = read_object(os.path.join(run, HOOK_FILE))
    return cast(HookCounters, saved) if saved.keys() == empty.keys() else empty


def list_runs(directory: str) -> list[tuple[str, State]]:
    """Return every readable run as (path, state), newest first."""
    runs = []
    for name in sorted(os.listdir(directory), reverse=True):
        path = os.path.join(directory, name)
        if name.startswith(".") or os.path.islink(path):
            continue
        state = read_object(os.path.join(path, STATE_FILE))
        if state.get("schema") == 1:
            runs.append((path, cast(State, state)))
    return runs


def open_wait(state: State) -> Wait | None:
    waits = state["waits"]
    return waits[-1] if waits and waits[-1]["end"] is None else None


def checkpoint_interval(state: State) -> float:
    return min(3600, max(900, state["budget_seconds"] / 12))


def last_activity(state: State, hook: HookCounters) -> float:
    return max(state["updated_at"], hook["last_at"])


def silence_limit(state: State, hook: HookCounters) -> float:
    """Return how long the run may record nothing before the session counts as not running."""
    wait = open_wait(state)
    if wait and wait["kind"] == "blocked":
        return float("inf")
    limit = 2 * checkpoint_interval(state)
    if hook["last_at"] < state["updated_at"]:
        return limit
    if wait and hook["waiting"]:
        # The host wakes the session when the job ends, so silence is expected for longer.
        return 2 * limit
    return RESUME_GAP if hook["released"] else limit


def is_silent(state: State, hook: HookCounters, now: float) -> bool:
    """Whether the session has probably stopped, so `resume` must account for the gap first."""
    return now - last_activity(state, hook) > silence_limit(state, hook)


def clock(state: State, now: float) -> dict[str, float]:
    """Split the seconds since the start by what the ledger recorded.

    `worked` is the time the run was open and not blocked or interrupted. It is
    an upper bound on active work: no record can prove what filled it.
    """
    end = state["finished_at"] or now
    totals = {"blocked": 0.0, "interrupted": 0.0, "automated": 0.0}
    for wait in state["waits"]:
        totals[wait["kind"]] += max(0.0, (wait["end"] or end) - wait["start"])
    elapsed = max(0.0, end - state["started_at"])
    worked = max(0.0, elapsed - totals["blocked"] - totals["interrupted"])
    remaining = max(0.0, state["budget_seconds"] - worked)
    return dict(totals, elapsed=elapsed, worked=worked, remaining=remaining)


def budget_used(state: State, now: float) -> bool:
    return clock(state, now)["remaining"] <= state["budget_seconds"] * FINISH_TOLERANCE


def duration(seconds: float) -> str:
    minutes = int(seconds // 60)
    return f"{minutes // 60}h {minutes % 60:02d}m" if minutes >= 60 else f"{minutes}m"
