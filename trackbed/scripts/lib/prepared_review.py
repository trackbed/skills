"""The finished review that trackbed:pr:github-review saves for trackbed:pr:review-queue to post.

One JSON record per worktree, in that worktree's own Git directory, where no commit can reach it and removing the
worktree deletes it. It holds exactly what a confirmed submission would send, plus the digest of the report the user
reads, so a report edited after the save no longer matches and its review is not posted.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from atomic_write import atomic_write
from github_review import LOGIN_RE, OID_RE, REPO_RE, Blocked, inline_comments
from json_values import JsonObject, JsonShapeError, object_value, string_field

RECORD_NAME = "trackbed-prepared-review.json"
SCHEMA_VERSION = 1
VERDICTS = ("approve", "comment", "request-changes")


@dataclass(frozen=True)
class PreparedReview:
    repo: str
    pr: int
    reviewer: str
    head: str
    base: str
    verdict: str
    body: str
    comments: list[JsonObject]
    # Proposed comments that GitHub cannot anchor, so they stay in the report.
    omitted: int
    # Part of the review failed or was not covered.
    incomplete: bool
    saved_at: str
    report: str
    report_digest: str

    @property
    def id(self) -> str:
        """Changes whenever the shown verdict, counts, or text would, or the reviewed commit."""
        shown = [self.repo, self.pr, self.reviewer, self.head, self.base, self.verdict, self.body, self.comments]
        content = json.dumps([*shown, self.omitted, self.incomplete], sort_keys=True)
        return hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]

    def report_unchanged(self) -> bool:
        try:
            return report_digest(Path(self.report)) == self.report_digest
        except OSError:
            return False


def report_digest(report: Path) -> str:
    return hashlib.sha256(report.read_bytes()).hexdigest()


def save(git_dir: Path, review: PreparedReview) -> None:
    record = {"schemaVersion": SCHEMA_VERSION, **asdict(review)}
    atomic_write(git_dir / RECORD_NAME, json.dumps(record, ensure_ascii=False) + "\n", mode=0o600)


def _count(record: JsonObject, key: str, minimum: int) -> int:
    value = record.get(key)
    if type(value) is not int or value < minimum:
        raise JsonShapeError(f"{key} is not a valid number")
    return value


def load(git_dir: Path) -> PreparedReview | None:
    """The worktree's saved review, or None without one; raise ValueError when it cannot be used."""
    try:
        record = object_value(json.loads((git_dir / RECORD_NAME).read_text(encoding="utf-8")), "record")
    except FileNotFoundError:
        return None
    except OSError as error:
        raise ValueError(f"unreadable record: {error.strerror}") from error
    if record.get("schemaVersion") != SCHEMA_VERSION:
        raise ValueError("saved by another plugin version")
    incomplete = record.get("incomplete")
    try:
        review = PreparedReview(
            repo=string_field(record, "repo"),
            pr=_count(record, "pr", 1),
            reviewer=string_field(record, "reviewer"),
            head=string_field(record, "head"),
            base=string_field(record, "base"),
            verdict=string_field(record, "verdict"),
            body=string_field(record, "body"),
            comments=inline_comments(record),
            omitted=_count(record, "omitted", 0),
            incomplete=incomplete is not False,
            saved_at=string_field(record, "saved_at"),
            report=string_field(record, "report"),
            report_digest=string_field(record, "report_digest"),
        )
    except Blocked as error:
        raise ValueError(str(error)) from error
    if (
        not REPO_RE.fullmatch(review.repo)
        or not LOGIN_RE.fullmatch(review.reviewer)
        or not OID_RE.fullmatch(review.head)
        or not review.base
        or review.verdict not in VERDICTS
    ):
        raise ValueError("the record has an invalid field")
    return review
