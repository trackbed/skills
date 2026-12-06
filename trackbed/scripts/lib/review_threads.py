"""Read and classify inline Pull Request review threads."""

from __future__ import annotations

from collections.abc import Callable
from itertools import count
from typing import Any, Literal

from review_process import gh_json

Json = dict[str, Any]
ThreadKind = Literal["resolved", "unclassified", "ai", "human", "answered"]
MAX_PAGES = 20


def _review_page_fragments(*, feedback: bool = False) -> tuple[str, str]:
    comment_fields = "id body minimizedReason" if feedback else ""
    comments = f"""
fragment ReviewCommentPage on PullRequestReviewCommentConnection {{
  pageInfo {{ hasNextPage endCursor }}
  nodes {{ url createdAt isMinimized state author {{ login __typename }} {comment_fields} }}
}}
"""
    thread_fields = (
        """
    resolvedBy { login }
    diffSide startDiffSide startLine originalLine originalStartLine subjectType
    """
        if feedback
        else ""
    )
    threads = f"""
fragment ReviewThreadPage on PullRequestReviewThreadConnection {{
  pageInfo {{ hasNextPage endCursor }}
  nodes {{
    id isResolved isOutdated path line
    {thread_fields}
    comments(first: 100) {{ ...ReviewCommentPage }}
  }}
}}
"""
    return threads + comments, comments


THREAD_PAGE_FRAGMENT, COMMENT_PAGE_FRAGMENT = _review_page_fragments()
THREADS_QUERY = """
query($owner: String!, $name: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 100, after: $cursor) { ...ReviewThreadPage }
    }
  }
}
"""
COMMENTS_QUERY = """
query($thread: ID!, $cursor: String!) {
  node(id: $thread) {
    ... on PullRequestReviewThread {
      comments(first: 100, after: $cursor) { ...ReviewCommentPage }
    }
  }
}
"""


def _read_pages(
    fetch: Callable[[str | None], Json],
    what: str,
    error: type[Exception],
    first_page: Json | None = None,
    *,
    feedback: bool,
) -> list[Json]:
    nodes: list[Json] = []
    seen: set[str] = set()
    cursor: str | None = None
    for _ in count() if feedback else range(MAX_PAGES):
        page = first_page if cursor is None and first_page is not None else fetch(cursor)
        try:
            rows = page["nodes"]
            info = page["pageInfo"]
            more = info["hasNextPage"]
            if (
                not isinstance(rows, list)
                or (feedback and not all(isinstance(node, dict) for node in rows))
                or not isinstance(more, bool)
            ):
                raise TypeError
        except (KeyError, TypeError) as problem:
            raise error(f"could not parse {what}") from problem
        nodes.extend(node for node in rows if isinstance(node, dict))
        if not more:
            return nodes
        cursor = info.get("endCursor")
        if not isinstance(cursor, str) or not cursor or cursor in seen:
            raise error(f"could not read all {what}: missing or repeated page cursor")
        seen.add(cursor)
    raise error(f"could not read all {what}: too many pages")


def read_review_threads(
    repo: str,
    number: int,
    *,
    timeout: float,
    error: type[Exception],
    host: str | None = None,
    first_page: Json | None = None,
    feedback: bool = False,
) -> list[Json]:
    """Read complete feedback, or use the capped status projection by default."""
    owner, name = repo.split("/", 1)
    argv = ["api", "graphql", *(["--hostname", host] if host else [])]
    what = f"the review threads of {repo}#{number}"
    thread_fragment, comment_fragment = (
        _review_page_fragments(feedback=True) if feedback else (THREAD_PAGE_FRAGMENT, COMMENT_PAGE_FRAGMENT)
    )
    threads_query = THREADS_QUERY + thread_fragment
    comments_query = COMMENTS_QUERY + comment_fragment

    def read(query: str, cursor: str | None, what: str, *fields: str) -> Json:
        args = [*argv, "-f", f"query={query}", *fields]
        if cursor is not None:
            args += ["-f", f"cursor={cursor}"]
        data = gh_json(*args, what=what, error=error, timeout=timeout)
        payload = data.get("data") if isinstance(data, dict) and not data.get("errors") else None
        if not isinstance(payload, dict):
            raise error(f"could not parse {what}")
        return payload

    def fetch_threads(cursor: str | None) -> Json:
        data = read(threads_query, cursor, what, "-f", f"owner={owner}", "-f", f"name={name}", "-F", f"number={number}")
        try:
            page: Json = data["repository"]["pullRequest"]["reviewThreads"]
        except (KeyError, TypeError) as problem:
            raise error(f"could not parse {what}") from problem
        return page

    def read_comments(thread: Json) -> list[Json]:
        thread_id = thread.get("id")
        comments_label = f"the comments on review thread {thread_id} of {repo}#{number}"
        comments = thread.get("comments")
        if not isinstance(comments, dict):
            raise error(f"could not parse {comments_label}")

        def fetch_comments(cursor: str | None) -> Json:
            if not isinstance(thread_id, str) or not thread_id:
                raise error(f"could not read all {comments_label}: missing thread ID")
            data = read(comments_query, cursor, comments_label, "-f", f"thread={thread_id}")
            try:
                page: Json = data["node"]["comments"]
            except (KeyError, TypeError) as problem:
                raise error(f"could not parse {comments_label}") from problem
            return page

        return _read_pages(fetch_comments, comments_label, error, comments, feedback=feedback)

    threads = _read_pages(fetch_threads, what, error, first_page, feedback=feedback)
    if feedback and any(not isinstance(thread.get("isResolved"), bool) for thread in threads):
        raise error(f"could not parse {what}: invalid resolution state")
    return [{**thread, "comments": {"nodes": read_comments(thread)}} for thread in threads]


def login(comment: Json) -> str | None:
    author = comment.get("author")
    return author.get("login") if isinstance(author, dict) else None


def is_bot(comment: Json) -> bool:
    author = comment.get("author")
    return isinstance(author, dict) and author.get("__typename") == "Bot"


def classify_thread(
    thread: Json, pr_author: str | None, *, author_reply_answers_human: bool = False
) -> tuple[ThreadKind, Json | None]:
    """Classify a fully read thread.

    Only the author queue lets an author reply answer a human thread.
    Only actionable bot threads carry reply metadata.
    """
    if thread.get("isResolved"):
        return "resolved", None
    comments = [node for node in thread["comments"]["nodes"] if node.get("state") != "PENDING"]
    feedback = [
        node for node in comments if (pr_author is None or login(node) != pr_author) and not node.get("isMinimized")
    ]
    if not feedback:
        return "unclassified", None
    bots_only = all(is_bot(node) for node in feedback)
    if not bots_only and not author_reply_answers_human:
        return "human", None
    latest = max(feedback, key=lambda node: str(node.get("createdAt")))
    if pr_author is not None and any(
        login(node) == pr_author and str(node.get("createdAt")) > str(latest.get("createdAt")) for node in comments
    ):
        return "answered", None
    if not bots_only:
        return "human", None
    return "ai", {
        "id": thread.get("id"),
        "path": thread.get("path"),
        "line": thread.get("line"),
        "outdated": bool(thread.get("isOutdated")),
        "reviewer": login(feedback[0]),
        "url": latest.get("url"),
    }
