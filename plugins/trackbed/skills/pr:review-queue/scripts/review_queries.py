"""The reviewer queue's GraphQL queries and the types of the Pull Requests they return.

`PullRequestNode` mirrors `PR_FRAGMENT`, so change the two together. GitHub's schema supplies the types, and nothing
checks them at run time. GitHub can also return null for a nested object or a list entry that the types show as
present: read those with a fallback, or catch the resulting TypeError as `required_checks` does.
"""

from __future__ import annotations

from typing import TypedDict

PR_FRAGMENT = """
fragment PR on PullRequest {
  number title url body isDraft state createdAt mergedAt mergedBy { login }
  repository { nameWithOwner defaultBranchRef { name } }
  author { login }
  baseRefName headRefName headRefOid additions deletions changedFiles
  baseRef {
    associatedPullRequests(states: OPEN, first: 10) { nodes { number url isDraft headRepository { nameWithOwner } } }
    refUpdateRule { pattern } rules(first: 1) { totalCount }
  }
  mergeable mergeStateStatus reviewDecision
  labels(first: 20) { nodes { name } }
  reviewRequests(first: 20) { nodes { requestedReviewer { ... on User { login } ... on Team { slug } } } }
  latestReviews(first: 20) { nodes { author { login } state } }
  latestOpinionatedReviews(first: 20) { nodes { author { login } state commit { oid } } }
  timelineItems(itemTypes: [REVIEW_REQUESTED_EVENT, READY_FOR_REVIEW_EVENT], last: 50) { nodes {
    __typename
    ... on ReviewRequestedEvent { createdAt requestedReviewer { ... on User { login } } }
    ... on ReadyForReviewEvent { createdAt }
  } }
  myReviews: reviews(author: $me, last: 20) { nodes { state submittedAt commit { oid } comments { totalCount } } }
  reviewThreads(first: 100) { nodes {
    isResolved comments(first: 1) { nodes { author { login } pullRequestReview { state } } }
  } }
  commits(last: 1) { nodes { commit { committedDate statusCheckRollup { state contexts(first: 100) { totalCount nodes {
    ... on CheckRun { name status conclusion startedAt checkSuite { workflowRun { databaseId } } }
    ... on StatusContext { context state createdAt }
  } } } } } }
}
"""
PR_QUERY = (
    """
query($owner: String!, $name: String!, $number: Int!, $me: String!) {
  repository(owner: $owner, name: $name) { pullRequest(number: $number) { ...PR } }
}
"""
    + PR_FRAGMENT
)
REQUIRED_QUERY = """
query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) { pullRequest(number: $number) { commits(last: 1) { nodes { commit {
    statusCheckRollup { contexts(first: 100) { nodes {
      ... on CheckRun { name isRequired(pullRequestNumber: $number) }
      ... on StatusContext { context isRequired(pullRequestNumber: $number) }
    } } }
  } } } } }
}
"""


class Actor(TypedDict, total=False):
    login: str


class Reviewer(Actor, total=False):
    """A user has a `login`, and a team has a `slug`."""

    slug: str


class BranchRef(TypedDict, total=False):
    name: str


class Repository(TypedDict, total=False):
    nameWithOwner: str
    defaultBranchRef: BranchRef | None


class AssociatedPullRequest(TypedDict):
    number: int
    url: str
    isDraft: bool
    headRepository: Repository | None


class AssociatedPullRequests(TypedDict, total=False):
    nodes: list[AssociatedPullRequest | None] | None


class BranchRules(TypedDict, total=False):
    totalCount: int


class BaseRef(TypedDict, total=False):
    associatedPullRequests: AssociatedPullRequests | None
    refUpdateRule: object
    rules: BranchRules | None


class Labels(TypedDict, total=False):
    """The rows stay unchecked because `readiness` rejects a label without a name."""

    nodes: list[object] | None


class ReviewRequest(TypedDict, total=False):
    requestedReviewer: Reviewer | None


class ReviewRequests(TypedDict, total=False):
    nodes: list[ReviewRequest | None] | None


class CommitId(TypedDict, total=False):
    oid: str


class CommentCount(TypedDict):
    totalCount: int


class ReviewDetails(TypedDict, total=False):
    author: Actor | None
    submittedAt: str | None
    commit: CommitId | None
    comments: CommentCount


class Review(ReviewDetails):
    """One review; each review list in the fragment selects its own subset of the details."""

    state: str


class Reviews(TypedDict, total=False):
    nodes: list[Review | None] | None


# The functional form keeps Python from mangling `__typename`, as it would in a class body.
EventFields = TypedDict("EventFields", {"__typename": str, "createdAt": str})


class TimelineEvent(EventFields, total=False):
    """A review request or a ready-for-review event; only the first has a `requestedReviewer`."""

    requestedReviewer: Actor | None


class TimelineItems(TypedDict, total=False):
    nodes: list[TimelineEvent | None] | None


class ReviewState(TypedDict, total=False):
    state: str


class ThreadComment(TypedDict, total=False):
    author: Actor | None
    pullRequestReview: ReviewState | None


class ThreadComments(TypedDict, total=False):
    nodes: list[ThreadComment | None] | None


class ReviewThread(TypedDict, total=False):
    isResolved: bool
    comments: ThreadComments | None


class ReviewThreads(TypedDict, total=False):
    nodes: list[ReviewThread | None] | None


class CheckContexts(TypedDict, total=False):
    """The rows stay unchecked because their readers check them."""

    nodes: object


class CheckRollup(TypedDict, total=False):
    contexts: CheckContexts


class HeadCommit(TypedDict, total=False):
    committedDate: str
    statusCheckRollup: CheckRollup


class CommitNode(TypedDict, total=False):
    commit: HeadCommit


class Commits(TypedDict, total=False):
    nodes: list[CommitNode]


class PullRequestCommits(TypedDict):
    commits: Commits


class PullRequestNode(PullRequestCommits):
    number: int
    title: str
    url: str
    body: str | None
    isDraft: bool
    state: str
    createdAt: str
    mergedAt: str | None
    mergedBy: Actor | None
    repository: Repository
    author: Actor | None
    baseRefName: str
    headRefName: str
    headRefOid: str
    additions: int
    deletions: int
    changedFiles: int
    baseRef: BaseRef | None
    mergeable: str
    mergeStateStatus: str
    reviewDecision: str | None
    labels: Labels | None
    reviewRequests: ReviewRequests | None
    latestReviews: Reviews | None
    latestOpinionatedReviews: Reviews | None
    timelineItems: TimelineItems | None
    myReviews: Reviews | None
    reviewThreads: ReviewThreads | None


class RequiredChecksRepository(TypedDict):
    pullRequest: PullRequestCommits


class RequiredChecksData(TypedDict):
    """The response to `REQUIRED_QUERY`."""

    repository: RequiredChecksRepository
