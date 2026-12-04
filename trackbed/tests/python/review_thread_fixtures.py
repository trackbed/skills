"""GitHub review comment and thread connections shared by the PR status tests."""

from __future__ import annotations

from typing import Any

Json = dict[str, Any]


def comment(login: str | None, at: str, kind: str = "User", *, minimized: bool = False) -> Json:
    return {
        "url": f"https://github.com/acme/demo/pull/7#discussion_{at}",
        "createdAt": at,
        "isMinimized": minimized,
        "author": None if login is None else {"login": login, "__typename": kind},
    }


def connection(nodes: list[Json], cursor: str | None = None) -> Json:
    return {"pageInfo": {"hasNextPage": cursor is not None, "endCursor": cursor}, "nodes": nodes}


def thread(
    *comments: Json,
    resolved: bool = False,
    cursor: str | None = None,
    id: str = "T_1",
    path: str = "src/app.py",
    line: int = 12,
    outdated: bool = False,
) -> Json:
    return {
        "id": id,
        "isResolved": resolved,
        "isOutdated": outdated,
        "path": path,
        "line": line,
        "comments": connection(list(comments), cursor),
    }
