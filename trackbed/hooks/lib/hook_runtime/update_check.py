"""Hook: tell the user when a newer plugin version is available, and name the
new version once after an update.

Decision: trackbed/docs/decisions/2026-10-28-plugin-update-notices.md

Runs on SessionStart (startup only, through the hooks.json matcher). Its only
output is a JSON systemMessage, which the host shows to the user; plain stdout
or additionalContext would go into the model's context instead.

At most once a day it fetches the plugin manifest from the default branch,
where only release Pull Requests bump the version. The fetch is synchronous and
bounded because a background hook's systemMessage is never shown to the user.
Every failure ends in a silent `{}`.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time

from .core import EMPTY_RESPONSE, plugin_root, read_json_file, resolve_path

PLUGIN_NAME = "trackbed"
LATEST_MANIFEST_URL = "https://raw.githubusercontent.com/trackbed/skills/main/trackbed/.claude-plugin/plugin.json"
CHANGELOG_URL = "https://github.com/trackbed/skills/blob/main/trackbed/CHANGELOG.md"
CHECK_INTERVAL_SECONDS = 86400
FETCH_TIMEOUT_SECONDS = 2

RELEASE_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
BREAKING_ENTRY = re.compile(r"- (\*\*)?breaking")
CLAUDE_CODE_UPDATE_HINT = (
    f"Run /plugin marketplace update {PLUGIN_NAME}, then /reload-plugins. "
    "Turning on auto-update in /plugin → Marketplaces keeps it current."
)
CODEX_UPDATE_HINT = (
    f"For Git marketplace installs, run codex plugin marketplace upgrade {PLUGIN_NAME}, "
    f"then codex plugin add {PLUGIN_NAME}@{PLUGIN_NAME}. "
    "For local/checkout installs (including npx), rerun your original install command. "
    "Restart Codex after updating."
)


def release_version(value: object) -> str:
    return value if isinstance(value, str) and RELEASE_VERSION.fullmatch(value) else ""


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def version_newer(left: str, right: str) -> bool:
    """Report whether release version `left` is newer than release version `right`."""
    return version_key(left) > version_key(right)


def json_field(document: object, key: str) -> object:
    return document.get(key) if isinstance(document, dict) else None


def count_breaking_changes(changelog: str, after: str, through: str) -> int:
    """Count changelog entries marked breaking in releases after `after`, up to and including `through`."""
    count = 0
    counting = False
    with open(changelog, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith("## ["):
                fields = line.split()
                version = re.sub(r"\].*$", "", fields[1][1:]) if len(fields) > 1 else ""
                counting = (
                    bool(release_version(version))
                    and version_newer(version, after)
                    and not version_newer(version, through)
                )
            elif counting and BREAKING_ENTRY.match(line.lower()):
                count += 1
    return count


def breaking_note(root: str, seen: str, installed: str) -> str:
    changelog = os.path.join(root, "CHANGELOG.md")
    if not os.path.isfile(changelog):
        return ""
    try:
        count = count_breaking_changes(changelog, seen, installed)
    except OSError:
        return ""
    if count == 0:
        return ""
    if count == 1:
        return " (1 breaking change)"
    return f" ({count} breaking changes)"


def read_state(state_file: str) -> tuple[int, str, str]:
    """Return checkedAt, latestVersion, and seenVersion; malformed fields read as unset."""
    state = read_json_file(state_file)
    checked_at = json_field(state, "checkedAt")
    if isinstance(checked_at, str) and checked_at.isascii() and checked_at.isdigit():
        checked_at = int(checked_at)
    if not isinstance(checked_at, int) or isinstance(checked_at, bool) or checked_at < 0:
        checked_at = 0
    return (
        checked_at,
        release_version(json_field(state, "latestVersion")),
        release_version(json_field(state, "seenVersion")),
    )


def write_json_state(state_file: str, state: dict[str, object]) -> None:
    """Replace the state file in one step. A write failure keeps the old file and is ignored."""
    temporary = f"{state_file}.{os.getpid()}"
    try:
        os.makedirs(os.path.dirname(state_file) or ".", exist_ok=True)
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(state, handle)
            handle.write("\n")
        os.replace(temporary, state_file)
    except OSError:
        try:
            os.unlink(temporary)
        except OSError:
            pass


def fetch_latest_version(curl: str) -> str:
    try:
        result = subprocess.run(
            [curl, "-fsSL", "--max-time", str(FETCH_TIMEOUT_SECONDS), LATEST_MANIFEST_URL],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if result.returncode != 0:
            return ""
        return release_version(json_field(json.loads(result.stdout), "version"))
    except (OSError, ValueError, RecursionError):
        return ""


def lock_state(state_file: str) -> int | None:
    """Take a non-blocking kernel lock on `<state_file>.lock`.

    The lock covers the entire read/check/write operation and the OS releases it
    when the process exits, even if the hook is killed. Competing startups get
    None and skip this run instead of delaying the session.
    """
    try:
        import fcntl

        os.makedirs(os.path.dirname(state_file) or ".", exist_ok=True)
        descriptor = os.open(f"{state_file}.lock", os.O_CREAT | os.O_RDWR, 0o600)
    except (ImportError, OSError):
        return None
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(descriptor)
        return None
    return descriptor


def run(payload: bytes) -> str:
    """Return the update notices, or an empty response when another session holds the state lock."""
    root = plugin_root()
    host = "claude-code"
    manifest = os.path.join(root, ".claude-plugin", "plugin.json")
    if not os.path.isfile(manifest):
        host = "codex"
        manifest = os.path.join(root, ".codex-plugin", "plugin.json")
    installed = release_version(json_field(read_json_file(manifest), "version"))
    if not installed:
        return EMPTY_RESPONSE

    state_file = resolve_path("TRACKBED_UPDATE_CHECK_FILE", "XDG_STATE_HOME", ".local/state", "update-check.json")
    if not state_file:
        return EMPTY_RESPONSE
    lock = lock_state(state_file)
    if lock is None:
        return EMPTY_RESPONSE
    try:
        return check_for_updates(root, host, installed, state_file)
    finally:
        os.close(lock)


def check_for_updates(root: str, host: str, installed: str, state_file: str) -> str:
    """Return the update notices and save the state.

    A failed fetch still counts as the check, so the next attempt waits for the full interval.
    """
    messages: list[str] = []
    checked_at, latest, seen = read_state(state_file)

    # seenVersion is the newest version a session has started with. It only moves
    # forward, so an older copy in another scope or project never triggers a notice.
    if not seen:
        seen = installed
    elif version_newer(installed, seen):
        note = breaking_note(root, seen, installed)
        messages.append(f"{PLUGIN_NAME} updated from {seen} to {installed}{note}. Changelog: {CHANGELOG_URL}")
        seen = installed

    update_hint = CODEX_UPDATE_HINT if host == "codex" else CLAUDE_CODE_UPDATE_HINT
    now = int(time.time())
    curl = shutil.which("curl")
    if (
        not os.environ.get("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC")
        and now - checked_at >= CHECK_INTERVAL_SECONDS
        and curl is not None
    ):
        checked_at = now
        fetched = fetch_latest_version(curl)
        if fetched:
            latest = fetched
            if version_newer(latest, installed):
                messages.append(
                    f"{PLUGIN_NAME} {latest} is available (you have {installed}). "
                    f"{update_hint} Changelog: {CHANGELOG_URL}"
                )

    write_json_state(state_file, {"checkedAt": checked_at, "latestVersion": latest, "seenVersion": seen})
    if not messages:
        return EMPTY_RESPONSE
    return json.dumps({"systemMessage": "\n".join(messages)}, ensure_ascii=False, separators=(",", ":"))
