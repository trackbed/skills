"""Read and classify inline Pull Request review threads."""

from __future__ import annotations

from collections.abc import Callable
from itertools import count
from typing import Literal, cast

from json_values import JsonObject, as_object
from review_process import gh_json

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
    fetch: Callable[[str | None], JsonObject],
    what: str,
    error: type[Exception],
    first_page: JsonObject | None = None,
    *,
    feedback: bool,
) -> list[JsonObject]:
    nodes: list[JsonObject] = []
    seen: set[str] = set()
    cursor: str | None = None
    for _ in count() if feedback else range(MAX_PAGES):
        page = first_page if cursor is None and first_page is not None else fetch(cursor)
        rows = page.get("nodes")
        info = as_object(page.get("pageInfo"))
        more = info.get("hasNextPage")
        if not isinstance(rows, list) or not isinstance(more, bool):
            raise error(f"could not parse {what}")
        page_nodes: list[JsonObject] = [node for node in rows if isinstance(node, dict)]
        if feedback and len(page_nodes) != len(rows):
            raise error(f"could not parse {what}")
        nodes.extend(page_nodes)
        if not more:
            return nodes
        end_cursor = info.get("endCursor")
        if not isinstance(end_cursor, str) or not end_cursor or end_cursor in seen:
            raise error(f"could not read all {what}: missing or repeated page cursor")
        cursor = end_cursor
        seen.add(cursor)
    raise error(f"could not read all {what}: too many pages")


def read_review_threads(
    repo: str,
    number: int,
    *,
    timeout: float,
    error: type[Exception],
    host: str | None = None,
    first_page: JsonObject | None = None,
    feedback: bool = False,
) -> list[JsonObject]:
    """Read complete feedback, or use the capped status projection by default."""
    owner, name = repo.split("/", 1)
    argv = ["api", "graphql", *(["--hostname", host] if host else [])]
    what = f"the review threads of {repo}#{number}"
    thread_fragment, comment_fragment = (
        _review_page_fragments(feedback=True) if feedback else (THREAD_PAGE_FRAGMENT, COMMENT_PAGE_FRAGMENT)
    )
    threads_query = THREADS_QUERY + thread_fragment
    comments_query = COMMENTS_QUERY + comment_fragment

    def read(query: str, cursor: str | None, what: str, *fields: str) -> JsonObject:
        args = [*argv, "-f", f"query={query}", *fields]
        if cursor is not None:
            args += ["-f", f"cursor={cursor}"]
        response = as_object(gh_json(*args, what=what, error=error, timeout=timeout))
        payload = response.get("data")
        if response.get("errors") or not isinstance(payload, dict):
            raise error(f"could not parse {what}")
        return payload

    def fetch_threads(cursor: str | None) -> JsonObject:
        data = read(threads_query, cursor, what, "-f", f"owner={owner}", "-f", f"name={name}", "-F", f"number={number}")
        repository = as_object(data.get("repository"))
        pull_request = as_object(repository.get("pullRequest"))
        return as_object(pull_request.get("reviewThreads"))

    def read_comments(thread: JsonObject) -> list[JsonObject]:
        thread_id = thread.get("id")
        comments_label = f"the comments on review thread {thread_id} of {repo}#{number}"
        comments = thread.get("comments")
        if not isinstance(comments, dict):
            raise error(f"could not parse {comments_label}")

        def fetch_comments(cursor: str | None) -> JsonObject:
            if not isinstance(thread_id, str) or not thread_id:
                raise error(f"could not read all {comments_label}: missing thread ID")
            data = read(comments_query, cursor, comments_label, "-f", f"thread={thread_id}")
            return as_object(as_object(data.get("node")).get("comments"))

        return _read_pages(fetch_comments, comments_label, error, comments, feedback=feedback)

    threads = _read_pages(fetch_threads, what, error, first_page, feedback=feedback)
    if feedback and any(not isinstance(thread.get("isResolved"), bool) for thread in threads):
        raise error(f"could not parse {what}: invalid resolution state")
    return [{**thread, "comments": {"nodes": read_comments(thread)}} for thread in threads]


def login(comment: JsonObject) -> str | None:
    value = as_object(comment.get("author")).get("login")
    return value if isinstance(value, str) else None


def is_bot(comment: JsonObject) -> bool:
    return as_object(comment.get("author")).get("__typename") == "Bot"


def classify_thread(
    thread: JsonObject, pr_author: str | None, *, author_reply_answers_human: bool = False
) -> tuple[ThreadKind, JsonObject | None]:
    """Classify a thread with comments normalized by read_review_threads.

    Only the author queue lets an author reply answer a human thread.
    Only actionable bot threads carry reply metadata.
    """
    if thread.get("isResolved"):
        return "resolved", None
    connection = cast(JsonObject, thread["comments"])
    nodes = cast(list[JsonObject], connection["nodes"])
    comments = [node for node in nodes if node.get("state") != "PENDING"]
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
