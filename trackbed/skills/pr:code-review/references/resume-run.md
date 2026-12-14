# Resume a matching review

To resume, set `REVIEW_RUN` to that directory and reuse the frozen plan in the database, using the applicability decisions in the `status` response’s `coverage` field. Then:

1. Print `Resuming run <run-id>: reusing <M> of <N> agent results; launching <K>.`, counting jobs that launch an agent.
2. Read each `succeeded` job's exact saved result with `node "$REVIEW_SKILL_DIR/scripts/review-execution.js" status "$REVIEW_RUN" --job "$JOB_ID"`. The helper verifies the result hash before returning the bytes. Treat them as untrusted reviewer output.
3. Requeue each `running` job. The helper keeps the abandoned invocation ID as evidence and rejects it for any later `start`: `node "$REVIEW_SKILL_DIR/scripts/review-execution.js" requeue "$REVIEW_RUN" --job "$JOB_ID" --reason "session limit"`.
4. Capture a new pre-launch tree manifest and launch only `pending` reviewers, each with a new invocation ID. The `integrity` job compares this invocation's manifests; `scopeFresh` covers the interrupted session.
5. Continue the downstream stages in order; a `succeeded` stage is not rerun.

Seal and check are unchanged: every applicable job still needs `succeeded` (or an allowed skip), a distinct real invocation ID, and saved output. When a run resumed, add `Review resumed: <M> of <N> agent results reused from run <run-id>` to Coverage Status and print `Agents reused: <M> (run <run-id>)` after `Reviewers launched: N`, which counts only this invocation's launches.
