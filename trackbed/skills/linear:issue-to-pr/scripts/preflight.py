#!/usr/bin/env python3
"""Deterministic preflight checks for trackbed:linear:issue-to-pr.

The skill keeps Linear lookups, the Linear state gate, and judgment calls. This helper owns the mechanical checks:

  args -- '<raw arguments>'                  Parse the skill arguments; create a private state file (`state_file`).
  capture --state-file PATH                  Check installed children, record branch, HEAD, status and in-progress Git
                                             operations, then apply the fresh (clean tree) or continue gate.
  check-branch --state-file PATH --branch B  Validate the Linear branch name, check for an existing Pull Request
                                             and branch conflicts, and in continue mode prove the resume state.
  cleanup --state-file PATH                  Remove this helper's state file once the preflight no longer needs it.

Each call prints one JSON document with `schema_version`, `command`, `status`, `reason`, and `message`. Exit codes:
0 `ok`; 1 `blocked` (a gate refused; `reason` names it); 2 `error` (invalid helper invocation or state file).
A Git or GitHub CLI failure is always a blocker, never evidence of absence.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn, TypedDict

if TYPE_CHECKING:
    Proc = subprocess.CompletedProcess[bytes]
Codes = tuple[int, ...]

PLUGIN_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
SKILLS_DIR = Path(__file__).resolve().parents[2]
RESOLVE_BASE = PLUGIN_SCRIPTS / "resolve-base.sh"
sys.path.insert(0, str(PLUGIN_SCRIPTS / "lib"))
from atomic_write import atomic_write  # noqa: E402
from git_operations import git_operations  # noqa: E402
from json_values import JsonObject, JsonShapeError, object_list_value, object_value  # noqa: E402
from review_process import noninteractive_environment, object_id_pattern, parse_ls_remote_ref, run_bounded  # noqa: E402
from skill_frontmatter import frontmatter_boolean_value, read_bounded_frontmatter  # noqa: E402

SCHEMA_VERSION = 1
STATE_TOOL = "trackbed:linear:issue-to-pr/preflight"
SUPPORTED_FLAGS = [
    "--continue",
    "--strict",
    "--cycles <1-5>",
    "--depth <balanced|full>",
    "--adversarial-review",
    "--launch-confirmed",
    "--ship",
    "--rebase|--no-rebase",
    "--implementation-model <model>",
    "--implementation-effort <level>",
    "--review-model <model>",
    "--review-effort <level>",
]
BOOLEAN_FLAGS = {
    "--continue": "continue_mode",
    "--strict": "strict_review",
    "--adversarial-review": "adversarial_review",
    "--launch-confirmed": "launch_confirmed",
    "--ship": "ship_mode",
}
MODEL_FLAGS = {"--implementation-model": "implementation_model", "--review-model": "review_model"}
EFFORT_FLAGS = {"--implementation-effort": "implementation_effort", "--review-effort": "review_effort"}
VALUE_FLAGS = ("--cycles", "--depth", *MODEL_FLAGS, *EFFORT_FLAGS)
# The user's base-drift answer, forwarded to trackbed:pr:fix-ci.
REBASE_FLAGS = ("--rebase", "--no-rebase")
DEFAULT_CYCLES = 2
DEPTHS = ("balanced", "full")
ISSUE_ID_RE = re.compile(r"[A-Za-z0-9]+-[0-9]+")
CYCLES_RE = re.compile(r"[1-5]")
MODEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]*")
# Supported levels depend on the selected model. The host checks availability before delegation.
EFFORT_RE = re.compile(r"[a-z][a-z0-9_-]*")
BRANCH_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*")
SAFE_STATE_PATH_RE = re.compile(r"/[A-Za-z0-9._/-]+")
ASCII_WHITESPACE_RE = re.compile(r"[ \t\n\r\f\v]+")
UNMERGED_CODES = frozenset({"DD", "AU", "UD", "UA", "DU", "AA", "UU"})
SNAPSHOT_KEYS = ("branch", "head", "status_entries", "git_operations")
# trackbed:linear:issue-implement recomputes the resume handoff with these exact, config-independent commands.
STATUS_ARGS = ("status", "--porcelain=v1", "-z", "--untracked-files=normal", "--no-renames")
COMMITTED_DIFF_ARGS = ("diff", "--name-only", "-z", "--no-renames")
ORIGIN_PREFIX = "refs/remotes/origin/"
PR_FIELDS = ("number", "url", "state", "headRefName", "headRefOid")
PR_STATES = frozenset({"OPEN", "CLOSED", "MERGED"})
NETWORK_TIMEOUT = 300
EXIT_CODES = {"ok": 0, "blocked": 1, "error": 2}


class Stop(Exception):
    """A gate refused (`blocked`) or the helper was invoked incorrectly (`error`)."""

    def __init__(self, reason: str, message: str, details: JsonObject | None = None, status: str = "blocked") -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message
        self.details = details or {}
        self.status = status


def usage_error(reason: str, message: str) -> Stop:
    return Stop(reason, message, status="error")


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise usage_error("usage", message)


def parse_arguments(raw: str) -> JsonObject:
    tokens = [token for token in ASCII_WHITESPACE_RE.split(raw) if token]
    parsed: JsonObject = {name: False for name in BOOLEAN_FLAGS.values()}
    parsed.update(dict.fromkeys(MODEL_FLAGS.values()))
    parsed.update(dict.fromkeys(EFFORT_FLAGS.values()))
    parsed.update(cycles=DEFAULT_CYCLES, cycles_explicit=False, depth=None, rebase_flag=None)
    seen: set[str] = set()
    positionals: list[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        index += 1
        if not token.startswith("-"):
            positionals.append(token)
            continue
        if token not in BOOLEAN_FLAGS and token not in VALUE_FLAGS and token not in REBASE_FLAGS:
            raise Stop("unknown_flag", f"Unknown flag {token!r}.", {"flag": token})
        if token in seen:
            raise Stop("duplicate_flag", f"{token} was supplied more than once.", {"flag": token})
        seen.add(token)
        if token in VALUE_FLAGS:
            value = tokens[index] if index < len(tokens) else ""
            index += 1
        if token in MODEL_FLAGS:
            if not MODEL_RE.fullmatch(value):
                raise Stop("model_value_invalid", f"{token} takes one model ID, alias, or inherit.", {"flag": token})
            parsed[MODEL_FLAGS[token]] = value
        elif token in EFFORT_FLAGS:
            if not EFFORT_RE.fullmatch(value):
                raise Stop("effort_value_invalid", f"{token} takes one lowercase reasoning level.", {"flag": token})
            parsed[EFFORT_FLAGS[token]] = value
        elif token == "--cycles":
            if not CYCLES_RE.fullmatch(value):
                raise Stop("cycles_value_invalid", "--cycles takes one ASCII digit from 1 to 5.", {"value": value})
            parsed.update(cycles=int(value), cycles_explicit=True)
        elif token == "--depth":
            if value not in DEPTHS:
                raise Stop("depth_value_invalid", "--depth takes `balanced` or `full`.", {"value": value})
            parsed["depth"] = value
        elif token in REBASE_FLAGS:
            if parsed["rebase_flag"] is not None:
                raise Stop("rebase_flags_conflict", "--rebase and --no-rebase cannot be combined.")
            parsed["rebase_flag"] = token
        else:
            parsed[BOOLEAN_FLAGS[token]] = True
    if not positionals:
        raise Stop("issue_id_missing", "Exactly one {TEAM}-{number} issue identifier is required.")
    if len(positionals) > 1:
        raise Stop("extra_positional", "Only one issue identifier is allowed.", {"positionals": positionals})
    if not ISSUE_ID_RE.fullmatch(positionals[0]):
        raise Stop("issue_id_invalid", "The issue identifier must match {TEAM}-{number}.", {"value": positionals[0]})
    if parsed["rebase_flag"] is not None and not parsed["ship_mode"]:
        raise Stop("rebase_requires_ship", f"{parsed['rebase_flag']} applies only with --ship.")
    parsed["issue_id"] = positionals[0].upper()
    return parsed


def run(argv: Sequence[str], root: Path | None, reason: str, timeout: int) -> Proc:
    env = noninteractive_environment(root)
    try:
        return run_bounded(list(argv), cwd=root, env=env, input=b"", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as error:
        raise Stop(reason, f"`{' '.join(argv[:3])}` could not run: {error}", {"command": list(argv)}) from error


def failure(reason: str, argv: Sequence[str], result: Proc, message: str = "") -> Stop:
    stderr = result.stderr.decode("utf-8", errors="replace").strip()
    summary = message or f"`{' '.join(argv[:3])}` failed with exit {result.returncode}."
    return Stop(reason, summary, {"command": list(argv), "exit_code": result.returncode, "stderr": stderr[-600:]})


def git(root: Path | None, *args: str, reason: str = "git_failed", ok: Codes = (0,), timeout: int = 60) -> Proc:
    argv = ["git", *args]
    result = run(argv, root, reason, timeout)
    if result.returncode not in ok:
        raise failure(reason, argv, result)
    return result


def decode(data: bytes, reason: str = "git_failed") -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise Stop(reason, "Command output is not valid UTF-8.") from error


def repository_root() -> Path:
    root = decode(git(None, "rev-parse", "--show-toplevel").stdout).rstrip("\n")
    if not root:
        raise Stop("git_failed", "The current directory is not inside a Git worktree.")
    return Path(root)


def repository_object_id_pattern(root: Path) -> re.Pattern[str]:
    object_format = decode(git(root, "rev-parse", "--show-object-format").stdout).strip()
    try:
        return object_id_pattern(object_format)
    except ValueError as error:
        raise Stop("git_failed", str(error)) from error


class Snapshot(TypedDict):
    branch: str | None
    head: str
    status_entries: list[dict[str, str]]
    git_operations: list[str]


def parse_status(raw: bytes) -> list[dict[str, str]]:
    if not raw:
        return []
    if not raw.endswith(b"\0"):
        raise Stop("git_failed", "git status returned an unterminated record.")
    records = raw[:-1].split(b"\0")
    entries: list[dict[str, str]] = []
    index = 0
    while index < len(records):
        record = records[index]
        index += 1
        if len(record) < 4 or record[2:3] != b" ":
            raise Stop("git_failed", "git status returned a malformed record.")
        xy = decode(record[:2])
        entry = {"xy": xy, "path": decode(record[3:])}
        if xy[0] in "RC":
            if index >= len(records):
                raise Stop("git_failed", "git status returned a rename without its source path.")
            entry["orig_path"] = decode(records[index])
            index += 1
        entries.append(entry)
    return entries


def status_paths(entries: list[dict[str, str]]) -> list[str]:
    return sorted({entry[key] for entry in entries for key in ("path", "orig_path") if key in entry})


def unmerged_paths(entries: list[dict[str, str]]) -> list[str]:
    return sorted(entry["path"] for entry in entries if entry["xy"] in UNMERGED_CODES)


def snapshot(root: Path, object_id: re.Pattern[str]) -> Snapshot:
    branch = decode(git(root, "branch", "--show-current").stdout).rstrip("\n")
    head_result = git(root, "rev-parse", "--quiet", "--verify", "HEAD^{commit}", ok=(0, 1))
    head = decode(head_result.stdout).strip()
    if head_result.returncode != 0 or not object_id.fullmatch(head):
        raise Stop("git_failed", "HEAD does not resolve to a commit.")
    status = git(root, *STATUS_ARGS).stdout
    entries = parse_status(status)
    try:
        operations = git_operations(root)
    except ValueError as error:
        raise Stop("git_failed", str(error)) from error
    return {"branch": branch or None, "head": head, "status_entries": entries, "git_operations": operations}


def optional_arg_matches(value: object, pattern: re.Pattern[str]) -> bool:
    return value is None or (isinstance(value, str) and pattern.fullmatch(value) is not None)


def state_continue_mode(raw: object) -> bool | None:
    if not isinstance(raw, dict):
        return None
    args: JsonObject = raw
    issue_id, cycles, continue_mode = args.get("issue_id"), args.get("cycles"), args.get("continue_mode")
    if not (
        isinstance(continue_mode, bool)
        and isinstance(issue_id, str)
        and ISSUE_ID_RE.fullmatch(issue_id) is not None
        and all(isinstance(args.get(key), bool) for key in BOOLEAN_FLAGS.values() if key != "continue_mode")
        and isinstance(args.get("cycles_explicit"), bool)
        and type(cycles) is int
        and 1 <= cycles <= 5
        and args.get("depth", None) in (None, *DEPTHS)
        and all(optional_arg_matches(args.get(key), MODEL_RE) for key in MODEL_FLAGS.values())
        and all(optional_arg_matches(args.get(key), EFFORT_RE) for key in EFFORT_FLAGS.values())
        and args.get("rebase_flag", None) in (None, *REBASE_FLAGS)
    ):
        return None
    return continue_mode


def write_state(path: str, state: JsonObject) -> None:
    try:
        atomic_write(Path(path), json.dumps(state, indent=2, sort_keys=True), mode=0o600)
    except OSError as error:
        raise usage_error("state_write_failed", f"Could not write the state file {path!r}: {error}") from error


def create_state(args_state: JsonObject) -> str:
    try:
        handle, path = tempfile.mkstemp(prefix="trackbed-issue-to-pr-", suffix=".json")
    except OSError as error:
        raise usage_error("state_write_failed", f"Could not create a state file: {error}") from error
    os.close(handle)
    if not SAFE_STATE_PATH_RE.fullmatch(path):
        os.unlink(path)
        raise usage_error("state_write_failed", "The state path has characters outside [A-Za-z0-9._/-]; set TMPDIR.")
    try:
        write_state(path, {"schema_version": SCHEMA_VERSION, "tool": STATE_TOOL, "args": args_state})
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(path)
        raise
    return path


def load_state(path: str) -> tuple[JsonObject, bool]:
    try:
        info = os.lstat(path)
        owner_ok = not hasattr(os, "geteuid") or info.st_uid == os.geteuid()
        if not os.path.isabs(path) or not stat.S_ISREG(info.st_mode) or not owner_ok:
            raise ValueError("not an absolute path to a regular file owned by the current user")
        with open(path, encoding="utf-8") as stream:
            state = object_value(json.load(stream), "state")
        continue_mode = state_continue_mode(state.get("args"))
        if continue_mode is None or state.get("schema_version") != SCHEMA_VERSION or state.get("tool") != STATE_TOOL:
            raise ValueError("unexpected state document")
    except (OSError, ValueError) as error:
        raise usage_error("state_invalid", f"State file {path!r} is unusable ({error}); rerun `args`.") from error
    return state, continue_mode


def command_args(raw: str) -> JsonObject:
    parsed = parse_arguments(raw)
    return {"message": "Arguments parsed.", "state_file": create_state(parsed), **parsed}


def check_child(directory: Path) -> None:
    """Check installed routing metadata without reading the skill body."""
    skill = directory / "SKILL.md"
    if not skill.is_file():
        raise ValueError("missing installed skill")
    fields = read_bounded_frontmatter(skill)
    description = fields.get("description")
    if fields.get("name") != directory.name or not isinstance(description, str) or not description.strip():
        raise ValueError("missing description or mismatched skill name")
    if frontmatter_boolean_value(fields, "disable-model-invocation") is not False:
        raise ValueError("missing or disabled model invocation")
    policy = directory / "agents" / "openai.yaml"
    try:
        with policy.open("rb") as stream:
            policy_bytes = stream.read(4097)
            lines = [line.partition(b"#")[0].rstrip() for line in policy_bytes.splitlines()]
            if len(policy_bytes) > 4096 or list(filter(None, lines)) != [
                b"policy:",
                b"  allow_implicit_invocation: true",
            ]:
                raise ValueError("explicit-only or unsupported agents/openai.yaml policy")
    except FileNotFoundError:
        if policy.is_symlink():
            raise


def check_children(arguments: JsonObject) -> list[str]:
    required = [
        "linear:issue-implement",
        "pr:review-convergence",
        "pr:gut-check",
        "pr:code-review",
        "pr:convention-review",
        "pr:overengineering-review",
        "code:refactor-opportunities",
        "verify:run",
    ]
    if arguments["ship_mode"]:
        required.extend(["workflow:cleanup-artifacts", "pr:create", "pr:fix-ci"])
    if arguments["adversarial_review"]:
        required.append("pr:adversarial-review")
    unavailable = []
    for name in required:
        directory = SKILLS_DIR / name
        try:
            check_child(directory)
        except (OSError, ValueError) as error:
            unavailable.append({"name": name, "path": str(directory / "SKILL.md"), "reason": str(error)})
    if unavailable:
        raise Stop("child_unavailable", "Required installed skills are not callable.", {"unavailable": unavailable})
    return required


def command_capture(options: argparse.Namespace) -> JsonObject:
    state, continue_mode = load_state(options.state_file)
    state.pop("capture", None)
    try:
        required = check_children(object_value(state["args"], "args"))
        root = repository_root()
        current = snapshot(root, repository_object_id_pattern(root))
        entries = current["status_entries"]
        result: JsonObject = {
            "required_children": required,
            "continue_mode": continue_mode,
            "entry_branch": current["branch"],
            "head": current["head"],
            "status_paths": status_paths(entries),
            "git_operations": current["git_operations"],
            "unmerged_paths": unmerged_paths(entries),
        }
        if current["git_operations"]:
            raise Stop("git_operation_in_progress", "Finish or abort the in-progress Git operation first.", result)
        if not continue_mode and entries:
            raise Stop("dirty_worktree", "A fresh run requires an empty git status; commit or stash first.", result)
        if continue_mode and current["branch"] is None:
            raise Stop("detached_head", "--continue requires a named current branch.", result)
        if continue_mode and result["unmerged_paths"]:
            raise Stop("unmerged_paths", "--continue refuses unmerged paths.", result)
        state["capture"] = {"repo_root": str(root), **current}
    except Stop:
        with contextlib.suppress(Stop):  # Persist the cleared capture but keep the gate's own reason.
            write_state(options.state_file, state)
        raise
    write_state(options.state_file, state)
    return {"message": "Entry state captured.", "status_entries": entries, **result}


def validate_branch_name(root: Path, branch: str) -> None:
    if not BRANCH_RE.fullmatch(branch):
        raise Stop("branch_name_invalid", "branchName is outside [A-Za-z0-9][A-Za-z0-9._/-]*.", {"branch": branch})
    git(root, "check-ref-format", "--branch", branch, reason="branch_ref_format_invalid")


def require_no_pull_request(root: Path, branch: str) -> None:
    argv = ["gh", "pr", "list", "--head", branch, "--state", "all", "--limit", "100", "--json", ",".join(PR_FIELDS)]
    result = run(argv, root, "gh_failed", NETWORK_TIMEOUT)
    if result.returncode != 0:
        raise failure("gh_failed", argv, result, "gh pr list failed; a CLI error is not evidence of absence.")
    try:
        decoded: object = json.loads(result.stdout.decode("utf-8"))
    except ValueError as error:
        raise Stop("gh_output_malformed", "gh pr list did not return JSON.") from error
    try:
        listed = object_list_value(decoded, "gh pr list")
    except JsonShapeError:
        listed = None
    if listed is None or not all(
        isinstance(state := item.get("state"), str) and state in PR_STATES and item.get("headRefName") == branch
        for item in listed
    ):
        raise Stop("gh_output_malformed", "gh pr list returned an unexpected shape.", {"output": str(decoded)[:600]})
    pulls = [{field: item.get(field) for field in PR_FIELDS} for item in listed]
    if any(pull["state"] == "OPEN" for pull in pulls):
        raise Stop("pull_request_open", f"An open Pull Request already uses {branch}.", {"pull_requests": pulls})
    if pulls:
        raise Stop("pull_request_closed", f"A closed or merged Pull Request used {branch}.", {"pull_requests": pulls})


def require_absent_remote_branch(root: Path, branch: str, object_id: re.Pattern[str]) -> None:
    ref = f"refs/heads/{branch}"
    output = git(root, "ls-remote", "--heads", "origin", ref, reason="ls_remote_failed", timeout=NETWORK_TIMEOUT).stdout
    try:
        existing = parse_ls_remote_ref(output, ref, object_id)
    except ValueError as error:
        raise Stop(
            "ls_remote_malformed",
            str(error),
            {"output": output.decode("utf-8", errors="replace")[:600]},
        ) from error
    if existing is not None:
        raise Stop("remote_branch_exists", f"origin already has {ref}.", {"ref": ref, "object_id": existing})


def resolve_base(root: Path) -> str:
    argv = [str(RESOLVE_BASE), "--strict", "--base-only", "--workbench", "--format", "json"]
    result = run(argv, root, "base_unresolved", NETWORK_TIMEOUT)
    if result.returncode != 0:
        reason = "base_fetch_failed" if result.returncode == 3 else "base_unresolved"
        raise failure(reason, argv, result, "Base resolution failed.")
    try:
        resolved = object_value(json.loads(decode(result.stdout, "base_unresolved")), "base resolution")
        base, ref = resolved["base_branch"], resolved["base_ref"]
    except (ValueError, KeyError) as error:
        raise Stop("base_unresolved", "resolve-base.sh returned malformed JSON.") from error
    if not isinstance(base, str) or not base or ref != ORIGIN_PREFIX + base:
        raise Stop("base_unresolved", "resolve-base.sh did not return an origin base branch.")
    return base


def prove_continuation(root: Path, captured: JsonObject, object_id: re.Pattern[str]) -> JsonObject:
    base = resolve_base(root)
    remote_ref = f"{ORIGIN_PREFIX}{base}"
    current = snapshot(root, object_id)
    fields: Mapping[str, object] = current
    changed = [key for key in SNAPSHOT_KEYS if fields[key] != captured[key]]
    if changed:
        raise Stop("worktree_changed", "The entry state changed after capture.", {"changed": changed})
    output = decode(git(root, "merge-base", "HEAD", remote_ref, reason="merge_base_unresolved").stdout)
    if not (output.endswith("\n") and object_id.fullmatch(output[:-1])):
        raise Stop("merge_base_unresolved", "git merge-base did not return exactly one full object ID.")
    base_commit = output[:-1]
    if git(root, "merge-base", "--is-ancestor", base_commit, "HEAD", ok=(0, 1)).returncode != 0:
        raise Stop("merge_base_not_ancestor", "The merge base is not an ancestor of HEAD.", {"commit": base_commit})
    diff = git(root, *COMMITTED_DIFF_ARGS, "--no-ext-diff", base_commit, "HEAD").stdout
    committed = sorted({decode(path) for path in diff.split(b"\0") if path})
    dirty = status_paths(current["status_entries"])
    if not committed and not dirty:
        raise Stop("no_local_changes", f"No committed or dirty path differs from origin/{base}.")
    return {
        "base_branch": base,
        "continue_base_commit": base_commit,
        "entry_head": captured["head"],
        "committed_paths": committed,
        "dirty_paths": dirty,
    }


def command_check_branch(options: argparse.Namespace) -> JsonObject:
    state, continue_mode = load_state(options.state_file)
    captured = state.get("capture")
    if not isinstance(captured, dict) or any(key not in captured for key in ("repo_root", *SNAPSHOT_KEYS)):
        raise usage_error("state_incomplete", "Run a successful `capture` with this state file first.")
    root = repository_root()
    if str(root) != captured["repo_root"]:
        raise Stop("repository_changed", "The worktree differs from the captured one.", {"current": str(root)})
    branch = options.branch
    validate_branch_name(root, branch)
    if continue_mode and captured["branch"] != branch:
        details = {"entry_branch": captured["branch"], "issue_branch": branch}
        raise Stop("continue_branch_mismatch", "--continue requires the entry branch to be the issue branch.", details)
    object_id = repository_object_id_pattern(root)
    require_no_pull_request(root, branch)
    require_absent_remote_branch(root, branch, object_id)
    if not continue_mode and os.environ.get("CONDUCTOR_IS_LOCAL") == "1" and branch != captured["branch"]:
        ref = f"refs/heads/{branch}"
        local_ref = git(root, "show-ref", "--verify", "--quiet", ref, ok=(0, 1))
        if local_ref.returncode == 0:
            raise Stop("local_branch_exists", f"{ref} already exists in this repository.", {"ref": ref})
    result: JsonObject = {
        "message": "The issue branch is valid and unpublished.",
        "issue_branch": branch,
        "continue_mode": continue_mode,
        "pull_requests": [],
        "remote_branch": "absent",
    }
    if continue_mode:
        result.update(prove_continuation(root, captured, object_id))
    return result


def command_cleanup(options: argparse.Namespace) -> JsonObject:
    load_state(options.state_file)  # Only ever delete this helper's own state document.
    try:
        os.unlink(options.state_file)
    except OSError as error:
        raise usage_error("state_cleanup_failed", f"Could not remove {options.state_file!r}: {error}") from error
    return {"message": "State file removed."}


def build_parser() -> argparse.ArgumentParser:
    parser = JsonArgumentParser(prog="preflight.py", description="Preflight checks for trackbed:linear:issue-to-pr.")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=JsonArgumentParser)
    commands.add_parser("args", help="parse the raw argument string given after --")
    capture = commands.add_parser("capture", help="record and gate the entry worktree state")
    capture.add_argument("--state-file", required=True)
    capture.set_defaults(handler=command_capture)
    check = commands.add_parser("check-branch", help="prove the Linear branch is valid and unpublished")
    check.add_argument("--state-file", required=True)
    check.add_argument("--branch", required=True)
    check.set_defaults(handler=command_check_branch)
    cleanup = commands.add_parser("cleanup", help="remove this helper's state file")
    cleanup.add_argument("--state-file", required=True)
    cleanup.set_defaults(handler=command_cleanup)
    return parser


def emit(command: str | None, status: str, body: JsonObject) -> int:
    payload: JsonObject = {"schema_version": SCHEMA_VERSION, "command": command, "status": status, "reason": None}
    payload.update(body)
    sys.stdout.write(json.dumps(payload, sort_keys=True) + "\n")
    return EXIT_CODES[status]


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    command = arguments[0] if arguments else None
    try:
        if command == "args":
            raw = arguments[2:] if arguments[1:2] == ["--"] else arguments[1:]
            body = command_args(" ".join(raw))
        else:
            options = build_parser().parse_args(arguments)
            body = options.handler(options)
    except Stop as stop:
        body = {"reason": stop.reason, "message": stop.message, "details": stop.details}
        if command == "args" and stop.status == "blocked":
            body["supported_flags"] = SUPPORTED_FLAGS
        return emit(command, stop.status, body)
    except Exception as error:  # Fail closed with one JSON document instead of a traceback.
        body = {"reason": "internal_error", "message": f"Unexpected helper failure: {error!r}", "details": {}}
        return emit(command, "error", body)
    return emit(command, "ok", body)


if __name__ == "__main__":
    sys.exit(main())
