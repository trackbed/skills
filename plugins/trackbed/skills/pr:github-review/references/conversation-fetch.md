# Fetching and mapping an ongoing review conversation

How to pull the existing comments on a PR and classify them from the **reviewer's seat** (you are reviewing someone else's PR, not authoring it). All operations in this reference are reads. `gh` and `jq` were confirmed in Preflight.

## 1. Fetch the data

Use the shared review-thread location reference resolved in Step 7 for the anchor fields, submission filter, and code reads. Run `python3 "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.4.0/scripts/pr-review-feedback.py" -- "$PR_URL"`. Use `.inline_comments` for REST anchors and reply IDs, `.threads` for GraphQL comment nodes and resolution metadata (including `resolvedBy.login`), `.issue_comments` for general discussion (including `minimized`), and `.reviews` for prior reviews and their states.

If the helper exits 3, rerun it with `--rest-only` before the `--` separator. Stop on any context or REST failure and use the Step 8 cleanup path. Use only successful output.

**GraphQL fallback.** If GraphQL fails but REST succeeds, resolution state is unknown. Continue REST-only: group inline comments by `in_reply_to_id` (root comments have none), mark each thread `Resolution: unknown — GraphQL unavailable`, and never assume a thread is resolved. If `--all-threads` was not set, say plainly that the resolved-thread filter cannot be applied without GraphQL and include all threads; still drop hidden general comments, which REST reports.

## 2. Group into threads

Apply the shared submission filter before grouping: exclude `PENDING` comments and reviews, including your own pending review IDs in REST-only fallback. Pending-only threads never enter the map; latest-author and open-thread counts use submitted comments only.

1. Join REST inline comments to GraphQL threads by node ID. The first comment in a GraphQL thread is the root; for REST-only fallback, a root has no `in_reply_to_id` and replies point to it.
2. Treat each general PR comment as its own single-comment item. It has no thread to reply to and no root comment ID.
3. For each thread, record: root author, the root comment's numeric REST `id` (from the joined REST comment, not the GraphQL node ID; the reply command needs it), latest submitted comment author, latest comment timestamp, the full shared anchor, resolution state, who resolved it (`resolvedBy.login`), and the thread URL. Your last review excludes `PENDING`; preserve its actual submitted state, including `DISMISSED` when applicable.

## 3. Filter

- Unless `--include-bots`, drop comments whose GraphQL `__typename` is `Bot` or REST `user.type` is `Bot`.
- Unless `--all-threads`, drop general comments GitHub hides (REST `minimized` is not `null`). With `--all-threads`, keep them and show `minimized.reason` in the entry. Never draft a reply to a comment hidden as `spam` or `abuse` (compare case-insensitively), even with `--all-threads`; use "(surfaced for awareness — no reply needed)".
- Unless `--all-threads`, drop resolved threads, with one exception: keep a thread you started (`root author == SELF`) that someone else resolved (`resolvedBy.login` is not `SELF`, including an unknown resolver). Threads you resolved yourself are dropped.

## 4. Classify each thread from the reviewer's seat

Assign exactly one state by applying these rules in order and stopping at the first match. A thread you started that someone else resolved, including an unknown resolver, counts as unresolved here: it falls through to the rules after `resolved` and gets the same live verification as an open thread, because resolving it is not proof the concern was fixed.

1. `resolved` — the thread is resolved, and either you resolved it (`resolvedBy.login` is `SELF`) or you did not start it. It is present only with `--all-threads`; surface it for context with no action.
2. `author-responded` — the unresolved thread was started by `SELF`, and its latest submitted comment is from `AUTHOR` (often "done" / "fixed" / a question). Apply the shared locating rules to inspect the anchored code and current implementation, not finding overlap: if the code now resolves the concern the fix landed, otherwise it is still open.
3. `awaiting-you` — the remaining unresolved thread was started by you or explicitly directed at you, and its latest comment is from another reviewer rather than `SELF` or `AUTHOR`. You owe a response.
4. `your-open` — the unresolved thread was started by `SELF`, and no one else has replied. It is still outstanding; surface it but do not redraft it.
5. `peer-comment` — another reviewer raised an unresolved concern that is not directed at you. Surface it and use it to suppress duplicate fresh findings; reply only when you genuinely want to add something.
6. `new-from-others` — any remaining unresolved general comment or thread from the author or reviewers. Surface it for awareness and dedupe fresh findings against it.

For every anchored thread, follow the shared locating rules and record a live verification — `addressed`, `still-open`, or `cant-tell` (missing evidence or genuinely ambiguous). Preserve the historical anchor and verified current location separately, including full ranges and file subjects. Cross-reference fresh findings by path + root cause and the applicable range or relocated location; record the matching finding's location (`path:line`, or `—`). Together these let the report draft informed replies and suppress findings already raised.
