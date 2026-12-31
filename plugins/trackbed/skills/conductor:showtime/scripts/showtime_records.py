"""The records that showtime's modules hand to each other.

A field typed `object` comes from Conductor or `gh` unchecked, and showtime only prints it, compares it, or passes
it on.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Literal, TypedDict

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
from pr_checks import CheckState  # noqa: E402


class ConductorWorkspace(TypedDict):
    """One workspace as Conductor lists it; only `id`, `name`, and `state` are checked."""

    id: str
    name: str
    state: str
    path: object
    branch: object
    failure_reason: object
    app_url: object
    section_id: object


class ConductorSession(TypedDict):
    """One chat as Conductor lists it; `last_message_at` falls back to the time the chat was created."""

    id: str
    workspace_id: str
    agent: str
    state: str
    archived: bool
    last_message_at: object
    app_url: object


class ConductorSection(TypedDict):
    """One sidebar section; showtime plans moves only for the ones whose `kind` is `custom`."""

    id: str
    name: str
    kind: str


class ChatFacts(TypedDict):
    """A workspace's chat that is not archived, with how long it has been idle."""

    id: str
    agent: str
    state: str
    last_message_at: object
    idle_minutes: int
    app_url: object


class CheckoutFacts(TypedDict):
    """A workspace checkout; `ahead` counts its commits beyond the fetched default branch."""

    branch: str
    head: str
    dirty: bool
    ahead: int


class OpenPullRequest(TypedDict):
    """One of the caller's open Pull Requests, before its checks and reviews are read."""

    number: int
    title: str
    url: str
    body: str
    head_branch: str
    head_repository: str | None
    head_oid: str
    base: str
    draft: bool
    mergeable: str
    merge_state: str
    host: str


class PastPullRequest(TypedDict):
    """A merged or closed Pull Request; only its head commit was checked."""

    number: object
    url: object
    state: object
    head_oid: str


class CheckFacts(TypedDict):
    """The checks that gate a merge. `optional_failing` names failures that do not gate it."""

    state: CheckState
    required: bool
    count: int
    failing: list[str]
    pending: list[str]
    optional_failing: list[str]


class ThreadCounts(TypedDict):
    """Unresolved review threads by who must act; `summarize_threads` defines each count."""

    ai: int
    human: int
    answered: int
    unclassified: int


class FeedbackFacts(TypedDict):
    """What people left outside review threads; `feedback_facts` defines when it counts as answered."""

    changes_requested: bool
    requested_by: list[str]
    review_required: bool
    unanswered: list[str]


class ReviewFacts(TypedDict):
    threads: ThreadCounts
    feedback: FeedbackFacts


class StaleFacts(TypedDict):
    """Whether later merges to the base outdate the checks, and which of the `moved` paths do so."""

    stale: bool
    overlap: list[str]
    shared: list[str]
    moved: int


class RiskFacts(TypedDict, total=False):
    """Either `error`, or the risk `floor` with the ids of its high-level `signals`."""

    error: str
    floor: str
    signals: list[str]


class PullRequestFacts(OpenPullRequest, ReviewFacts):
    """Everything the merge gate and the hold rules read; `risk` is None until the Pull Request has no blocker."""

    checks: CheckFacts
    stale: StaleFacts
    files: list[str]
    risk: RiskFacts | None


class _CheckoutFields(TypedDict, total=False):
    git: CheckoutFacts
    git_error: str
    past_elsewhere: PastPullRequest | None


class WorkspaceFacts(_CheckoutFields):
    """One workspace as `workspace_stage` reads it; a ready one has `git`, or `git_error` when that read failed."""

    state: str
    failure_reason: object
    chats: list[ChatFacts]


class Reason(TypedDict):
    """Why a Pull Request is blocked or held: a stable code, and a sentence part for the report."""

    code: str
    text: str


class Nudge(TypedDict):
    """How many commands went out for one problem, named by its signature."""

    signature: str
    count: int


class Pace(TypedDict):
    """`idle_minutes` and `nudge` can come from a saved file, so `_send` and `next_nudge` check them."""

    idle_minutes: object
    now: int
    nudge: object


class _MoveFields(TypedDict, total=False):
    command: str
    minutes_left: int
    session_id: str
    message: str
    message_id: str
    nudge: Nudge


class Move(_MoveFields):
    """The one next step for a workspace; only a `send` carries a message and, once planned, its delivery id."""

    kind: Literal["wait", "send", "archive"]


class _StageFields(TypedDict, total=False):
    nudge: Nudge
    blockers: list[Reason]
    holds: list[Reason]


class StageResult(_StageFields):
    """Where one workspace or Pull Request stands; `workspace_stage` says when the optional fields are present."""

    stage: str
    group: str | None
    reasons: list[str]
    move: Move | None
    read_tail: bool


class PullRequestSummary(TypedDict):
    """The Pull Request fields a board row shows; `title` is None for a merged or closed one."""

    number: object
    url: object
    title: object
    head_oid: str


class OrphanRow(TypedDict):
    """The board's row for an open Pull Request that has no live workspace."""

    pr: PullRequestSummary
    stage: str
    label: str
    reasons: list[str]
    holds: list[str]


class WorkspaceRow(TypedDict):
    """The board's row for one workspace. `showtime.py` prints and saves it, so every key is part of its output."""

    id: str
    name: str
    branch: str
    app_url: object
    section_id: object
    stage: str
    label: str
    group: str | None
    reasons: list[str]
    move: Move | None
    read_tail: bool
    chat: ChatFacts | None
    pr: PullRequestSummary | None
    holds: list[str]
