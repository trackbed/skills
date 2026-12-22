"""An in-memory host and the shared test case for the showtime command tests.

Every `git` and `gh` call the helper makes is answered by `FakeHost`, so no test needs a repository, a network, a
GitHub account, or Conductor. The host refuses any command it does not know, which keeps the helper's promises under
test: `board` writes nothing to GitHub, and `merge` runs one pinned merge and nothing else.
"""

from __future__ import annotations

import io
import json
import subprocess
import tempfile
import unittest
from collections.abc import Sequence
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest import mock

if __package__:
    from .review_thread_fixtures import connection
    from .script_loader import load_script
else:
    from review_thread_fixtures import connection
    from script_loader import load_script

SCRIPTS = Path(__file__).resolve().parents[2] / "skills" / "conductor:showtime" / "scripts"
showtime = load_script("showtime", SCRIPTS / "showtime.py")

REPO = "acme/demo"
ORIGIN = "github.com/acme/demo"
BASE_REF = "refs/remotes/origin/main"
BASE = "f" * 40
SELF_ID = "ws-self"
RISK_REPORT = {
    "schema": "trackbed-pr-triage-risk-signals/v1",
    "policy": {"ref": BASE},
    "floor": "low",
    "hard_floor": "low",
    "totals": {},
    "signals": [],
}
Json = dict[str, Any]


def oid(letter: str) -> str:
    return letter * 40


def review_page(
    threads: Sequence[Json] = (), decision: str | None = None, comments: Sequence[Json] = (), cursor: str | None = None
) -> Json:
    node: Json = {
        "reviewDecision": decision,
        "author": {"login": "me"},
        "comments": {"nodes": list(comments)},
        "reviews": {"nodes": []},
        "reviewThreads": connection(list(threads), cursor),
    }
    return {"data": {"repository": {"pullRequest": node}}}


class FakeHost:
    """Answers the helper's commands from in-memory repository state and records each call."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.repo: Json = {
            "nameWithOwner": REPO,
            "url": f"https://{ORIGIN}",
            "defaultBranchRef": {"name": "main"},
            "squashMergeAllowed": True,
            "mergeCommitAllowed": True,
            "rebaseMergeAllowed": False,
        }
        self.fetch_exit = 0
        self.remote_base = BASE
        self.lists: dict[str, list[Json]] = {"open": [], "merged": [], "closed": []}
        # Past Pull Requests too old for the newest-first lists, found only by a lookup of their branch.
        self.older: list[Json] = []
        self.checkouts: dict[str, Json] = {}
        self.objects: set[str] = set()
        self.moved: dict[str, list[str]] = {}
        self.files: dict[str, list[str]] = {}
        self.checks: dict[str, list[Json]] = {}
        self.required: dict[str, list[Json]] = {}
        self.reviews: dict[str, Any] = {}
        self.thread_pages: dict[str, Json] = {}
        self.comment_pages: dict[str, Json] = {}
        self.risk: dict[str, Any] = {}
        self.rules: list[Json] = []
        self.protection: Json | None = None
        self.merge_exit = 0
        self.merge_lands = True
        self.merge_answer: tuple[int, str, str] | None = None
        self.calls: list[list[str]] = []
        self.workspaces: list[Json] = []
        self.sessions: list[Json] = []
        self.sections: list[Json] | None = []

    def workspace(self, name: str, head: str = oid("a"), **fields: Any) -> str:
        """Add a workspace with one chat; `branch`, `ahead`, `status`, `chat`, `agent`, and `idle` set its facts."""
        path = self.root / name
        path.mkdir()
        self.checkouts[str(path)] = {
            "head": head,
            "branch": fields.get("branch", f"me/{name}"),
            "status": fields.get("status", ""),
            "ahead": fields.get("ahead", 1),
            "contains": set(fields.get("contains", ())),
        }
        self.objects.add(head)
        last = datetime.now(UTC) - timedelta(minutes=fields.get("idle", 30))
        record = {
            "id": f"ws-{name}",
            "name": name,
            "branch": fields.get("branch", f"me/{name}"),
            "path": str(path),
            "state": fields.get("state", "ready"),
            "failureReason": None,
            "sectionId": fields.get("section"),
            "appUrl": f"conductor://workspace?id=ws-{name}",
        }
        self.workspaces.append(record)
        self.sessions.append(
            {
                "id": f"chat-{name}",
                "workspaceId": record["id"],
                "agent": fields.get("agent", "claude"),
                "state": fields.get("chat", "idle"),
                "archived": False,
                "lastMessageAt": last.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            }
        )
        return str(record["id"])

    def pull_request(self, number: int, branch: str, head: str = oid("a"), **fields: Any) -> None:
        """Add an open Pull Request that passes the gate unless `checks`, `title`, or another field says otherwise."""
        self.lists["open"].append(
            {
                "number": number,
                "title": fields.get("title", f"fix: change {number}"),
                "url": f"https://github.com/{REPO}/pull/{number}",
                "body": fields.get("body", ""),
                "headRefName": branch,
                "headRefOid": head,
                "headRepository": {"nameWithOwner": fields.get("head_repository", REPO)},
                "baseRefName": fields.get("base", "main"),
                "isDraft": fields.get("draft", False),
                "mergeable": fields.get("mergeable", "MERGEABLE"),
                "mergeStateStatus": fields.get("merge_state", "CLEAN"),
            }
        )
        self.objects.add(head)
        self.files[head] = fields.get("files", [f"src/file{number}.py"])
        self.moved[head] = fields.get("moved", [])
        self.checks[str(number)] = fields.get("checks", [{"name": "test", "state": "SUCCESS"}])
        self.required[str(number)] = fields.get("required", self.checks[str(number)])
        self.reviews[str(number)] = fields.get("reviews", review_page())
        risk = fields.get("risk", {})
        self.risk[head] = None if risk is None else RISK_REPORT | risk

    def conductor_file(self) -> str:
        document: Json = {"self": {"workspaceId": SELF_ID}, "workspaces": self.workspaces, "sessions": self.sessions}
        if self.sections is not None:
            document["sections"] = self.sections
        path = self.root / "conductor.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        return str(path)

    def __call__(
        self, argv: Sequence[str], timeout: float, input: bytes | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        command = list(argv)
        self.calls.append(command)
        code, out, err = self.answer(command)
        return subprocess.CompletedProcess(command, code, out.encode(), err.encode())

    def run_text(
        self, argv: Sequence[str], *, timeout: float | None = None, **_: Any
    ) -> subprocess.CompletedProcess[str]:
        """Answer the shared risk report reader, which reads text and must be given a deadline here."""
        assert timeout, argv
        result = self(argv, timeout)
        return subprocess.CompletedProcess(argv, result.returncode, result.stdout.decode(), result.stderr.decode())

    def check_answer(self, rows: list[Json], *, required: bool = False) -> tuple[int, str, str]:
        if not rows:
            branch = "feature/" + "/".join(["x" * 105] * 3)
            kind = "required checks" if required else "checks"
            return 1, "", f"* Request at 2026-12-07\nno {kind} reported on the '{branch}' branch"
        return 0, json.dumps(rows), ""

    def answer(self, argv: list[str]) -> tuple[int, str, str]:
        match argv:
            case ["git", "remote", "get-url", "origin"]:
                return 0, "git@github.com:acme/demo.git\n", ""
            case ["gh", "repo", "view", "github.com/acme/demo", "--json", _]:
                return 0, json.dumps(self.repo), ""
            case ["git", "check-ref-format", "--branch", name]:
                return 0, name + "\n", ""
            case ["git", "fetch", "--quiet", "--no-tags", "origin", "+refs/heads/main:refs/remotes/origin/main"]:
                return self.fetch_exit, "", "fatal: could not read from remote"
            case ["git", "rev-parse", "refs/remotes/origin/main"]:
                return 0, BASE + "\n", ""
            case ["git", "ls-remote", "--exit-code", "origin", "refs/heads/main"]:
                return 0, f"{self.remote_base}\trefs/heads/main\n", ""
            case [
                "gh",
                "pr",
                "list",
                "--repo",
                "github.com/acme/demo",
                "--author",
                "@me",
                "--state",
                state,
                "--limit",
                "100",
                "--json",
                _,
            ]:
                return 0, json.dumps(self.lists[state]), ""
            case [
                "gh",
                "pr",
                "list",
                "--repo",
                "github.com/acme/demo",
                "--author",
                "@me",
                head,
                "--state",
                "all",
                "--limit",
                "30",
                "--json",
                _,
            ] if head.startswith("--head="):
                branch = head.removeprefix("--head=")
                rows = self.lists["merged"] + self.lists["closed"] + self.older
                return 0, json.dumps([row for row in rows if row["headRefName"] == branch]), ""
            case ["gh", "api", "--hostname", "github.com", "repos/acme/demo/rules/branches/main?per_page=100"]:
                return 0, json.dumps(self.rules), ""
            case [
                "gh",
                "api",
                "--hostname",
                "github.com",
                "repos/acme/demo/branches/main/protection/required_status_checks",
            ]:
                if self.protection is None:
                    return 1, "", "gh: Required status checks not enabled (HTTP 404)"
                return 0, json.dumps(self.protection), ""
            case ["git", "-C", path, "merge-base", "--is-ancestor", commit, "HEAD"]:
                return (0 if commit in self.checkouts[path]["contains"] else 1), "", ""
            case ["git", "-C", path, "rev-parse", "HEAD"]:
                return 0, self.checkouts[path]["head"] + "\n", ""
            case ["git", "-C", path, "rev-parse", "--abbrev-ref", "HEAD"]:
                return 0, self.checkouts[path]["branch"] + "\n", ""
            case ["git", "-C", path, "status", "--porcelain", "--untracked-files=normal"]:
                return 0, self.checkouts[path]["status"], ""
            case ["git", "-C", path, "rev-list", "--count", revision] if revision == f"{BASE}..HEAD":
                return 0, f"{self.checkouts[path]['ahead']}\n", ""
            case ["git", "cat-file", "-e", spec]:
                return (0 if spec.removesuffix("^{commit}") in self.objects else 1), "", ""
            case ["git", "fetch", "--quiet", "--no-tags", "origin", ref] if ref.startswith("refs/pull/"):
                number = ref.split("/")[2]
                self.objects.update(row["headRefOid"] for row in self.lists["open"] if str(row["number"]) == number)
                return 0, "", ""
            case ["git", "show", "-s", "--format=%cI", _]:
                return 0, "2026-01-01T10:00:00+00:00\n", ""
            case [
                "git",
                "log",
                "--first-parent",
                "--diff-merges=first-parent",
                "--since-as-filter=2026-01-01T10:00:00+00:00",
                "--format=",
                "--name-only",
                "--no-renames",
                span,
            ]:
                head, base = span.split("..")
                assert base == BASE
                return 0, "\n\n".join(self.moved[head]) + "\n", ""
            case ["git", "diff", "--no-renames", "--name-only", span]:
                base, head = span.split("...")
                assert base == BASE
                return 0, "\n".join(self.files[head]) + "\n", ""
            case [
                "gh",
                "pr",
                "checks",
                number,
                "--repo",
                "github.com/acme/demo",
                "--json",
                "name,state,link,workflow",
            ]:
                return self.check_answer(self.checks[number])
            case [
                "gh",
                "pr",
                "checks",
                number,
                "--repo",
                "github.com/acme/demo",
                "--json",
                "name,state,link,workflow",
                "--required",
            ]:
                return self.check_answer(self.required[number], required=True)
            case ["gh", "api", "graphql", "--hostname", "github.com", *fields]:
                cursor = next((field.removeprefix("cursor=") for field in fields if field.startswith("cursor=")), None)
                if "thread=T_1" in fields:
                    return 0, json.dumps({"data": {"node": {"comments": self.comment_pages[cursor or ""]}}}), ""
                assert "owner=acme" in fields and "name=demo" in fields
                assert not any("mutation" in field for field in fields)
                number = next(field.removeprefix("number=") for field in fields if field.startswith("number="))
                page = self.thread_pages[cursor] if cursor else self.reviews[number]
                return (1, "", "graphql failed") if page is None else (0, json.dumps(page), "")
            case ["git", "merge-base", base, _] if base == BASE:
                return 0, oid("0") + "\n", ""
            case [_, script, "--merge-base", _, "--head", head, "--policy-rev", base] if (
                script.endswith("risk-signals.py") and base == BASE
            ):
                report = self.risk[head]
                return (1, "", "risk-signals: git diff failed\n") if report is None else (0, json.dumps(report), "")
            case [
                "gh",
                "api",
                "--hostname",
                "github.com",
                "--method",
                "PUT",
                endpoint,
                "-f",
                head,
                "-f",
                "merge_method=squash",
            ]:
                pr = next(row for row in self.lists["open"] if endpoint == f"repos/{REPO}/pulls/{row['number']}/merge")
                assert head == f"sha={pr['headRefOid']}"
                if self.merge_answer is not None:
                    return self.merge_answer
                if self.merge_exit == 0:
                    return 0, json.dumps({"merged": self.merge_lands}), ""
                return self.merge_exit, "", "HTTP 405: Required status check is expected"
        return 97, "", "unexpected command: " + " ".join(argv)


class ShowtimeCase(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.state = self.root / "state"
        self.host = FakeHost(self.root)
        # The shared git and gh helpers call the shared runner, so the host answers there too.
        for module in (showtime, showtime.reads, showtime.reads.review_process):
            answered = mock.patch.object(module, "run", self.host)
            answered.start()
            self.addCleanup(answered.stop)
        # The risk report reader starts its script with the standard library.
        started = mock.patch("subprocess.run", self.host.run_text)
        started.start()
        self.addCleanup(started.stop)

    def invoke(self, *argv: str) -> tuple[int, Json]:
        out = io.StringIO()
        with redirect_stdout(out):
            code = showtime.main(list(argv))
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 1, "the helper prints exactly one line")
        return code, json.loads(lines[0])

    def board(self, *extra: str) -> Json:
        code, document = self.invoke(
            "board", "--conductor", self.host.conductor_file(), "--state-dir", str(self.state), *extra
        )
        self.assertEqual((code, document["status"]), (0, "ok"), document)
        return document

    def row(self, board: Json, name: str) -> Json:
        return next(row for row in board["workspaces"] if row["name"] == name)

    def merge(self, number: int, head: str, *extra: str) -> tuple[int, Json]:
        return self.invoke(
            "merge",
            "--conductor",
            self.host.conductor_file(),
            "--pr",
            str(number),
            "--head",
            head,
            "--state-dir",
            str(self.state),
            *extra,
        )

    def merges(self) -> list[list[str]]:
        return [call for call in self.host.calls if call[:2] == ["gh", "api"] and "PUT" in call]
