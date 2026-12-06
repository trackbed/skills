#!/usr/bin/env python3
"""Prove that a `--ship` run published its Pull Request through `trackbed:pr:create`.

The PR shipping contract starts a guard before it hands publication to
`trackbed:pr:create`; `trackbed:pr:create` records a description receipt after it
validates the generated title and body; the contract verifies the created
Pull Request against that receipt. While the guard is active, the
`guard-pr-create` hook blocks a Pull Request creation command unless the
receipt matches the current `HEAD`.

Subcommands:

- ``begin --branch <name>`` starts the guard and prints its run ID.
- ``record --run-id <id> --title-file <file> --body-file <file>`` checks the
  publication payload and records the receipt for the current `HEAD`.
- ``verify --run-id <id> --pr <number>`` checks the ready-for-review Pull Request's
  branch, head, title, and body against the receipt, then ends the guard.
- ``end --run-id <id>`` removes the guard and receipt owned by that run.

State lives in the worktree's git directory, under ``trackbed/``, so it never
appears in the working tree and each worktree has its own. Keep the file names
and fields in step with ``hooks/lib/hook_runtime/guard_pr_create.py``.

Each subcommand prints ``KEY=value`` lines on success and exits 1 with a
one-line diagnostic on failure.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

GUARD_FILE = "trackbed/pr-publish-guard.json"
RECEIPT_FILE = "trackbed/pr-description-receipt.json"
TITLE_PATTERN = re.compile(
    r"^(feat|fix|refactor|docs|test|build|ci|chore|perf|style|revert)(\([a-z0-9][a-z0-9-]*\))?!?: .+$"
)
PLACEHOLDERS = ("[Brief description of changes]", "[Implementation approach]")
LINK_KEYWORDS = r"(?:closes|fixes|resolves|related to|refs|references)"
GH_TIMEOUT_SECONDS = 60
MAX_AGE_SECONDS = 24 * 60 * 60
ASSET_URL = r"https://github\.com/user-attachments/assets/[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
STAGED_IMAGE = re.compile(r"!\[([^\]\n]*)\]\((\./\.trackbed/pr-evidence/[^)\s]+)\)")


class GuardError(Exception):
    """A failed check, reported as one line with exit status 1."""


def git(*args: str) -> str:
    try:
        result = subprocess.run(
            ["git", *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=30,
            check=True,
        )
    except subprocess.CalledProcessError as error:
        detail = error.stderr.decode("utf-8", "replace").strip().splitlines()
        raise GuardError(f"git {' '.join(args)} failed: {detail[-1] if detail else error.returncode}") from error
    except (OSError, subprocess.SubprocessError) as error:
        raise GuardError(f"git {' '.join(args)} failed: {error}") from error
    return result.stdout.decode("utf-8", "replace")


def repo_state() -> tuple[str, str, str]:
    """Return the git directory, `HEAD` commit, and current branch."""
    lines = git("rev-parse", "--absolute-git-dir", "HEAD", "--symbolic-full-name", "HEAD").splitlines()
    if len(lines) != 3 or not lines[2].startswith("refs/heads/"):
        raise GuardError("HEAD is not on a branch.")
    return lines[0], lines[1], lines[2][len("refs/heads/") :]


def read_record(path: str) -> dict[str, object] | None:
    if not os.path.lexists(path):
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
    except (OSError, ValueError) as error:
        raise GuardError(f"Unable to read {path}: {error}") from error
    if not isinstance(record, dict):
        raise GuardError(f"Unable to read {path}: expected a JSON object.")
    return record


def write_record(path: str, record: dict[str, object]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    handle, temp_path = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(record, stream, sort_keys=True)
            stream.write("\n")
        os.replace(temp_path, path)
    except BaseException:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        raise


def remove(*paths: str) -> None:
    for path in paths:
        if os.path.lexists(path):
            os.unlink(path)


@contextmanager
def locked_guard(guard_path: str) -> Iterator[None]:
    """Serialize state changes and release the lock if the process exits."""
    os.makedirs(os.path.dirname(guard_path), exist_ok=True)
    with open(f"{guard_path}.lock", "a+b") as lock:
        try:
            if sys.platform == "win32":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise GuardError(f"Unable to lock the publish guard: {error}") from error
        yield


def expired_guard(guard: dict[str, object]) -> bool:
    started = guard.get("started_at")
    return isinstance(started, (int, float)) and time.time() - started > MAX_AGE_SECONDS


def require_owner(guard: dict[str, object] | None, run_id: str) -> dict[str, object]:
    if guard is None:
        raise GuardError("No publish guard is active.")
    if guard.get("run_id") != run_id:
        raise GuardError("The publish guard does not belong to this run.")
    return guard


def read_text(path: str, label: str) -> str:
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError) as error:
        raise GuardError(f"Unable to read the {label} file {path}: {error}") from error


def check_description(title: str, body: str, linear_issue: str | None) -> None:
    """Apply `trackbed:pr:create` Step 7.2's usable-output checks."""
    if "\n" in title or len(title) > 72 or not TITLE_PATTERN.match(title):
        raise GuardError("The title must be one Conventional Commits line of at most 72 characters.")
    if not body.strip():
        raise GuardError("The body is empty.")
    for placeholder in PLACEHOLDERS:
        if placeholder in body:
            raise GuardError(f"The body still holds the fallback placeholder {placeholder}.")
    if "MISSING REQUIREMENT:" in body:
        raise GuardError("The body holds an unresolved MISSING REQUIREMENT marker.")
    if linear_issue:
        issue = re.escape(linear_issue)
        url_prefix = r"https://linear\.app/[^/\s]+/issue/"
        link = re.compile(
            rf"(?im)^[ \t]*(?:[-*+][ \t]+)?{LINK_KEYWORDS}:?[ \t]+"
            rf"[\[<]?(?:{url_prefix})?{issue}(?=$|[\s\]>/?#).,])"
        )
        if not link.search(body):
            raise GuardError(
                f"The body has no closing or reference line for {linear_issue}, such as `Closes {linear_issue}`."
            )


def normalized_body(body: str) -> str:
    return body.replace("\r\n", "\n").rstrip(" \t\r\n")


def attachment_pattern(body: str, attach_file: str) -> str:
    """Allow only GitHub CLI rewrites of this payload's staged images and appended assets."""
    entries = read_text(attach_file, "attachment list").split("\0")
    attachments = {path: alt for path, _, alt in (entry.partition("#") for entry in entries if entry)}
    parts = []
    start = 0
    for image in STAGED_IMAGE.finditer(body):
        alt, path = image.groups()
        if path not in attachments:
            continue
        parts.append(re.escape(body[start : image.start()]))
        uploaded = rf"{re.escape(f'![{alt}](')}{ASSET_URL}\)"
        # A partial upload can leave the local reference until Step 8.4 strips it.
        stripped = re.escape(f"_{alt}_") if alt.strip() else ""
        parts.append(rf"(?:{uploaded}|{re.escape(image[0])}|{stripped})")
        start = image.end()
    parts.append(re.escape(body[start:]))

    escaped_alts = (alt.replace("\\", "\\\\") for alt in attachments.values())
    appended = {rf"{re.escape(f'![{alt}](')}{ASSET_URL}\)" if alt else ASSET_URL for alt in escaped_alts}
    if appended:
        parts.append(rf"(?:\n\n(?:{'|'.join(sorted(appended))})){{0,{len(attachments)}}}")
    return "".join(parts)


def begin(args: argparse.Namespace) -> list[str]:
    git_dir, _, branch = repo_state()
    if branch != args.branch:
        raise GuardError(f"The current branch is {branch}, not {args.branch}.")
    run_id = uuid.uuid4().hex
    guard_path = os.path.join(git_dir, GUARD_FILE)
    with locked_guard(guard_path):
        guard = read_record(guard_path)
        if guard is not None and not expired_guard(guard):
            raise GuardError(f"A publish guard is already active for {guard.get('branch')}.")
        remove(os.path.join(git_dir, RECEIPT_FILE))
        write_record(guard_path, {"version": 1, "branch": branch, "run_id": run_id, "started_at": time.time()})
    return ["PR_PUBLISH_GUARD=active", f"PR_PUBLISH_GUARD_RUN_ID={run_id}"]


def record(args: argparse.Namespace) -> list[str]:
    git_dir, head, branch = repo_state()
    title = read_text(args.title_file, "title").rstrip("\n")
    body = normalized_body(read_text(args.body_file, "body"))
    linear_issue = args.linear_issue.upper() if args.linear_issue else None
    check_description(title, body, linear_issue)
    receipt = {
        "version": 1,
        "branch": branch,
        "head": head,
        "run_id": args.run_id,
        "title": title,
        "body_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
    }
    if args.fallback_body_file:
        fallback = normalized_body(read_text(args.fallback_body_file, "fallback body"))
        check_description(title, fallback, linear_issue)
        receipt["fallback_body_sha256"] = hashlib.sha256(fallback.encode("utf-8")).hexdigest()
        receipt["attachment_pattern"] = attachment_pattern(body, args.attach_file)
    guard_path = os.path.join(git_dir, GUARD_FILE)
    with locked_guard(guard_path):
        guard = require_owner(read_record(guard_path), args.run_id)
        if guard.get("branch") != branch or expired_guard(guard):
            raise GuardError(f"No publish guard is active for {branch}.")
        write_record(os.path.join(git_dir, RECEIPT_FILE), receipt)
    return ["PR_DESCRIPTION_RECEIPT=recorded", f"PR_DESCRIPTION_RECEIPT_HEAD={head}"]


def pull_request(number: str) -> dict[str, object]:
    env = dict(os.environ, GH_PROMPT_DISABLED="1")
    try:
        result = subprocess.run(
            ["gh", "pr", "view", number, "--json", "number,title,body,isDraft,headRefName,headRefOid"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env=env,
            timeout=GH_TIMEOUT_SECONDS,
            check=True,
        )
        data = json.loads(result.stdout.decode("utf-8"))
    except subprocess.CalledProcessError as error:
        detail = error.stderr.decode("utf-8", "replace").strip().splitlines()
        raise GuardError(f"gh pr view {number} failed: {detail[-1] if detail else error.returncode}") from error
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        raise GuardError(f"gh pr view {number} failed: {error}") from error
    if not isinstance(data, dict):
        raise GuardError(f"gh pr view {number} returned no Pull Request object.")
    return data


def verify(args: argparse.Namespace) -> list[str]:
    git_dir, head, branch = repo_state()
    guard_path = os.path.join(git_dir, GUARD_FILE)
    receipt_path = os.path.join(git_dir, RECEIPT_FILE)
    guard = require_owner(read_record(guard_path), args.run_id)
    if guard.get("branch") != branch or expired_guard(guard):
        raise GuardError(f"No publish guard is active for {branch}.")
    receipt = read_record(receipt_path)
    if receipt is None or receipt.get("run_id") != guard.get("run_id"):
        raise GuardError(
            "trackbed:pr:create recorded no description receipt in this ship run, "
            "so the Pull Request was not published through it."
        )
    if receipt.get("branch") != branch or receipt.get("head") != head:
        raise GuardError(
            f"The receipt is for {receipt.get('branch')} at {receipt.get('head')}, not {branch} at {head}."
        )
    pr = pull_request(args.pr)
    mismatches = [
        f"{field} is {pr.get(field)!r}, expected {expected!r}"
        for field, expected in (("headRefName", branch), ("headRefOid", head), ("title", receipt.get("title")))
        if pr.get(field) != expected
    ]
    if mismatches:
        raise GuardError(f"Pull Request #{args.pr} does not match the description receipt: {'; '.join(mismatches)}.")
    if pr.get("isDraft") is not False:
        raise GuardError(f"Pull Request #{args.pr} was not proven ready for review.")
    body = pr.get("body")
    if not isinstance(body, str) or not matches_body(body, receipt):
        raise GuardError(f"Pull Request #{args.pr} body does not match the description receipt.")
    with locked_guard(guard_path):
        require_owner(read_record(guard_path), args.run_id)
        if read_record(receipt_path) != receipt:
            raise GuardError("The description receipt changed during verification.")
        remove(guard_path, receipt_path)
    return ["PR_PUBLISH_GUARD=verified", f"PR_PUBLISH_GUARD_PR={args.pr}"]


def matches_body(body: str, receipt: dict[str, object]) -> bool:
    body = normalized_body(body)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    if digest in (receipt.get("body_sha256"), receipt.get("fallback_body_sha256")):
        return True
    pattern = receipt.get("attachment_pattern")
    return isinstance(pattern, str) and re.fullmatch(pattern, body) is not None


def end(args: argparse.Namespace) -> list[str]:
    git_dir = git("rev-parse", "--absolute-git-dir").strip()
    guard_path = os.path.join(git_dir, GUARD_FILE)
    with locked_guard(guard_path):
        guard = read_record(guard_path)
        if guard is not None:
            require_owner(guard, args.run_id)
            remove(guard_path, os.path.join(git_dir, RECEIPT_FILE))
    return ["PR_PUBLISH_GUARD=ended"]


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    begin_parser = commands.add_parser("begin")
    begin_parser.add_argument("--branch", required=True)
    begin_parser.set_defaults(handler=begin)
    record_parser = commands.add_parser("record")
    record_parser.add_argument("--title-file", required=True)
    record_parser.add_argument("--body-file", required=True)
    record_parser.add_argument("--attach-file")
    record_parser.add_argument("--fallback-body-file")
    record_parser.add_argument("--linear-issue")
    record_parser.set_defaults(handler=record)
    verify_parser = commands.add_parser("verify")
    verify_parser.add_argument("--pr", required=True)
    verify_parser.set_defaults(handler=verify)
    end_parser = commands.add_parser("end")
    end_parser.set_defaults(handler=end)
    for owned_parser in (record_parser, verify_parser, end_parser):
        owned_parser.add_argument("--run-id", required=True)
    args = parser.parse_args(argv)
    if args.command == "verify" and not args.pr.isdigit():
        parser.error("--pr must be a Pull Request number")
    if args.command == "record" and args.linear_issue and not re.fullmatch(r"[A-Za-z0-9]+-[0-9]+", args.linear_issue):
        parser.error("--linear-issue must look like ABC-123")
    if args.command == "record" and bool(args.attach_file) != bool(args.fallback_body_file):
        parser.error("--attach-file and --fallback-body-file must be supplied together")
    if args.command != "begin" and not re.fullmatch(r"[0-9a-f]{32}", args.run_id):
        parser.error("--run-id must be the 32-character ID printed by begin")
    return args


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    try:
        lines = args.handler(args)
    except (GuardError, OSError) as error:
        print(f"pr-publish-guard {args.command}: {error}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
