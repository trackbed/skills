#!/usr/bin/env python3
"""Run the CI-fix rewrite steps with a frozen publication snapshot."""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import TypedDict

PLUGIN_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(PLUGIN_SCRIPTS / "lib"))
from git_operations import git_operations  # noqa: E402
from push_endpoint import push_endpoint  # noqa: E402
from review_process import noninteractive_environment, object_id_pattern, run_bounded  # noqa: E402

STACK_PUBLISHER = PLUGIN_SCRIPTS / "git-rewrite/stack-publication.py"
FIX_PREFIX = "[FIX PIPELINE]"
NETWORK_TIMEOUT = 120


class Stop(ValueError):
    """A stop message with optional command diagnostics."""

    def __init__(self, message: str, detail: str = "") -> None:
        super().__init__(message)
        self.detail = detail


class Lease(TypedDict):
    """The remote branch tip observed before the rewrite; the push succeeds only while the branch is still at `oid`."""

    endpoint: str
    ref: str
    oid: str


class RewriteState(TypedDict):
    """The snapshot `prepare` writes once. `lease` is None exactly when `stack_state` names a stack's own snapshot."""

    worktree: str
    branch: str
    base: str
    mode: str
    lease: Lease | None
    stack_state: str | None


def command(*args: str, message: str = "", timeout: int | None = None, **env: str) -> str:
    if timeout is None:
        result = subprocess.run(args, capture_output=True, check=False, env={**os.environ, **env})
    else:
        try:
            result = run_bounded(args, timeout=timeout, env=noninteractive_environment(preserve_ssh_command=True) | env)
        except subprocess.TimeoutExpired as error:
            raise Stop(f"{message or f'{args[0]} {args[1]} failed.'} Timed out after {timeout}s.") from error
    if result.returncode:
        raise Stop(
            message or f"{args[0]} {args[1]} failed (exit {result.returncode}).", os.fsdecode(result.stderr).strip()
        )
    return os.fsdecode(result.stdout)


def branch() -> str:
    return command("git", "branch", "--show-current").strip()


def capture_lease(name: str) -> Lease:
    ref = f"refs/heads/{name}"
    endpoint = push_endpoint("origin")
    observed = command(
        "git",
        "ls-remote",
        "--exit-code",
        "--refs",
        "--",
        endpoint,
        ref,
        message="Could not observe the remote branch; stop before rewriting commits.",
        timeout=NETWORK_TIMEOUT,
    )
    oid, _, observed_ref = observed.removesuffix("\n").partition("\t")
    if observed_ref != ref or not object_id_pattern().fullmatch(oid):
        raise Stop("Ambiguous remote branch observation; stop before rewriting commits.")
    command("git", "fetch", "--no-tags", "--", endpoint, oid, timeout=NETWORK_TIMEOUT)
    command(
        "git",
        "merge-base",
        "--is-ancestor",
        oid,
        "HEAD",
        message="The observed remote branch is not an ancestor of HEAD; stop before rewriting commits.",
    )
    return {"endpoint": endpoint, "ref": ref, "oid": oid}


def commits(base: str) -> list[tuple[str, str]]:
    log = command("git", "log", f"{base}..HEAD", "--reverse", "-z", "--format=%H%x00%s")
    fields = log.split("\0")[:-1]
    return list(zip(fields[::2], fields[1::2]))


def prepare(args: argparse.Namespace) -> dict[str, object]:
    if args.state.exists():
        raise Stop("The rewrite snapshot already exists; keep its original lease.")
    name = branch()
    if not name:
        raise Stop("No current branch; stop before rewriting commits.")
    lease = None if args.stack_state else capture_lease(name)
    base = command(
        "gh",
        "pr",
        "view",
        "--json",
        "baseRefName",
        "--jq",
        ".baseRefName",
        message="Could not resolve the current Pull Request target; stop before rewriting commits.",
        GH_PROMPT_DISABLED="1",
    ).strip()
    if not base:
        raise Stop("Pull Request target branch is missing; stop before rewriting commits.")
    command("git", "check-ref-format", f"refs/heads/{base}")
    command("git", "fetch", "origin", f"refs/heads/{base}", timeout=NETWORK_TIMEOUT)
    base_oid = command(
        "git",
        "show-ref",
        "--hash",
        "--verify",
        f"refs/remotes/origin/{base}",
        message="Pull Request target ref is missing; re-run base detection or fetch origin before retrying.",
    ).strip()
    state: RewriteState = {
        "worktree": os.getcwd(),
        "branch": name,
        "base": base_oid,
        "mode": args.mode,
        "lease": lease,
        "stack_state": str(args.stack_state) if args.stack_state else None,
    }
    result: dict[str, object] = {"base": base, "state": str(args.state)}
    if args.mode == "consolidation":
        result["fix_commits"] = [
            {"oid": oid, "subject": subject} for oid, subject in commits(base_oid) if subject.startswith(FIX_PREFIX)
        ]
    with os.fdopen(os.open(args.state, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as output:
        json.dump(state, output)
    return result


def paths(*args: str) -> list[str]:
    return command("git", *args).split("\0")[:-1]


def require_no_git_operation() -> None:
    operations = git_operations(Path.cwd())
    if operations:
        raise Stop(f"Git operation in progress ({', '.join(operations)}). Finish or abort it before rewriting commits.")


def rebase_in_progress() -> bool:
    return any(
        Path(command("git", "rev-parse", "--git-path", directory).strip()).exists()
        for directory in ("rebase-merge", "rebase-apply")
    )


def abort_rebase(error: Stop) -> None:
    if not rebase_in_progress():
        raise Stop("The rebase could not start; history was not rewritten.", error.detail) from error
    command(
        "git",
        "rebase",
        "--abort",
        message="The rebase failed and could not be aborted. Inspect the local rebase state before proceeding.",
    )


def fixup(base: str, orphan_message: str) -> dict[str, str]:
    fork = command("git", "merge-base", "HEAD", base).strip()
    changed = dict.fromkeys(
        paths("diff", "--no-renames", "--name-only", "-z")
        + paths("diff", "--cached", "--no-renames", "--name-only", "-z")
        + paths("ls-files", "--others", "--exclude-standard", "-z")
    )
    groups: dict[str, list[str]] = {}
    for path in changed:
        target = command(
            "git", "--literal-pathspecs", "log", f"{base}..HEAD", "-n", "1", "--format=%H", "--", path
        ).strip()
        groups.setdefault(target, []).append(path)
    for target, files in groups.items():
        command("git", "--literal-pathspecs", "add", "-A", "--", *files)
        message = [f"--fixup={target}"] if target else ["-m", orphan_message]
        command("git", "--literal-pathspecs", "commit", "--only", *message, "--", *files)
    try:
        command("git", "rebase", "-i", "--autosquash", fork, GIT_SEQUENCE_EDITOR="true")
    except Stop as error:
        abort_rebase(error)
        return {
            "status": "fallback",
            "message": "Autosquash rebase failed due to conflicts. Falling back to regular commit mode for this "
            "iteration. The fixup commits remain on the branch and can be manually squashed later.",
        }
    return {"head": command("git", "rev-parse", "HEAD").strip()}


def sequence(base: str) -> str:
    history = commits(base)
    originals = {oid: subject for oid, subject in history if not subject.startswith(FIX_PREFIX)}
    groups: dict[str, list[tuple[str, str]]] = {oid: [] for oid in originals}
    orphans = []
    for oid, subject in history:
        if oid in originals:
            continue
        files = paths("diff-tree", "--no-commit-id", "--name-only", "-r", "-z", oid)
        target = None
        for path in files:
            touching = command("git", "--literal-pathspecs", "log", f"{base}..HEAD", "--format=%H", "--", path)
            target = next((candidate for candidate in touching.splitlines() if candidate in originals), None)
            if target:
                break
        if target:
            groups[target].append((oid, subject))
        else:
            orphans.append((oid, subject))
    lines = []
    for oid, subject in originals.items():
        lines.append(f"pick {oid} {subject}")
        lines.extend(f"fixup {fix} {subject}" for fix, subject in groups[oid])
    lines.extend(f"pick {oid} {subject.removeprefix(FIX_PREFIX + ' ')}" for oid, subject in orphans)
    return "\n".join(lines) + "\n"


def consolidate(base: str, interactive: bool) -> dict[str, list[str]]:
    if interactive:
        # Keep the editor connected to the terminal and stdout reserved for JSON.
        result = subprocess.run(["git", "rebase", "-i", base], stdout=sys.stderr, check=False)
        if result.returncode:
            raise Stop("Interactive rebase failed. Inspect the local rebase state before proceeding.")
    else:
        with tempfile.TemporaryDirectory(prefix="trackbed-consolidate-") as directory:
            todo = Path(directory) / "todo"
            todo.write_text(sequence(base), encoding="utf-8", errors="surrogateescape")
            try:
                command("git", "rebase", "-i", base, GIT_SEQUENCE_EDITOR=f"cp {shlex.quote(str(todo))}")
            except Stop as error:
                abort_rebase(error)
                raise Stop(
                    "Consolidation failed due to conflicts. Your `[FIX PIPELINE]` commits are preserved on the branch.",
                    error.detail,
                ) from error
    return {"history": command("git", "log", f"{base}..HEAD", "--oneline").splitlines()}


def publish(state: RewriteState) -> dict[str, str]:
    if state["stack_state"]:
        require_no_git_operation()
        command("gh", "stack", "rebase", "--upstack", "--no-trunk")
        command(sys.executable, str(STACK_PUBLISHER), "publish", "--state", state["stack_state"])
    else:
        lease = state["lease"]
        if lease is None:
            raise Stop("The rewrite snapshot has no lease; stop without pushing.")
        ref = lease["ref"]
        command(
            "git",
            "-c",
            "push.followTags=false",
            "push",
            "--no-follow-tags",
            f"--force-with-lease={ref}:{lease['oid']}",
            "--",
            lease["endpoint"],
            f"HEAD:{ref}",
            message="Could not confirm publication. Keep the original lease and stop without retrying the push.",
            timeout=NETWORK_TIMEOUT,
        )
    return {"head": command("git", "rev-parse", "HEAD").strip()}


def run(args: argparse.Namespace) -> Mapping[str, object]:
    if args.action == "prepare":
        return prepare(args)
    state: RewriteState = json.loads(args.state.read_text(encoding="utf-8"))
    if state["worktree"] != os.getcwd() or state["branch"] != branch():
        raise Stop("The current worktree or branch differs from the rewrite snapshot; stop.")
    if args.action == "publish":
        return publish(state)
    if args.action != state["mode"]:
        raise Stop("The requested rewrite does not match the snapshot mode; stop.")
    require_no_git_operation()
    if args.action == "fixup":
        return fixup(state["base"], args.orphan_message)
    return consolidate(state["base"], args.interactive)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("prepare", "fixup", "consolidation", "publish"):
        step = actions.add_parser(action)
        step.add_argument("--state", type=Path, required=True)
        if action == "prepare":
            step.add_argument("--mode", choices=("fixup", "consolidation"), required=True)
            step.add_argument("--stack-state", type=Path)
        elif action == "fixup":
            step.add_argument("--orphan-message", required=True)
        elif action == "consolidation":
            step.add_argument("--interactive", action="store_true")
    args = parser.parse_args()
    result: dict[str, object]
    try:
        args.state = args.state.resolve()
        if getattr(args, "stack_state", None):
            args.stack_state = args.stack_state.resolve()
        os.chdir(command("git", "rev-parse", "--show-toplevel").rstrip("\n"))
        result = {"status": "ok", **run(args)}
    except Stop as error:
        result = {"status": "stopped", "message": str(error), "detail": error.detail}
    except (OSError, ValueError, KeyError, TypeError) as error:
        result = {"status": "stopped", "message": str(error)}
    print(json.dumps(result))
    return int(result["status"] == "stopped")


if __name__ == "__main__":
    sys.exit(main())
