"""Keep the session that owns a sustained run from ending its turn early.

`trackbed:workflow:sustain-work` records a time budget and a work ledger under
`.context/sustained-runs/`. While that run is active, this Stop hook sends the
agent back to work. It stays silent for every other session, and while the run
is blocked or waits for a background task that will wake the session.

It never blocks without end. It lets the turn end after `MAX_IDLE_BLOCKS`
blocks in a row without progress in the ledger, and after the same number of
blocks once the budget is used.

Codex hands the reason to the model as a user message, so the reason holds
only text from this file, the plugin's path, and numbers. It never repeats
ledger text.
"""

from __future__ import annotations

import json
import os
import sys
import time

from .core import EMPTY_RESPONSE, plugin_root
from .host import read_event

sys.path.insert(0, os.path.join(plugin_root(), "scripts", "lib"))
import sustained_run as library  # noqa: E402

MAX_IDLE_BLOCKS = 3
HELPER = os.path.join("skills", "workflow:sustain-work", "scripts", "run.py")


def owned_run(event: dict[str, object], session: str) -> tuple[str, library.State] | None:
    """Find the active run this session owns, wherever the session's shell is now."""
    seen = set()
    for start in (event.get("cwd"), os.environ.get("CLAUDE_PROJECT_DIR"), os.environ.get("CONDUCTOR_WORKSPACE_PATH")):
        directory = library.runs_directory(start) if isinstance(start, str) and start else None
        if directory is None or directory in seen:
            continue
        seen.add(directory)
        for path, state in library.list_runs(directory):
            if state["status"] == "active" and session in state["sessions"]:
                return path, state
    return None


def will_be_woken(event: dict[str, object]) -> bool:
    """Whether the host reports unfinished work that starts a new turn by itself."""
    return bool(event.get("background_tasks") or event.get("session_crons"))


def reason_text(state: library.State, now: float, used: bool, silent: float) -> str:
    # After a compaction the model may no longer know the helper, so the message names it.
    helper = f'python3 "{os.path.join(plugin_root(), HELPER)}"'
    if silent:
        return (
            f"The sustained run is still open, but nothing was recorded for {library.duration(silent)}. Run "
            f"`{helper} resume`, which takes that gap out of the worked time, and reread `NOTES.md` in the directory "
            "it prints. Then continue the work, or close the run with the same helper's `finish` command if the user "
            "asked to stop or the budget is used."
        )
    if used:
        return (
            "The sustained run has used its time budget but is still open. Verify the deliverable, close the run with "
            f"`{helper} finish --summary <outcome>`, and report the time it prints."
        )
    remaining = library.duration(library.clock(state, now)["remaining"])
    still_open = sum(item["status"] == "open" for item in state["items"])
    return (
        f"The sustained run is not finished: {remaining} of {library.duration(state['budget_seconds'])} remain and "
        f"{still_open} backlog items are open. A finished draft is a candidate to improve, not the end. Run "
        f"`{helper} status`, reread `NOTES.md` in the directory it prints, then take the most valuable open item, or "
        "look for more work from a new angle if none is open. Do not sleep, repeat finished work, or add filler. If "
        "the user asked to stop, you are blocked, or useful work is exhausted, record that with the same helper's "
        "`wait blocked` or `finish --early` command instead of ending the turn."
    )


def run(payload: bytes) -> str:
    event = read_event(payload)
    session = event.get("session_id")
    if event.get("hook_event_name") != "Stop" or not isinstance(session, str) or not session:
        return EMPTY_RESPONSE

    found = owned_run(event, session)
    if found is None:
        return EMPTY_RESPONSE
    path, state = found
    wait = library.open_wait(state)
    if wait and wait["kind"] == "blocked":
        return EMPTY_RESPONSE

    now = time.time()
    saved = library.read_counters(path)
    counters_file = os.path.join(path, library.HOOK_FILE)
    silent = library.is_silent(state, saved, now)
    # After a long gap the code below asks for `resume` instead, because updating `last_at` would hide the gap.
    if wait and not silent and will_be_woken(event):
        # Recorded so that `resume` can tell a session that waits from one that stopped.
        saved["released"], saved["waiting"], saved["last_at"] = False, True, now
        library.write_object(counters_file, saved)
        return EMPTY_RESPONSE

    last = library.last_activity(state, saved)
    # A gap is not work, so it must not use up the budget.
    used = library.budget_used(state, last if silent else now)
    # Once the budget is used, ledger progress no longer earns more blocks.
    marker = "used" if used else str(state["progress"])
    idle = saved["idle"] if saved["marker"] == marker else 0
    released = idle >= MAX_IDLE_BLOCKS
    counters: library.HookCounters = {
        "marker": marker,
        "idle": idle if released else idle + 1,
        "blocks": saved["blocks"] + (not released),
        "released": released,
        "waiting": silent and saved["waiting"],
        # Keep the time before a gap, because `resume` measures the gap from it.
        "last_at": saved["last_at"] if silent else now,
    }
    # Written before blocking: if the count cannot be kept, the hook must not block.
    library.write_object(counters_file, counters)
    if released:
        return EMPTY_RESPONSE
    return json.dumps({"decision": "block", "reason": reason_text(state, now, used, now - last if silent else 0)})
