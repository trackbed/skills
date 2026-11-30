"""Shared hook runtime: settings, state and config paths, toggles, and I/O.

The path lookup and the enabled check match `scripts/lib/trackbed-paths.sh`
and `hooks/lib/check-enabled.sh`, which the Bash hooks still use, so a Bash
hook and a Python hook always agree on which file they read.
`tests/python/test_hook_runtime.py` compares both implementations.
"""

from __future__ import annotations

# Only os and sys load at startup: every prompt and tool call can start a hook,
# so heavier modules are imported where a hook first needs them.
import os
import sys

EMPTY_RESPONSE = "{}"


def plugin_root() -> str:
    """Return the installed plugin directory.

    Hosts export `CLAUDE_PLUGIN_ROOT` to hook commands. Without it, fall back
    to the directory this file is installed in: `<root>/hooks/lib/hook_runtime`.
    """
    root = os.environ.get("CLAUDE_PLUGIN_ROOT", "")
    if root:
        return root
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def setting(name: str, default: str = "") -> str:
    """Read a `TRACKBED_*` setting, then its pre-1.0.0 `KRAMME_*` name.

    Empty values count as unset, as in `trackbed_setting`.
    """
    legacy_name = "KRAMME_" + name[len("TRACKBED_") :]
    return os.environ.get(name) or os.environ.get(legacy_name) or default


def resolve_path(
    override_var: str,
    xdg_var: str,
    xdg_default_subdir: str,
    filename: str,
    legacy_path: str | None = None,
) -> str | None:
    """Resolve a state or config file like `resolve_trackbed_path`.

    Precedence: the override setting, then `<XDG base>/trackbed/<filename>`,
    where the XDG base falls back to `$HOME/<xdg_default_subdir>`. While that
    file does not exist, an existing pre-1.0.0 `kramme-cc-workflow/` file and
    then an existing `legacy_path` win. Returns None when neither the XDG base
    nor `HOME` is set and no override or legacy file applies, so callers never
    write to a path relative to the current directory.
    """
    override = setting(override_var)
    if override:
        return override

    xdg_base = os.environ.get(xdg_var, "")
    if not xdg_base:
        home = os.environ.get("HOME", "")
        if not home:
            if legacy_path and os.path.isfile(legacy_path):
                return legacy_path
            return None
        xdg_base = f"{home}/{xdg_default_subdir}"

    default_path = f"{xdg_base}/trackbed/{filename}"
    previous_path = f"{xdg_base}/kramme-cc-workflow/{filename}"
    if os.path.isfile(default_path):
        return default_path
    if os.path.isfile(previous_path):
        return previous_path
    if legacy_path and os.path.isfile(legacy_path):
        return legacy_path
    return default_path


def hook_state_file() -> str | None:
    """Return the hook toggle state file, like `resolve_hook_state_file`."""
    return resolve_path(
        "TRACKBED_HOOK_STATE_FILE",
        "XDG_STATE_HOME",
        ".local/state",
        "hook-state.json",
        f"{plugin_root()}/hooks/hook-state.json",
    )


def read_json_file(path: str | None) -> object:
    """Read JSON from a regular file, or return None if it cannot be read."""
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            import json

            return json.load(handle)
    except (OSError, ValueError, RecursionError):
        return None


def is_hook_enabled(hook_name: str) -> bool:
    """Only a readable toggle state with the hook in its disabled array disables it."""
    state = read_json_file(hook_state_file())
    disabled = state.get("disabled") if isinstance(state, dict) else None
    return not (isinstance(disabled, list) and hook_name in disabled)


def read_input(*, discard: bool = False) -> bytes:
    """Read the payload, or drain ignored input without buffering it."""
    stdin = sys.stdin
    if stdin is None or stdin.isatty():
        return b""
    try:
        if not discard:
            return stdin.buffer.read()
        while stdin.buffer.read(64 * 1024):
            pass
    except OSError:
        pass
    return b""


def strip_trailing_newlines(data: bytes) -> bytes:
    """Drop trailing newlines, as Bash command substitution does."""
    return data.rstrip(b"\n")


def emit(text: str) -> None:
    """Print one hook response line as UTF-8, whatever the locale."""
    try:
        sys.stdout.buffer.write(text.encode("utf-8", "surrogateescape") + b"\n")
        sys.stdout.flush()
    except (BrokenPipeError, ValueError):
        pass
