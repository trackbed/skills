"""Hook: tell the user when a tool the plugin requires is missing, too old, or broken.

Decision: trackbed/docs/decisions/2026-12-22-session-start-tool-check.md

Runs on SessionStart (startup only, through the hooks.json matcher), and checks
at most once a day for each set of tool locations, because apps can start
sessions with different PATHs. The tools, minimum versions, and wording come from the
Required section of the setup skill's checker, so there is no second list.

The notice is a systemMessage. Conductor receives that message but does not
display it, so there the hook also adds context asking the model to pass the
notice on. When every tool works, the hook answers `{}`. It installs nothing.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import time

from .core import EMPTY_RESPONSE, plugin_root, read_json_file, resolve_path
from .update_check import json_field, lock_state, write_json_state

CHECK_INTERVAL_SECONDS = 86400
CHECKER_TIMEOUT_SECONDS = 5
PROBLEMS = {
    "missing": "is not on this session's PATH",
    "outdated": "is too old",
    "error": "is installed but does not run",
}


def recent_checks(state_file: str, now: int) -> list[dict[str, object]]:
    """Return the checks made within the interval. A malformed or future time drops the check."""
    checks = json_field(read_json_file(state_file), "checks")
    recent = []
    for check in checks if isinstance(checks, list) else []:
        checked_at = json_field(check, "checkedAt")
        if isinstance(checked_at, int) and 0 <= now - checked_at < CHECK_INTERVAL_SECONDS:
            recent.append(check)
    return recent


def already_checked(checks: list[dict[str, object]]) -> bool:
    """Report whether a recent check found every tool where this session finds it.

    A check that did not finish has no tools, so it matches every session.
    """
    for check in checks:
        tools = check.get("tools")
        if isinstance(tools, dict) and all(shutil.which(name) == path for name, path in tools.items()):
            return True
    return False


def run_checker(bash: str) -> bytes:
    """Return the checker's JSON report, or nothing when it fails or exceeds the time limit."""
    checker = os.path.join(plugin_root(), "skills", "setup", "scripts", "check-environment.sh")
    # A version probe can start a tool manager that hangs. Its own process group
    # lets the timeout stop the probe too, not only Bash.
    process = subprocess.Popen(
        [bash, checker, "--required", "--json"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        output, _ = process.communicate(timeout=CHECKER_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        return b""
    return output if process.returncode == 0 else b""


def describe_problems(report: object) -> list[str]:
    """Return one line for each required tool that is missing, too old, or broken."""
    tools = json_field(report, "required")
    lines = []
    for tool in tools if isinstance(tools, list) else []:
        problem = PROBLEMS.get(tool["status"])
        if problem:
            found = f" ({tool['version']})" if tool["version"] else ""
            effect = f"Without a working copy, {tool['impact']}."
            lines.append(f"{tool['name']}{found} {problem}. {effect} {tool['install']}.")
    return lines


def response(lines: list[str]) -> str:
    # Codex starts a skill with `$`. Only the Claude Code plugin has this manifest.
    claude_code = os.path.isfile(os.path.join(plugin_root(), ".claude-plugin", "plugin.json"))
    prefix = "/" if claude_code else "$"
    notice = "\n".join(
        [
            "trackbed needs a tool that this session cannot use:",
            *lines,
            "If it is already installed, add it to the PATH of the app that starts your sessions. "
            f"Run {prefix}trackbed:setup for the full check, "
            f"or {prefix}trackbed:hooks:toggle tool-check disable to stop this notice.",
        ]
    )
    output: dict[str, object] = {"systemMessage": notice}
    if os.environ.get("CONDUCTOR_WORKSPACE_PATH"):
        output["hookSpecificOutput"] = {
            "hookEventName": "SessionStart",
            "additionalContext": (
                f"{notice}\n\nConductor does not show this notice to the user. Do the user's task as usual, "
                "and end your final message with one or two sentences that name the tool, what does not work "
                "without it, and how to install it. Do not install it unless the user asks."
            ),
        }
    return json.dumps(output, ensure_ascii=False, separators=(",", ":"))


def run(payload: bytes) -> str:
    """Return the notice, or an empty response when nothing is wrong or no check is due."""
    state_file = resolve_path("TRACKBED_TOOL_CHECK_FILE", "XDG_STATE_HOME", ".local/state", "tool-check.json")
    now = int(time.time())
    bash = shutil.which("bash")
    if not state_file or not bash or already_checked(recent_checks(state_file, now)):
        return EMPTY_RESPONSE
    lock = lock_state(state_file)
    if lock is None:
        return EMPTY_RESPONSE
    try:
        # Another session may have finished its check before this one got the lock.
        checks = recent_checks(state_file, now)
        if already_checked(checks):
            return EMPTY_RESPONSE
        # Recorded first, so a check that fails or is cut short is not repeated in every chat.
        write_json_state(state_file, {"checks": [*checks, {"checkedAt": now, "tools": {}}]})
        output = run_checker(bash)
        if not output:
            return EMPTY_RESPONSE
        report = json.loads(output)
        lines = describe_problems(report)
        tools = {tool["name"]: shutil.which(tool["name"]) for tool in report["required"]}
        write_json_state(state_file, {"checks": [*checks, {"checkedAt": now, "tools": tools}]})
    finally:
        os.close(lock)
    return response(lines) if lines else EMPTY_RESPONSE
